"""YOLOv11 posture & fall detection analyzer (melihuzunoglu/human-fall-detection)."""

from dataclasses import dataclass
from pathlib import Path
import threading
import time
from typing import Optional

import numpy as np
import torch
from ultralytics import YOLO

BACKEND_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ACTION_WEIGHTS = BACKEND_ROOT / "weights" / "action" / "fall_detection_yolo11.pt"

POSTURE_LABELS = {
    0: "Fallen",
    1: "Sitting",
    2: "Standing",
}


def _box_iou(box_a: list[int], box_b: list[int]) -> float:
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    ix1 = max(ax1, bx1)
    iy1 = max(ay1, by1)
    ix2 = min(ax2, bx2)
    iy2 = min(ay2, by2)
    iw = max(0, ix2 - ix1)
    ih = max(0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0:
        return 0.0
    area_a = max(1, (ax2 - ax1) * (ay2 - ay1))
    area_b = max(1, (bx2 - bx1) * (by2 - by1))
    return inter / float(area_a + area_b - inter)


@dataclass
class PostureDetection:
    """Single detected person posture from the pretrained fall-detection model."""

    class_id: int
    label: str
    confidence: float
    bbox: list[int]
    person_label: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "class_id": self.class_id,
            "label": self.label,
            "confidence": round(self.confidence, 4),
            "confidence_pct": round(self.confidence * 100.0, 1),
            "bbox": self.bbox,
            "person_label": self.person_label,
        }


class DistressAnalyzer:
    """Runs pretrained YOLOv11 fall/posture detection (Fallen, Sitting, Standing)."""

    MODEL_NAME = "Human Fall Detection (YOLOv11)"
    MODEL_REPO = "melihuzunoglu/human-fall-detection"
    ARCHITECTURE = "YOLOv11n Object Detection"
    LICENSE = "AGPL-3.0"
    SUPPORTED_CLASSES = ["Fallen", "Sitting", "Standing"]
    UNSUPPORTED_NOTE = (
        "Detects Fallen (falling / lying on ground), Sitting, and Standing only; "
        "general physical struggling is monitored by Phase 4 violence detection."
    )

    def __init__(
        self,
        weights_path: Path = DEFAULT_ACTION_WEIGHTS,
        imgsz: Optional[int] = None,
        conf: float = 0.35,
    ) -> None:
        self.weights_path = Path(weights_path)
        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        self.use_half = self.device.startswith("cuda")
        self.imgsz = imgsz if imgsz is not None else (640 if self.use_half else 320)
        self.conf = conf

        self._model_lock = threading.Lock()
        self._model: Optional[YOLO] = None

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def ensure_loaded(self) -> YOLO:
        """Lazy-load fall-detection YOLO weights once on first use."""
        with self._model_lock:
            if self._model is None:
                if not self.weights_path.exists():
                    raise FileNotFoundError(
                        f"Distress weights not found at {self.weights_path}"
                    )
                self._model = YOLO(str(self.weights_path))
            return self._model

    @staticmethod
    def match_tracked_person(
        posture_bbox: list[int], tracked_persons: Optional[list[dict]]
    ) -> Optional[str]:
        """Match a posture box to the closest ByteTrack person by IoU."""
        if not tracked_persons:
            return None
        best_label = None
        best_iou = 0.20
        for person in tracked_persons:
            iou = _box_iou(posture_bbox, person.get("bbox", [0, 0, 0, 0]))
            if iou > best_iou:
                best_iou = iou
                best_label = person.get("label")
        return best_label

    def analyze_frame(
        self,
        frame: np.ndarray,
        tracked_persons: Optional[list[dict]] = None,
    ) -> dict:
        """Run posture/fall detection on a single BGR frame."""
        model = self.ensure_loaded()

        t0 = time.perf_counter()
        with self._model_lock:
            results = model.predict(
                frame,
                imgsz=self.imgsz,
                conf=self.conf,
                device=self.device,
                half=self.use_half,
                verbose=False,
            )
        infer_ms = (time.perf_counter() - t0) * 1000.0

        postures: list[PostureDetection] = []
        counts = {"Fallen": 0, "Sitting": 0, "Standing": 0}
        max_fallen_conf = 0.0

        if results and results[0].boxes is not None and len(results[0].boxes) > 0:
            boxes = results[0].boxes
            xyxy_list = boxes.xyxy.cpu().tolist()
            conf_list = boxes.conf.cpu().tolist()
            cls_list = boxes.cls.int().cpu().tolist()

            for coords, score, cls_id in zip(xyxy_list, conf_list, cls_list):
                label = POSTURE_LABELS.get(int(cls_id), f"Class {cls_id}")
                bbox = [int(round(v)) for v in coords]
                person_label = self.match_tracked_person(bbox, tracked_persons)
                postures.append(
                    PostureDetection(
                        class_id=int(cls_id),
                        label=label,
                        confidence=float(score),
                        bbox=bbox,
                        person_label=person_label,
                    )
                )
                if label in counts:
                    counts[label] += 1
                if label == "Fallen":
                    max_fallen_conf = max(max_fallen_conf, float(score))

        postures.sort(key=lambda item: (item.class_id, -item.confidence))
        return {
            "postures": postures,
            "fallen_count": counts["Fallen"],
            "sitting_count": counts["Sitting"],
            "standing_count": counts["Standing"],
            "max_fallen_confidence": max_fallen_conf,
            "inference_ms": infer_ms,
            "timestamp": time.time(),
        }
