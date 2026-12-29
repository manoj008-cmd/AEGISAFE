"""Phase 5 tests for YOLOv11 fall/distress analysis, temporal validation, and API."""

from pathlib import Path
import time

import cv2
from fastapi.testclient import TestClient
import numpy as np

from app.detection import (
    DistressAnalyzer,
    TemporalDistressValidator,
    detection_pipeline,
    distress_pipeline,
    violence_pipeline,
)
from app.main import app
from app.video.source_manager import UPLOADS_DIR, video_manager


def _make_video(path: Path, frames: int = 16, fps: float = 20.0) -> bytes:
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, fps, (320, 240))
    assert writer.isOpened()
    try:
        for idx in range(frames):
            img = np.zeros((240, 320, 3), dtype=np.uint8)
            cv2.rectangle(img, (40 + idx * 4, 60), (90 + idx * 4, 180), (160, 160, 160), -1)
            writer.write(img)
    finally:
        writer.release()
    return path.read_bytes()


def test_distress_analyzer_inference_and_person_matching():
    analyzer = DistressAnalyzer()
    assert analyzer.SUPPORTED_CLASSES == ["Fallen", "Sitting", "Standing"]
    assert analyzer.LICENSE == "AGPL-3.0"

    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    result = analyzer.analyze_frame(frame)
    assert analyzer.is_loaded is True
    assert result["fallen_count"] == 0
    assert result["sitting_count"] == 0
    assert result["standing_count"] == 0
    assert result["inference_ms"] > 0.0

    # Verify IoU matching links posture box to nearest ByteTrack Person ID
    tracked = [
        {"track_id": 1, "label": "Person 1", "bbox": [50, 50, 200, 350]},
        {"track_id": 2, "label": "Person 2", "bbox": [350, 200, 560, 380]},
    ]
    assert analyzer.match_tracked_person([355, 205, 555, 375], tracked) == "Person 2"
    assert analyzer.match_tracked_person([0, 0, 20, 20], tracked) is None


def test_temporal_distress_validator_fall_and_prolonged_lying():
    validator = TemporalDistressValidator(
        required_hits=3,
        confidence_threshold=0.45,
        prolonged_lying_sec=4.0,
    )

    # Single-frame fall spike is POSSIBLE_FALL without triggering an alert
    r1 = validator.update(fallen_count=1, max_fallen_confidence=0.82, now=10.0)
    assert r1["status"] == "POSSIBLE_FALL"
    assert r1["alert_active"] is False

    # Recovering to standing clears fall state
    r2 = validator.update(fallen_count=0, max_fallen_confidence=0.0, standing_count=1, now=10.5)
    assert r2["status"] == "NORMAL"
    assert r2["alert_active"] is False
    assert r2["consecutive_hits"] == 0

    # Three consecutive fallen detections confirm FALL_DETECTED
    validator.update(fallen_count=1, max_fallen_confidence=0.78, now=20.0)
    validator.update(fallen_count=1, max_fallen_confidence=0.81, now=20.5)
    r5 = validator.update(fallen_count=1, max_fallen_confidence=0.85, now=21.0)
    assert r5["status"] == "FALL_DETECTED"
    assert r5["alert_active"] is True
    assert r5["fallen_duration_sec"] == 1.0

    # Persisting past prolonged_lying_sec escalates to PROLONGED_LYING
    r6 = validator.update(fallen_count=1, max_fallen_confidence=0.84, now=24.2)
    assert r6["status"] == "PROLONGED_LYING"
    assert r6["alert_active"] is True
    assert r6["fallen_duration_sec"] == 4.2

    validator.reset()
    r_reset = validator.update(fallen_count=0, max_fallen_confidence=0.0, now=25.0)
    assert r_reset["status"] == "NORMAL"
    assert r_reset["consecutive_hits"] == 0


def test_distress_pipeline_and_api_routes(tmp_path):
    video_manager.stop()
    detection_pipeline.stop()
    violence_pipeline.stop()
    distress_pipeline.stop()
    detection_pipeline.set_enabled(True)
    violence_pipeline.set_enabled(True)
    distress_pipeline.set_enabled(True)

    video_bytes = _make_video(tmp_path / "phase5_empty.mp4")
    client = TestClient(app)
    uploaded_name = None

    try:
        up = client.post(
            "/api/video/upload",
            files={"file": ("phase5_empty.mp4", video_bytes, "video/mp4")},
        )
        assert up.status_code == 200
        uploaded_name = up.json()["filename"]

        start = client.post(
            "/api/monitoring/start",
            json={"source_type": "video_file", "source": uploaded_name, "loop": True},
        )
        assert start.status_code == 200

        dis = None
        deadline = time.time() + 10.0
        while time.time() < deadline:
            res = client.get("/api/distress/status")
            assert res.status_code == 200
            dis = res.json()
            if dis["active"] and dis["scene_gate"] in {"no_people", "active"}:
                break
            time.sleep(0.2)

        assert dis is not None
        assert dis["active"] is True
        assert dis["status"] == "NORMAL"
        assert dis["alert_active"] is False
        assert dis["supported_classes"] == ["Fallen", "Sitting", "Standing"]

        mon = client.get("/api/monitoring/status").json()
        assert mon["distress_status"] == "NORMAL"
        assert mon["distress_alert"] is False
        assert mon["fallen_count"] == 0

        off = client.post("/api/distress/toggle", json={"enabled": False})
        assert off.status_code == 200
        assert off.json()["enabled"] is False

        on = client.post("/api/distress/toggle", json={"enabled": True})
        assert on.status_code == 200
        assert on.json()["enabled"] is True

        stop = client.post("/api/monitoring/stop")
        assert stop.status_code == 200
        after_stop = client.get("/api/distress/status").json()
        assert after_stop["active"] is False
        assert after_stop["status"] == "IDLE"
    finally:
        video_manager.stop()
        detection_pipeline.stop()
        violence_pipeline.stop()
        distress_pipeline.stop()
        if uploaded_name:
            (UPLOADS_DIR / uploaded_name).unlink(missing_ok=True)
