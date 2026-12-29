"""Unified video acquisition engine for webcam, IP stream, and uploaded files."""

from dataclasses import dataclass
import os
from pathlib import Path
import threading
import time
from typing import Callable, Iterator, Literal, Optional, Tuple
from urllib.parse import urlparse

import cv2

from app.video.frame_buffer import FrameBuffer

SourceType = Literal["webcam", "ip_camera", "video_file"]

BACKEND_ROOT = Path(__file__).resolve().parents[2]
UPLOADS_DIR = BACKEND_ROOT / "uploads"
SAMPLE_VIDEOS_DIR = BACKEND_ROOT.parent / "sample_videos"
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov"}


def _mask_stream_url(url: str) -> str:
    """Redact embedded credentials in HTTP/RTSP stream URLs for safe UI display."""
    parsed = urlparse(url)
    if parsed.password or parsed.username:
        host = parsed.hostname or ""
        port = f":{parsed.port}" if parsed.port else ""
        netloc = f"***@{host}{port}"
        return parsed._replace(netloc=netloc).geturl()
    return url


def resolve_video_path(filename_or_path: str) -> Path:
    """Resolve a video filename inside uploads/ or sample_videos/ safely."""
    candidate = Path(filename_or_path)
    if candidate.is_absolute():
        resolved = candidate.resolve()
        allowed_roots = [UPLOADS_DIR.resolve(), SAMPLE_VIDEOS_DIR.resolve()]
        if not any(
            resolved == root or root in resolved.parents for root in allowed_roots
        ):
            raise ValueError("Video path must be inside uploads or sample_videos")
        if resolved.exists():
            return resolved
        raise FileNotFoundError(f"Video file not found: {filename_or_path}")

    safe_name = candidate.name
    if safe_name != filename_or_path and candidate.parent != Path("."):
        raise ValueError("Invalid video filename")

    for root in (UPLOADS_DIR, SAMPLE_VIDEOS_DIR):
        target = (root / safe_name).resolve()
        if root.resolve() in target.parents and target.exists():
            return target

    raise FileNotFoundError(f"Video file not found: {filename_or_path}")


@dataclass
class CaptureConfig:
    source_type: SourceType
    target: str | int
    label: str
    loop_video: bool = True


