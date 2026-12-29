"""Phase 2 tests for FrameBuffer, VideoSourceManager, and video REST/MJPEG endpoints."""

from pathlib import Path
import time

import cv2
from fastapi.testclient import TestClient
import numpy as np

from app.main import app
from app.video.frame_buffer import FrameBuffer
from app.video.source_manager import UPLOADS_DIR, video_manager


def _make_sample_video(path: Path, frames: int = 12, fps: float = 15.0) -> bytes:
    """Create a real readable MP4/AVI video file using OpenCV and return its bytes."""
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, fps, (320, 240))
    assert writer.isOpened(), "OpenCV VideoWriter failed to open"
    try:
        for idx in range(frames):
            img = np.zeros((240, 320, 3), dtype=np.uint8)
            img[:, :, 0] = (idx * 20) % 255
            cv2.putText(
                img,
                f"Frame {idx}",
                (30, 120),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (255, 255, 255),
                2,
            )
            writer.write(img)
    finally:
        writer.release()
    return path.read_bytes()


def test_frame_buffer_ring_eviction_and_jpeg():
    buf = FrameBuffer(max_frames=3)
    assert buf.get_latest() is None
    assert buf.get_latest_jpeg() is None

    for i in range(5):
        frame = np.full((60, 80, 3), i * 40, dtype=np.uint8)
        buf.push(frame)

    stats = buf.stats()
    assert stats["buffer_size"] == 3
    assert stats["buffer_capacity"] == 3
    assert stats["latest_frame_id"] == 5

    recent = buf.get_recent(5)
    assert [entry.frame_id for entry in recent] == [3, 4, 5]

    jpeg = buf.get_latest_jpeg()
    assert jpeg is not None
    assert jpeg[:2] == b"\xff\xd8"

    buf.clear()
    assert buf.get_latest() is None
    assert buf.stats()["buffer_size"] == 0


def test_video_upload_playback_stream_and_cleanup(tmp_path):
    video_manager.stop()
    sample_path = tmp_path / "phase2_test_clip.mp4"
    video_bytes = _make_sample_video(sample_path, frames=15, fps=15.0)

    client = TestClient(app)
    uploaded_name = None

    try:
        # Reject unsupported format
        bad_ext = client.post(
            "/api/video/upload",
            files={"file": ("notes.txt", b"hello", "text/plain")},
        )
        assert bad_ext.status_code == 400

        # Reject corrupt video payload
        corrupt = client.post(
            "/api/video/upload",
            files={"file": ("bad.mp4", b"not-a-real-mp4", "video/mp4")},
        )
        assert corrupt.status_code == 400

        # Upload valid MP4
        upload_res = client.post(
            "/api/video/upload",
            files={"file": ("phase2_test_clip.mp4", video_bytes, "video/mp4")},
        )
        assert upload_res.status_code == 200, upload_res.text
        body = upload_res.json()
        uploaded_name = body["filename"]
        assert body["resolution"] == "320x240"
        assert body["width"] == 320
        assert body["height"] == 240

        # Verify listing includes uploaded file
        list_res = client.get("/api/video/uploads")
        assert list_res.status_code == 200
        assert any(v["filename"] == uploaded_name for v in list_res.json()["videos"])

        # Start monitoring the uploaded video file
        start_res = client.post(
            "/api/monitoring/start",
            json={"source_type": "video_file", "source": uploaded_name, "loop": True},
        )
        assert start_res.status_code == 200, start_res.text
        status = start_res.json()
        assert status["monitoring"] is True
        assert status["source_type"] == "video_file"
        assert status["source"] == uploaded_name
        assert status["resolution"] == "320x240"

        time.sleep(0.15)

        # Snapshot returns valid JPEG
        snap = client.get("/api/video/snapshot")
        assert snap.status_code == 200
        assert snap.headers["content-type"] == "image/jpeg"
        assert snap.content[:2] == b"\xff\xd8"

        # MJPEG generator yields valid multipart JPEG frame while looping
        gen = video_manager.iter_mjpeg(max_preview_fps=30.0)
        chunk = next(gen)
        gen.close()
        assert b"--frame" in chunk
        assert b"Content-Type: image/jpeg" in chunk
        assert b"\xff\xd8" in chunk

        # Cannot delete while actively streaming
        del_busy = client.delete(f"/api/video/uploads/{uploaded_name}")
        assert del_busy.status_code == 409

        # Stop monitoring
        stop_res = client.post("/api/monitoring/stop")
        assert stop_res.status_code == 200
        assert stop_res.json()["monitoring"] is False

        # Finite (loop=False) playback also serves /api/video/stream to completion
        start_finite = client.post(
            "/api/monitoring/start",
            json={"source_type": "video_file", "source": uploaded_name, "loop": False},
        )
        assert start_finite.status_code == 200
        stream_res = client.get("/api/video/stream")
        assert stream_res.status_code == 200
        assert "multipart/x-mixed-replace" in stream_res.headers["content-type"]
        assert b"--frame" in stream_res.content
        assert b"\xff\xd8" in stream_res.content

        video_manager.stop()

        # Stream endpoint returns 409 when idle
        idle_stream = client.get("/api/video/stream")
        assert idle_stream.status_code == 409

        # Delete uploaded file cleanly
        del_ok = client.delete(f"/api/video/uploads/{uploaded_name}")
        assert del_ok.status_code == 200
        assert not (UPLOADS_DIR / uploaded_name).exists()
        uploaded_name = None
    finally:
        video_manager.stop()
        if uploaded_name:
            (UPLOADS_DIR / uploaded_name).unlink(missing_ok=True)


def test_source_validation_and_camera_probe():
    video_manager.stop()
    client = TestClient(app)

    # Invalid IP camera URL
    bad_ip = client.post(
        "/api/monitoring/start",
        json={"source_type": "ip_camera", "source": "not-a-valid-url"},
    )
    assert bad_ip.status_code == 400

    # Missing video file
    missing_file = client.post(
        "/api/monitoring/start",
        json={"source_type": "video_file", "source": "does_not_exist.mp4"},
    )
    assert missing_file.status_code == 404

    # Invalid webcam index
    bad_cam = client.post(
        "/api/monitoring/start",
        json={"source_type": "webcam", "source": -1},
    )
    assert bad_cam.status_code == 400

    # Camera probe endpoint responds cleanly
    cams = client.get("/api/video/cameras")
    assert cams.status_code == 200
    assert isinstance(cams.json()["cameras"], list)
