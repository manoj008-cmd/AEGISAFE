"""Background AI detection pipeline consuming frames from VideoSourceManager."""

import threading
import time
from typing import Optional, Tuple

import cv2

from app.detection.person_tracker import PersonTracker, TrackedPerson
from app.video.source_manager import VideoSourceManager


class DetectionPipeline:
    """Runs selective-frame YOLO11n + ByteTrack inference over the shared FrameBuffer."""

    def __init__(
        self,
        tracker: Optional[PersonTracker] = None,
        jpeg_quality: Optional[int] = None,
    ) -> None:
        self.tracker = tracker or PersonTracker()
        self.is_cpu = self.tracker.device == "cpu"
        self.jpeg_quality = (
            jpeg_quality if jpeg_quality is not None else (65 if self.is_cpu else 80)
        )
        self._cpu_min_cycle_sec = 0.25 if self.is_cpu else 0.0

        self._source_manager: Optional[VideoSourceManager] = None
        self._lock = threading.RLock()
        self._frame_condition = threading.Condition()
        self._stop_event = threading.Event()
        self._worker: Optional[threading.Thread] = None

        self._enabled: bool = True
        self._tracking_active: bool = False
        self._detections: list[TrackedPerson] = []
        self._inference_ms: float = 0.0
        self._detection_fps: float = 0.0
        self._frames_processed: int = 0
        self._last_updated: Optional[float] = None
        self._error: Optional[str] = None

        self._annotated_seq: int = 0
        self._annotated_jpeg: Optional[bytes] = None

    def attach(self, source_manager: VideoSourceManager) -> None:
        """Bind lifecycle hooks to the shared VideoSourceManager without tight coupling."""
        self._source_manager = source_manager
        source_manager.register_lifecycle_hooks(
            on_start=self.start,
            on_stop=self.stop,
        )

    @property
    def enabled(self) -> bool:
        with self._lock:
            return self._enabled

    def set_enabled(self, enabled: bool) -> dict:
        with self._lock:
            self._enabled = bool(enabled)
            if not self._enabled:
                self._detections = []
                self._annotated_jpeg = None
                self._tracking_active = False
        if self._enabled and self._source_manager and self._source_manager.is_monitoring():
            self.start()
        return self.get_status()

    def start(self) -> None:
        """Reset ByteTrack IDs and start processing frames from the active buffer."""
        if self._source_manager is None:
            return

        self.stop()

        with self._lock:
            if not self._enabled:
                return
            self._stop_event.clear()
            self.tracker.reset()
            self._tracking_active = True
            self._detections = []
            self._inference_ms = 0.0
            self._detection_fps = 0.0
            self._frames_processed = 0
            self._last_updated = None
            self._error = None
            self._annotated_jpeg = None

            worker = threading.Thread(
                target=self._run_loop,
                name="aegis-yolo-bytetrack",
                daemon=True,
            )
            self._worker = worker
            worker.start()

    def stop(self) -> None:
        """Stop the detection worker and clear stale tracking outputs."""
        with self._lock:
            worker = self._worker
            self._stop_event.set()

        with self._frame_condition:
            self._frame_condition.notify_all()

        if worker is not None and worker.is_alive() and worker is not threading.current_thread():
            worker.join(timeout=3.0)

        with self._lock:
            self._worker = None
            self._tracking_active = False
            self._detections = []
            self._inference_ms = 0.0
            self._detection_fps = 0.0
            self._frames_processed = 0
            self._last_updated = None
            self._error = None
            self._annotated_jpeg = None

    def _run_loop(self) -> None:
        assert self._source_manager is not None
        last_raw_frame_id = 0
        last_tick = time.perf_counter()

        try:
            # Pre-load model once in the worker thread before consuming frames.
            self.tracker.ensure_loaded()
        except Exception as exc:
            with self._lock:
                self._tracking_active = False
                self._error = f"Failed to load YOLO11n model: {exc}"
            return

        while not self._stop_event.is_set() and self._source_manager.is_monitoring():
            if not self.enabled:
                self._stop_event.wait(0.1)
                continue

            entry = self._source_manager.buffer.wait_for_frame(
                last_raw_frame_id, timeout=0.25
            )
            if entry is None:
                continue

            # Always jump to the newest frame to prevent backlog on GTX 1650.
            newest = self._source_manager.buffer.get_latest()
            if newest is not None:
                entry = newest
            last_raw_frame_id = entry.frame_id

            t0 = time.perf_counter()
            try:
                detections, annotated = self.tracker.detect_and_track(
                    entry.frame, draw=True
                )
                ok, encoded = cv2.imencode(
                    ".jpg",
                    annotated,
                    [int(cv2.IMWRITE_JPEG_QUALITY), self.jpeg_quality],
                )
                jpeg_bytes = encoded.tobytes() if ok else None
            except Exception as exc:
                with self._lock:
                    self._error = f"Detection error: {exc}"
                self._stop_event.wait(0.1)
                continue

            t1 = time.perf_counter()
            infer_ms = (t1 - t0) * 1000.0
            dt = max(t1 - last_tick, 1e-4)
            last_tick = t1
            inst_fps = 1.0 / dt

            with self._lock:
                self._detections = detections
                self._inference_ms = round(infer_ms, 1)
                self._detection_fps = round(
                    0.8 * self._detection_fps + 0.2 * inst_fps
                    if self._detection_fps > 0
                    else inst_fps,
                    1,
                )
                self._frames_processed += 1
                self._last_updated = time.time()
                self._error = None

            if jpeg_bytes is not None:
                with self._frame_condition:
                    self._annotated_seq += 1
                    self._annotated_jpeg = jpeg_bytes
                    self._frame_condition.notify_all()

            if self._cpu_min_cycle_sec > 0:
                remaining = self._cpu_min_cycle_sec - (time.perf_counter() - t0)
                if remaining > 0.01:
                    self._stop_event.wait(remaining)

        with self._lock:
            self._tracking_active = False

    def get_latest_annotated_jpeg(self) -> Optional[bytes]:
        with self._frame_condition:
            return self._annotated_jpeg

    def next_mjpeg_chunk(
        self, last_seq: int, timeout: float = 0.25
    ) -> Tuple[int, Optional[bytes]]:
        """Wait for a newer annotated frame and return `(seq, multipart_jpeg_chunk)`."""
        with self._frame_condition:
            if self._annotated_seq <= last_seq or self._annotated_jpeg is None:
                self._frame_condition.wait(timeout=timeout)
            if self._annotated_seq <= last_seq or self._annotated_jpeg is None:
                return last_seq, None
            seq = self._annotated_seq
            jpeg = self._annotated_jpeg

        header = (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n"
            + f"Content-Length: {len(jpeg)}\r\n\r\n".encode("ascii")
        )
        return seq, header + jpeg + b"\r\n"

    def get_status(self) -> dict:
        with self._lock:
            return {
                "enabled": self._enabled,
                "tracking_active": self._tracking_active,
                "detection_model": "YOLO11n",
                "tracker": "ByteTrack",
                "device": self.tracker.device,
                "model_loaded": self.tracker.is_loaded,
                "people_count": len(self._detections),
                "detections": [person.to_dict() for person in self._detections],
                "inference_ms": self._inference_ms,
                "detection_fps": self._detection_fps,
                "frames_processed": self._frames_processed,
                "last_updated": self._last_updated,
                "error": self._error,
            }


detection_pipeline = DetectionPipeline()
