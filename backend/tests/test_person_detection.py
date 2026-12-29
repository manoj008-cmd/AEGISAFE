"""Phase 3 tests for YOLO11n + ByteTrack detection, pipeline, and API routes."""

from pathlib import Path
import time

import cv2
from fastapi.testclient import TestClient
import numpy as np

from app.detection import PersonTracker, TrackedPerson, detection_pipeline
from app.main import app
from app.video.source_manager import UPLOADS_DIR, video_manager


def _make_test_video(path: Path, frames: int = 20, fps: float = 15.0) -> bytes:
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, fps, (640, 480))
    assert writer.isOpened()
    try:
        for idx in range(frames):
            img = np.zeros((480, 640, 3), dtype=np.uint8)
            cv2.rectangle(img, (100 + idx * 4, 120), (180 + idx * 4, 340), (200, 200, 200), -1)
            writer.write(img)
    finally:
        writer.release()
    return path.read_bytes()


def test_person_tracker_inference_and_drawing():
    tracker = PersonTracker()
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    original_copy = frame.copy()

    detections, annotated = tracker.detect_and_track(frame, draw=True)
    assert tracker.is_loaded is True
    assert isinstance(detections, list)
    assert annotated.shape == frame.shape
    assert np.array_equal(frame, original_copy)

    # Verify drawing helper renders boxes, Person ID, and confidence without mutating input
    sample = [
        TrackedPerson(track_id=1, label="Person 1", confidence=0.964, bbox=[50, 60, 200, 360]),
        TrackedPerson(track_id=2, label="Person 2", confidence=0.928, bbox=[260, 80, 410, 380]),
    ]
    drawn = tracker.draw_detections(frame, sample)
    assert np.array_equal(frame, original_copy)
    assert np.any(drawn != frame)
    assert sample[0].to_dict()["confidence_pct"] == 96.4


def test_detection_pipeline_and_endpoints(tmp_path):
    video_manager.stop()
    detection_pipeline.stop()
    detection_pipeline.set_enabled(True)

    video_path = tmp_path / "phase3_pipeline.mp4"
    video_bytes = _make_test_video(video_path)

    client = TestClient(app)
    uploaded_name = None

    try:
        upload_res = client.post(
            "/api/video/upload",
            files={"file": ("phase3_pipeline.mp4", video_bytes, "video/mp4")},
        )
        assert upload_res.status_code == 200
        uploaded_name = upload_res.json()["filename"]

        start_res = client.post(
            "/api/monitoring/start",
            json={"source_type": "video_file", "source": uploaded_name, "loop": True},
        )
        assert start_res.status_code == 200

        # Wait up to 8s for YOLO11n model warmup + first frame inference
        det = None
        deadline = time.time() + 8.0
        while time.time() < deadline:
            res = client.get("/api/detections")
            assert res.status_code == 200
            det = res.json()
            if det["frames_processed"] >= 1:
                break
            time.sleep(0.15)

        assert det is not None
        assert det["tracking_active"] is True
        assert det["detection_model"] == "YOLO11n"
        assert det["tracker"] == "ByteTrack"
        assert det["frames_processed"] >= 1
        assert det["error"] is None

        # Monitoring status includes Phase 3 summary fields
        mon = client.get("/api/monitoring/status").json()
        assert mon["monitoring"] is True
        assert mon["tracking_active"] is True
        assert mon["detection_model"] == "YOLO11n"
        assert mon["tracker"] == "ByteTrack"
        assert "people_count" in mon

        # Toggle detection overlay off and back on
        off_res = client.post("/api/detections/toggle", json={"enabled": False})
        assert off_res.status_code == 200
        assert off_res.json()["enabled"] is False

        on_res = client.post("/api/detections/toggle", json={"enabled": True})
        assert on_res.status_code == 200
        assert on_res.json()["enabled"] is True

        # Stop monitoring resets detection pipeline
        stop_res = client.post("/api/monitoring/stop")
        assert stop_res.status_code == 200
        after_stop = client.get("/api/detections").json()
        assert after_stop["tracking_active"] is False
        assert after_stop["people_count"] == 0
        assert after_stop["detections"] == []
    finally:
        video_manager.stop()
        detection_pipeline.stop()
        if uploaded_name:
            (UPLOADS_DIR / uploaded_name).unlink(missing_ok=True)
