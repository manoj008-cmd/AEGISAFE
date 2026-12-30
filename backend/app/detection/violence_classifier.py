"""Pretrained ONNX violence classifier (Aleris X3D-M + ResNet18 Fusion)."""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import threading
import time
from typing import Optional

import cv2
import numpy as np
import onnxruntime as ort

BACKEND_ROOT = Path(__file__).resolve().parents[2]
VIOLENCE_WEIGHTS_DIR = BACKEND_ROOT / "weights" / "violence"
DEFAULT_ONNX_PATH = VIOLENCE_WEIGHTS_DIR / "aleris-violence-detector-x3d-resnet18.onnx"
DEFAULT_LABELS_PATH = VIOLENCE_WEIGHTS_DIR / "labels.json"
DEFAULT_PREPROC_PATH = VIOLENCE_WEIGHTS_DIR / "preprocessing_config.json"

IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


@dataclass
class ViolencePrediction:
    """Single-clip classification output from the pretrained violence model."""

    predicted_label: str
    violent_probability: float
    non_violent_probability: float
    confidence: float
    inference_ms: float
    timestamp: float

    def to_dict(self) -> dict:
        return {
            "predicted_label": self.predicted_label,
            "violent_probability": round(self.violent_probability, 4),
            "violent_pct": round(self.violent_probability * 100.0, 1),
            "non_violent_probability": round(self.non_violent_probability, 4),
            "confidence": round(self.confidence, 4),
            "inference_ms": round(self.inference_ms, 1),
            "timestamp": self.timestamp,
        }


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits)
    exps = np.exp(shifted)
    return exps / np.sum(exps)


class ViolenceClassifier:
    """Runs Aleris X3D-M + ResNet18 ONNX violence classification on 16-frame clips."""

    MODEL_NAME = "Aleris Violence Detector (X3D-M + ResNet18)"
    MODEL_REPO = "mostafaalazzaly/aleris-violence-detector-x3d-resnet18"
    ARCHITECTURE = "X3D-M + ResNet18 Fusion (ONNX)"
    LICENSE = "Apache-2.0"

    def __init__(
        self,
        onnx_path: Path = DEFAULT_ONNX_PATH,
        labels_path: Path = DEFAULT_LABELS_PATH,
        preproc_path: Path = DEFAULT_PREPROC_PATH,
    ) -> None:
        self.onnx_path = Path(onnx_path)
        self.labels_path = Path(labels_path)
        self.preproc_path = Path(preproc_path)

        self.labels = self._load_labels()
        preproc = self._load_preproc()
        self.num_frames = int(preproc.get("num_frames", 16))
        self.image_size = int(preproc.get("image_size", 224))

        self._session_lock = threading.Lock()
        self._session: Optional[ort.InferenceSession] = None
        self._input_name: str = "input"

    def _load_labels(self) -> dict[int, str]:
        if self.labels_path.exists():
            raw = json.loads(self.labels_path.read_text(encoding="utf-8"))
            return {int(k): str(v) for k, v in raw.items()}
        return {0: "Non-Violent", 1: "Violent"}

    def _load_preproc(self) -> dict:
        if self.preproc_path.exists():
            return json.loads(self.preproc_path.read_text(encoding="utf-8"))
        return {"num_frames": 16, "image_size": 224, "channels": 3, "input_format": "B,T,C,H,W"}

    @property
    def is_loaded(self) -> bool:
        return self._session is not None

    def ensure_loaded(self) -> ort.InferenceSession:
        """Lazy-load ONNX Runtime session on CPU so GTX 1650 VRAM stays free."""
        with self._session_lock:
            if self._session is None:
                if not self.onnx_path.exists():
                    raise FileNotFoundError(
                        f"Violence ONNX weights not found at {self.onnx_path}"
                    )
                opts = ort.SessionOptions()
                opts.intra_op_num_threads = max(1, min(2, os.cpu_count() or 1))
                opts.inter_op_num_threads = 1
                self._session = ort.InferenceSession(
                    str(self.onnx_path),
                    sess_options=opts,
                    providers=["CPUExecutionProvider"],
                )
                self._input_name = self._session.get_inputs()[0].name
            return self._session

    def preprocess_frames(self, frames: list[np.ndarray]) -> np.ndarray:
        """Sample `num_frames` BGR frames and format as `(1, T, C, H, W)` float32."""
        if not frames:
            raise ValueError("Cannot preprocess an empty frame list")

        indices = np.linspace(0, len(frames) - 1, self.num_frames, dtype=int)
        processed = np.empty(
            (self.num_frames, 3, self.image_size, self.image_size), dtype=np.float32
        )

        for out_idx, src_idx in enumerate(indices):
            frame = frames[int(src_idx)]
            resized = cv2.resize(
                frame,
                (self.image_size, self.image_size),
                interpolation=cv2.INTER_LINEAR,
            )
            rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
            normed = (rgb - IMAGENET_MEAN) / IMAGENET_STD
            processed[out_idx] = np.transpose(normed, (2, 0, 1))

        return processed[np.newaxis, ...]

    def predict_clip(self, frames: list[np.ndarray]) -> ViolencePrediction:
        """Run violence inference on a temporal clip of BGR frames."""
        session = self.ensure_loaded()
        tensor = self.preprocess_frames(frames)

        t0 = time.perf_counter()
        with self._session_lock:
            outputs = session.run(None, {self._input_name: tensor})
        infer_ms = (time.perf_counter() - t0) * 1000.0

        logits = np.asarray(outputs[0][0], dtype=np.float32)
        probs = _softmax(logits)

        non_violent_prob = float(probs[0])
        violent_prob = float(probs[1])
        pred_idx = int(np.argmax(probs))
        label = self.labels.get(pred_idx, "Violent" if pred_idx == 1 else "Non-Violent")

        return ViolencePrediction(
            predicted_label=label,
            violent_probability=violent_prob,
            non_violent_probability=non_violent_prob,
            confidence=float(probs[pred_idx]),
            inference_ms=infer_ms,
            timestamp=time.time(),
        )