class VideoSourceManager:
    """Manages one active video capture source and feeds a bounded FrameBuffer."""

    def __init__(self, buffer_capacity: int = 30, jpeg_quality: int = 80) -> None:
        self.buffer = FrameBuffer(max_frames=buffer_capacity)
        self.jpeg_quality = jpeg_quality

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._worker: Optional[threading.Thread] = None
        self._on_start_hooks: list[Callable[[], None]] = []
        self._on_stop_hooks: list[Callable[[], None]] = []

        self._config: Optional[CaptureConfig] = None
        self._status: str = "idle"
        self._message: str = "No camera connected"
        self._error: Optional[str] = None
        self._resolution: Optional[str] = None
        self._source_fps: Optional[float] = None
        self._measured_fps: float = 0.0
        self._frames_captured: int = 0
        self._started_at: Optional[float] = None

    def register_lifecycle_hooks(
        self,
        on_start: Optional[Callable[[], None]] = None,
        on_stop: Optional[Callable[[], None]] = None,
    ) -> None:
        """Register callbacks invoked when video capture starts or stops."""
        with self._lock:
            if on_start is not None and on_start not in self._on_start_hooks:
                self._on_start_hooks.append(on_start)
            if on_stop is not None and on_stop not in self._on_stop_hooks:
                self._on_stop_hooks.append(on_stop)

    def _emit_hooks(self, hooks: list[Callable[[], None]]) -> None:
        for hook in list(hooks):
            try:
                hook()
            except Exception:
                pass

    def _validate_and_build_config(
        self, source_type: SourceType, source: str | int, loop: bool
    ) -> CaptureConfig:
        if source_type == "webcam":
            try:
                index = int(source)
            except (TypeError, ValueError) as exc:
                raise ValueError("Webcam source must be a numeric device index") from exc
            if index < 0:
                raise ValueError("Webcam index must be non-negative")
            return CaptureConfig(
                source_type="webcam",
                target=index,
                label=f"Laptop Webcam #{index}",
                loop_video=False,
            )

        if source_type == "ip_camera":
            url = str(source).strip()
            parsed = urlparse(url)
            if parsed.scheme.lower() not in {"http", "https", "rtsp"} or not parsed.netloc:
                raise ValueError(
                    "IP camera URL must start with http://, https://, or rtsp://"
                )
            return CaptureConfig(
                source_type="ip_camera",
                target=url,
                label=_mask_stream_url(url),
                loop_video=False,
            )

        if source_type == "video_file":
            path = resolve_video_path(str(source).strip())
            if path.suffix.lower() not in ALLOWED_VIDEO_EXTENSIONS:
                raise ValueError("Unsupported video format; use MP4, AVI, or MOV")
            return CaptureConfig(
                source_type="video_file",
                target=str(path),
                label=path.name,
                loop_video=loop,
            )

        raise ValueError(f"Unsupported source_type: {source_type}")

    def _open_capture(self, config: CaptureConfig) -> cv2.VideoCapture:
        if config.source_type == "webcam":
            index = int(config.target)
            # Prefer DirectShow on Windows for faster camera initialization.
            cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
            if not cap.isOpened():
                cap.release()
                cap = cv2.VideoCapture(index)
        else:
            cap = cv2.VideoCapture(str(config.target))

        if config.source_type in {"webcam", "ip_camera"}:
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap

    def start(
        self,
        source_type: SourceType,
        source: str | int,
        loop: bool = True,
        open_timeout: float = 6.0,
    ) -> dict:
        """Start capturing from the requested source, replacing any active stream."""
        config = self._validate_and_build_config(source_type, source, loop)

        self.stop()

        ready_event = threading.Event()
        open_result: dict[str, Optional[str]] = {"error": None}

        with self._lock:
            self._stop_event.clear()
            self.buffer.clear()
            self._config = config
            self._status = "connecting"
            self._message = f"Connecting to {config.label}..."
            self._error = None
            self._resolution = None
            self._source_fps = None
            self._measured_fps = 0.0
            self._frames_captured = 0
            self._started_at = time.time()

            worker = threading.Thread(
                target=self._capture_loop,
                args=(config, ready_event, open_result),
                name=f"aegis-capture-{config.source_type}",
                daemon=True,
            )
            self._worker = worker
            worker.start()

        if not ready_event.wait(timeout=open_timeout):
            self.stop()
            raise TimeoutError(f"Timed out opening {config.label}")

        if open_result["error"] is not None:
            err = open_result["error"]
            self.stop()
            raise RuntimeError(err)

        self._emit_hooks(self._on_start_hooks)
        return self.get_status()

    def _capture_loop(
        self,
        config: CaptureConfig,
        ready_event: threading.Event,
        open_result: dict[str, Optional[str]],
    ) -> None:
        cap: Optional[cv2.VideoCapture] = None
        try:
            cap = self._open_capture(config)
            if not cap.isOpened():
                open_result["error"] = f"Unable to open {config.label}"
                ready_event.set()
                return

            ret, first_frame = cap.read()
            if not ret or first_frame is None:
                open_result["error"] = f"Connected to {config.label}, but no video frames received"
                ready_event.set()
                return

            raw_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            target_fps = raw_fps if 1.0 <= raw_fps <= 120.0 else 25.0
            frame_interval = (
                1.0 / target_fps if config.source_type == "video_file" else 0.0
            )

            entry = self.buffer.push(first_frame)
            with self._lock:
                self._status = "streaming"
                self._message = f"Streaming from {config.label}"
                self._resolution = f"{entry.width}x{entry.height}"
                self._source_fps = round(raw_fps, 2) if raw_fps > 0 else None
                self._frames_captured = 1
                self._measured_fps = round(target_fps, 1)

            ready_event.set()

            last_frame_time = time.perf_counter()
            consecutive_failures = 0

            while not self._stop_event.is_set():
                loop_start = time.perf_counter()
                ret, frame = cap.read()

                if not ret or frame is None:
                    if config.source_type == "video_file":
                        if config.loop_video:
                            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                            ret, frame = cap.read()
                        if not ret or frame is None:
                            with self._lock:
                                self._status = "eof"
                                self._message = f"Playback finished: {config.label}"
                            break
                    else:
                        consecutive_failures += 1
                        if consecutive_failures >= 15:
                            with self._lock:
                                self._status = "error"
                                self._error = f"Lost connection to {config.label}"
                                self._message = self._error
                            break
                        self._stop_event.wait(0.05)
                        continue

                consecutive_failures = 0
                entry = self.buffer.push(frame)

                now = time.perf_counter()
                dt = max(now - last_frame_time, 1e-4)
                last_frame_time = now
                instant_fps = 1.0 / dt

                with self._lock:
                    self._frames_captured += 1
                    self._resolution = f"{entry.width}x{entry.height}"
                    self._measured_fps = round(
                        0.85 * self._measured_fps + 0.15 * instant_fps, 1
                    )

                if frame_interval > 0:
                    elapsed = time.perf_counter() - loop_start
                    remaining = frame_interval - elapsed
                    if remaining > 0.001:
                        self._stop_event.wait(remaining)
        except Exception as exc:
            open_result["error"] = f"Capture error on {config.label}: {exc}"
            with self._lock:
                self._status = "error"
                self._error = str(exc)
                self._message = self._error
            ready_event.set()
        finally:
            if cap is not None:
                cap.release()
            with self._lock:
                if self._status == "streaming":
                    self._status = "idle"
                    self._message = "Monitoring stopped"
            self._emit_hooks(self._on_stop_hooks)

    def stop(self) -> dict:
        """Stop active video capture and release hardware/stream resources."""
        with self._lock:
            worker = self._worker
            self._stop_event.set()

        if worker is not None and worker.is_alive():
            worker.join(timeout=3.0)

        self._emit_hooks(self._on_stop_hooks)
        self.buffer.clear()
        with self._lock:
            self._worker = None
            self._config = None
            self._status = "idle"
            self._message = "No camera connected"
            self._error = None
            self._resolution = None
            self._source_fps = None
            self._measured_fps = 0.0
            self._frames_captured = 0
            self._started_at = None

        return self.get_status()

    def is_monitoring(self) -> bool:
        with self._lock:
            return (
                self._worker is not None
                and self._worker.is_alive()
                and self._status in {"connecting", "streaming"}
            )

    def get_status(self) -> dict:
        """Return complete monitoring and buffer status for API/UI consumption."""
        with self._lock:
            active = (
                self._worker is not None
                and self._worker.is_alive()
                and self._status in {"connecting", "streaming"}
            )
            buf = self.buffer.stats()
            return {
                "monitoring": active,
                "status": self._status,
                "source": self._config.label if self._config else None,
                "source_type": self._config.source_type if self._config else None,
                "loop_video": self._config.loop_video if self._config else False,
                "resolution": self._resolution,
                "fps": self._measured_fps if active else 0.0,
                "source_fps": self._source_fps,
                "frames_captured": self._frames_captured,
                "buffer_size": buf["buffer_size"],
                "buffer_capacity": buf["buffer_capacity"],
                "uptime_seconds": (
                    round(time.time() - self._started_at, 1)
                    if active and self._started_at
                    else 0.0
                ),
                "message": self._message,
                "error": self._error,
            }

    def next_mjpeg_chunk(
        self, last_frame_id: int, timeout: float = 0.25
    ) -> Tuple[int, Optional[bytes]]:
        """Wait for a newer frame and return `(frame_id, multipart_jpeg_chunk)`."""
        entry = self.buffer.wait_for_frame(last_frame_id, timeout=timeout)
        if entry is None:
            return last_frame_id, None

        jpeg = self.buffer.encode_entry_jpeg(entry, quality=self.jpeg_quality)
        if jpeg is None:
            return entry.frame_id, None

        header = (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n"
            + f"Content-Length: {len(jpeg)}\r\n\r\n".encode("ascii")
        )
        return entry.frame_id, header + jpeg + b"\r\n"

    def iter_mjpeg(self, max_preview_fps: float = 25.0) -> Iterator[bytes]:
        """Yield MJPEG multipart chunks from the latest buffered frames."""
        min_interval = 1.0 / max_preview_fps if max_preview_fps > 0 else 0.0
        last_frame_id = 0
        last_sent = 0.0

        while self.is_monitoring():
            if min_interval > 0 and last_sent > 0:
                elapsed = time.perf_counter() - last_sent
                if elapsed < min_interval:
                    time.sleep(min_interval - elapsed)

            new_id, chunk = self.next_mjpeg_chunk(last_frame_id, timeout=0.3)
            if chunk is None:
                continue

            last_frame_id = new_id
            last_sent = time.perf_counter()
            yield chunk

    def probe_webcams(self, max_index: int = 3) -> list[dict]:
        """Discover available local webcam indices without disrupting an active webcam."""
        cameras: list[dict] = []
        active_index: Optional[int] = None
        with self._lock:
            if (
                self._config is not None
                and self._config.source_type == "webcam"
                and self.is_monitoring()
            ):
                active_index = int(self._config.target)

        for idx in range(max_index):
            if active_index == idx:
                cameras.append(
                    {
                        "index": idx,
                        "name": f"Laptop Webcam #{idx}",
                        "resolution": self._resolution or "Active",
                        "in_use": True,
                    }
                )
                continue

            cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
            if not cap.isOpened() and (os.name != "nt" or idx == 0):
                cap.release()
                cap = cv2.VideoCapture(idx)
            if cap.isOpened():
                width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
                height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
                cameras.append(
                    {
                        "index": idx,
                        "name": f"Laptop Webcam #{idx}",
                        "resolution": f"{width}x{height}" if width and height else "Available",
                        "in_use": False,
                    }
                )
            cap.release()

        return cameras


# Shared singleton instance used across API routes and app lifecycle.
video_manager = VideoSourceManager(buffer_capacity=30, jpeg_quality=80)
