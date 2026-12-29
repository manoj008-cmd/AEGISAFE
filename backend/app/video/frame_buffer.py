"""Thread-safe bounded ring buffer for recent video frames."""

from collections import deque
from dataclasses import dataclass
import threading
import time
from typing import Optional

import cv2
import numpy as np


@dataclass
class FrameEntry:
    """Single buffered video frame and cached JPEG preview."""

    frame_id: int
    timestamp: float
    frame: np.ndarray
    width: int
    height: int
    jpeg_bytes: Optional[bytes] = None


class FrameBuffer:
    """Bounded FIFO ring buffer that keeps only the most recent N frames in RAM."""

    def __init__(self, max_frames: int = 30) -> None:
        if max_frames < 1:
            raise ValueError("max_frames must be at least 1")
        self._max_frames = max_frames
        self._frames: deque[FrameEntry] = deque(maxlen=max_frames)
        self._condition = threading.Condition()
        self._next_id = 1

    @property
    def capacity(self) -> int:
        return self._max_frames

    def push(self, frame: np.ndarray) -> FrameEntry:
        """Append a BGR frame to the buffer and notify waiting stream consumers."""
        height, width = frame.shape[:2]
        with self._condition:
            entry = FrameEntry(
                frame_id=self._next_id,
                timestamp=time.time(),
                frame=frame,
                width=width,
                height=height,
            )
            self._next_id += 1
            self._frames.append(entry)
            self._condition.notify_all()
            return entry

    def get_latest(self) -> Optional[FrameEntry]:
        """Return the newest buffered frame entry, if available."""
        with self._condition:
            if not self._frames:
                return None
            return self._frames[-1]

    def get_recent(self, count: int) -> list[FrameEntry]:
        """Return up to `count` most recent frame entries in chronological order."""
        if count <= 0:
            return []
        with self._condition:
            items = list(self._frames)
        return items[-count:]

    def wait_for_frame(
        self, last_frame_id: int, timeout: float = 1.0
    ) -> Optional[FrameEntry]:
        """Block until a frame newer than `last_frame_id` arrives or timeout expires."""
        with self._condition:
            if self._frames and self._frames[-1].frame_id > last_frame_id:
                return self._frames[-1]
            self._condition.wait(timeout=timeout)
            if self._frames and self._frames[-1].frame_id > last_frame_id:
                return self._frames[-1]
            return None

    def encode_entry_jpeg(
        self, entry: FrameEntry, quality: int = 80
    ) -> Optional[bytes]:
        """Encode a FrameEntry as JPEG once and cache the result on the entry."""
        if entry.jpeg_bytes is not None:
            return entry.jpeg_bytes

        ok, encoded = cv2.imencode(
            ".jpg", entry.frame, [int(cv2.IMWRITE_JPEG_QUALITY), quality]
        )
        if not ok:
            return None
        data = encoded.tobytes()
        entry.jpeg_bytes = data
        return data

    def get_latest_jpeg(self, quality: int = 80) -> Optional[bytes]:
        """Return JPEG bytes for the latest frame, or None when buffer is empty."""
        entry = self.get_latest()
        if entry is None:
            return None
        return self.encode_entry_jpeg(entry, quality=quality)

    def clear(self) -> None:
        """Remove all buffered frames and wake any waiting consumers."""
        with self._condition:
            self._frames.clear()
            self._condition.notify_all()

    def stats(self) -> dict:
        """Return current buffer occupancy and latest frame metadata."""
        with self._condition:
            latest = self._frames[-1] if self._frames else None
            return {
                "buffer_size": len(self._frames),
                "buffer_capacity": self._max_frames,
                "latest_frame_id": latest.frame_id if latest else None,
                "latest_timestamp": latest.timestamp if latest else None,
            }
