"""Phase 4 tests for pretrained violence classification, temporal validation, and API."""

from pathlib import Path
import time

import cv2
from fastapi.testclient import TestClient
import numpy as np
import pytest

from app.detection import (
    TemporalViolenceValidator,
    ViolenceClassifier,
    detection_pipeline,
    violence_pipeline,
)
from app.main import app
from app.video.source_manager import UPLOADS_DIR, video_manager


def _make_clip_video(path: Path, frames: int = 24, fps: float = 20.0, seed: int = 0) -> bytes:
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, fps, (320, 240))
    assert writer.isOpened()
    try:
        for idx in range(frames):
            img = np.zeros((240, 320, 3), dtype=np.uint8)
            x = (20 + idx * 8 + seed * 15) % 240
            cv2.rectangle(img, (x, 60), (x + 50, 180), (180, 180, 180), -1)
            writer.write(img)
    finally:
        writer.release()
    return path.read_bytes()


def test_violence_classifier_preprocessing_and_onnx_inference():
    classifier = ViolenceClassifier()
    assert classifier.labels == {0: "Non-Violent", 1: "Violent"}
    assert classifier.LICENSE == "Apache-2.0"

    frames = [
        np.full((240, 320, 3), i * 10, dtype=np.uint8) for i in range(20)
    ]
    tensor = classifier.preprocess_frames(frames)
    assert tensor.shape == (1, 16, 3, 224, 224)
    assert tensor.dtype == np.float32

    pred = classifier.predict_clip(frames)
    assert classifier.is_loaded is True
    assert pred.predicted_label in {"Non-Violent", "Violent"}
    assert 0.0 <= pred.violent_probability <= 1.0
    assert 0.0 <= pred.non_violent_probability <= 1.0
    assert pred.violent_probability + pred.non_violent_probability == pytest.approx(
        1.0, abs=1e-4
    )
    assert pred.inference_ms > 0.0


def test_temporal_violence_validator_rejects_isolated_spikes():
    validator = TemporalViolenceValidator(
        window_size=5,
        clip_threshold=0.70,
        smoothed_threshold=0.65,
        required_consecutive=3,
    )

    # Single isolated spike should not confirm violence
    r1 = validator.update(0.88)
    assert r1["status"] == "SUSPICIOUS"
    assert r1["alert_active"] is False
    assert r1["consecutive_hits"] == 1

    # Return to normal activity
    r2 = validator.update(0.15)
    assert r2["status"] == "NORMAL"
    assert r2["alert_active"] is False
    assert r2["consecutive_hits"] == 0

    # Three consecutive violent clips confirm alert
    validator.update(0.82)
    validator.update(0.86)
    r5 = validator.update(0.91)
    assert r5["status"] == "VIOLENCE_CONFIRMED"
    assert r5["alert_active"] is True
    assert r5["consecutive_hits"] == 3

    validator.reset()
    r_after = validator.update(0.10)
    assert r_after["status"] == "NORMAL"
    assert r_after["consecutive_hits"] == 0


def test_violence_pipeline_empty_scene_source_switch_and_api(tmp_path):
    video_manager.stop()
    detection_pipeline.stop()
    violence_pipeline.stop()
    detection_pipeline.set_enabled(True)
    violence_pipeline.set_enabled(True)

    clip1_bytes = _make_clip_video(tmp_path / "empty_scene_1.mp4", frames=24, fps=25.0, seed=1)
    clip2_bytes = _make_clip_video(tmp_path / "empty_scene_2.mp4", frames=24, fps=25.0, seed=2)

    client = TestClient(app)
    uploaded: list[str] = []

    try:
        r1 = client.post(
            "/api/video/upload",
            files={"file": ("empty_scene_1.mp4", clip1_bytes, "video/mp4")},
        )
        r2 = client.post(
            "/api/video/upload",
            files={"file": ("empty_scene_2.mp4", clip2_bytes, "video/mp4")},
        )
        assert r1.status_code == 200 and r2.status_code == 200
        name1 = r1.json()["filename"]
        name2 = r2.json()["filename"]
        uploaded.extend([name1, name2])

        # Start first video source
        start1 = client.post(
            "/api/monitoring/start",
            json={"source_type": "video_file", "source": name1, "loop": True},
        )
        assert start1.status_code == 200

        # Wait for >= 16 frames to buffer and both pipelines to evaluate empty scene
        vio = None
        deadline = time.time() + 10.0
        while time.time() < deadline:
            res = client.get("/api/violence/status")
            assert res.status_code == 200
            vio = res.json()
            if vio["active"] and vio["scene_gate"] in {"no_people", "active"}:
                break
            time.sleep(0.2)

        assert vio is not None
        assert vio["active"] is True
        assert vio["status"] == "NORMAL"
        assert vio["alert_active"] is False
        assert vio["scene_gate"] == "no_people"

        # Monitoring status includes violence summary fields
        mon = client.get("/api/monitoring/status").json()
        assert "violence_status" in mon
        assert "violence_probability" in mon
        assert mon["violence_alert"] is False

        # Switch video sources directly without explicit stop
        start2 = client.post(
            "/api/monitoring/start",
            json={"source_type": "video_file", "source": name2, "loop": True},
        )
        assert start2.status_code == 200
        assert start2.json()["source"] == name2

        # Toggle violence pipeline off and back on
        off_res = client.post("/api/violence/toggle", json={"enabled": False})
        assert off_res.status_code == 200
        assert off_res.json()["enabled"] is False

        on_res = client.post("/api/violence/toggle", json={"enabled": True})
        assert on_res.status_code == 200
        assert on_res.json()["enabled"] is True

        # Stop monitoring cleanly resets violence state
        stop_res = client.post("/api/monitoring/stop")
        assert stop_res.status_code == 200
        after_stop = client.get("/api/violence/status").json()
        assert after_stop["active"] is False
        assert after_stop["status"] == "IDLE"
        assert after_stop["alert_active"] is False
    finally:
        video_manager.stop()
        detection_pipeline.stop()
        violence_pipeline.stop()
        for fname in uploaded:
            (UPLOADS_DIR / fname).unlink(missing_ok=True)
