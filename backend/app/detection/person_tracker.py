"""YOLO11n person detection and ByteTrack multi-object tracking service."""

from dataclasses import dataclass
from pathlib import Path
import threading
from typing import Optional

import cv2
import numpy as np
import torch
from ultralytics import YOLO

BACKEND_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_YOLO_WEIGHTS = BACKEND_ROOT / "weights" / "yolo11n.pt"
PERSON_CLASS_ID = 0

# Distinct BGR palette for consistent per-ID bounding box colors.
_TRACK_PALETTE = [
    (34, 197, 94),    # green
    (250, 204, 21),   # yellow/amber
    (56, 189, 248),   # sky blue
    (244, 114, 182),  # pink
    (167, 139, 250),  # violet
    (251, 146, 60),   # orange
]


@dataclass
class TrackedPerson:
    """Single detected and tracked person in the current frame."""

    track_id: int
    label: str
    confidence: float
    bbox: list[int]

    def to_dict(self) -> dict:
        return {
            "track_id": self.track_id,
            "label": self.label,
            "confidence": round(self.confidence, 4),
            "confidence_pct": round(self.confidence * 100.0, 1),
            "bbox": self.bbox,
        }


class PersonTracker:
    """Runs pretrained YOLO11n + ByteTrack person detection optimized for GTX 1650."""

    def __init__(
        self,
        weights_path: Path = DEFAULT_YOLO_WEIGHTS,
        imgsz: Optional[int] = None,
        conf: float = 0.35,
        tracker_config: str = "bytetrack.yaml",
    ) -> None:
        self.weights_path = Path(weights_path)
        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        self.use_half = self.device.startswith("cuda")
        self.imgsz = imgsz if imgsz is not None else (640 if self.use_half else 320)
        self.conf = conf
        self.tracker_config = tracker_config

        self._model_lock = threading.Lock()
        self._model: Optional[YOLO] = None

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def ensure_loaded(self) -> YOLO:
        """Load the YOLO11n model once on first use."""
        with self._model_lock:
            if self._model is None:
                model_ref = (
                    str(self.weights_path)
                    if self.weights_path.exists()
                    else "yolo11n.pt"
                )
                self._model = YOLO(model_ref)
            return self._model

    def reset(self) -> None:
        """Reset ByteTrack internal state so IDs start fresh for a new source."""
        with self._model_lock:
            if self._model is not None:
                self._model.predictor = None

    def detect_and_track(
        self, frame: np.ndarray, draw: bool = True
    ) -> tuple[list[TrackedPerson], np.ndarray]:
        """Detect and track people in a BGR frame, optionally drawing boxes."""
        model = self.ensure_loaded()

        with self._model_lock:
            results = model.track(
                frame,
                persist=True,
                classes=[PERSON_CLASS_ID],
                imgsz=self.imgsz,
                conf=self.conf,
                tracker=self.tracker_config,
                device=self.device,
                half=self.use_half,
                verbose=False,
            )

        detections: list[TrackedPerson] = []
        if results and results[0].boxes is not None and len(results[0].boxes) > 0:
            boxes = results[0].boxes
            xyxy_list = boxes.xyxy.cpu().tolist()
            conf_list = boxes.conf.cpu().tolist()
            id_list = (
                boxes.id.int().cpu().tolist()
                if boxes.id is not None
                else [None] * len(xyxy_list)
            )

            next_fallback_id = 1
            used_ids = {tid for tid in id_list if tid is not None}

            for coords, score, raw_id in zip(xyxy_list, conf_list, id_list):
                if raw_id is not None:
                    track_id = int(raw_id)
                else:
                    while next_fallback_id in used_ids:
                        next_fallback_id += 1
                    track_id = next_fallback_id
                    used_ids.add(track_id)

                x1, y1, x2, y2 = [int(round(v)) for v in coords]
                detections.append(
                    TrackedPerson(
                        track_id=track_id,
                        label=f"Person {track_id}",
                        confidence=float(score),
                        bbox=[x1, y1, x2, y2],
                    )
                )

        detections.sort(key=lambda person: person.track_id)
        annotated = self.draw_detections(frame, detections) if draw else frame
        return detections, annotated

    @staticmethod
    def draw_detections(
        frame: np.ndarray, detections: list[TrackedPerson]
    ) -> np.ndarray:
        """Draw bounding boxes, Person IDs, and confidence badges onto a frame copy."""
        canvas = frame.copy()
        height, width = canvas.shape[:2]

        for person in detections:
            x1, y1, x2, y2 = person.bbox
            x1 = max(0, min(x1, width - 1))
            y1 = max(0, min(y1, height - 1))
            x2 = max(0, min(x2, width - 1))
            y2 = max(0, min(y2, height - 1))

            color = _TRACK_PALETTE[(person.track_id - 1) % len(_TRACK_PALETTE)]
            cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 2)

            text = f"{person.label}  {person.confidence * 100:.1f}%"
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.55
            thickness = 2
            (tw, th), baseline = cv2.getTextSize(text, font, font_scale, thickness)

            label_top = max(0, y1 - th - baseline - 8)
            label_bottom = label_top + th + baseline + 8
            label_right = min(width, x1 + tw + 12)

            cv2.rectangle(
                canvas,
                (x1, label_top),
                (label_right, label_bottom),
                color,
                -1,
            )
            cv2.putText(
                canvas,
                text,
                (x1 + 6, label_bottom - baseline - 4),
                font,
                font_scale,
                (10, 14, 24),
                thickness,
                cv2.LINE_AA,
            )

        return canvas
