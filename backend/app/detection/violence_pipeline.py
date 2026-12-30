"""Independent background violence-detection pipeline with temporal validation."""

from collections import deque
import threading
import time
from typing import Optional

import torch

from app.detection.pipeline import DetectionPipeline, detection_pipeline
from app.detection.violence_classifier import ViolenceClassifier, ViolencePrediction
from app.video.source_manager import VideoSourceManager


class TemporalViolenceValidator:
    """Requires multi-clip consistency before raising a confirmed violence alert."""

    def __init__(
        self,
        window_size: int = 5,
        clip_threshold: float = 0.70,
        smoothed_threshold: float = 0.65,
        required_consecutive: int = 3,
    ) -> None:
        self.window_size = window_size
        self.clip_threshold = clip_threshold
        self.smoothed_threshold = smoothed_threshold
        self.required_consecutive = required_consecutive

        self._history: deque[float] = deque(maxlen=window_size)
        self._consecutive_hits: int = 0

    def reset(self) -> None:
        self._history.clear()
        self._consecutive_hits = 0

    def update(self, violent_probability: float) -> dict:
        self._history.append(violent_probability)
        smoothed = sum(self._history) / len(self._history)

        if violent_probability >= self.clip_threshold:
            self._consecutive_hits += 1
        else:
            self._consecutive_hits = 0

        recent_hits = sum(1 for p in list(self._history)[-3:] if p >= self.clip_threshold)

        if (
            self._consecutive_hits >= self.required_consecutive
            or (recent_hits >= 2 and smoothed >= self.smoothed_threshold)
        ):
            status = "VIOLENCE_CONFIRMED"
            alert_active = True
        elif violent_probability >= self.clip_threshold or smoothed >= 0.55:
            status = "SUSPICIOUS"
            alert_active = False
        else:
            status = "NORMAL"
            alert_active = False

        return {
            "status": status,
            "alert_active": alert_active,
            "smoothed_probability": round(smoothed, 4),
            "consecutive_hits": self._consecutive_hits,
        }


class ViolencePipeline:
    """Evaluates temporal frame clips asynchronously without blocking YOLO11n."""

    def __init__(
        self,
        classifier: Optional[ViolenceClassifier] = None,
        person_pipeline: Optional[DetectionPipeline] = None,
        eval_interval_sec: Optional[float] = None,
        min_clip_frames: int = 16,
        person_grace_sec: float = 2.5,
    ) -> None:
        self.classifier = classifier or ViolenceClassifier()
        self.person_pipeline = person_pipeline or detection_pipeline
        self.eval_interval_sec = (
            eval_interval_sec
            if eval_interval_sec is not None
            else (1.0 if torch.cuda.is_available() else 2.5)
        )
        self.min_clip_frames = min_clip_frames
        self.person_grace_sec = person_grace_sec

        self.validator = TemporalViolenceValidator()
        self._source_manager: Optional[VideoSourceManager] = None
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._worker: Optional[threading.Thread] = None

        self._enabled: bool = True
        self._active: bool = False
        self._status: str = "IDLE"
        self._alert_active: bool = False
        self._violent_probability: float = 0.0
        self._non_violent_probability: float = 1.0
        self._smoothed_probability: float = 0.0
        self._predicted_label: str = "Non-Violent"
        self._consecutive_hits: int = 0
        self._inference_ms: float = 0.0
        self._clips_evaluated: int = 0
        self._scene_gate: str = "idle"
        self._last_updated: Optional[float] = None
        self._error: Optional[str] = None
        self._recent_predictions: deque[dict] = deque(maxlen=10)
        self._last_person_seen_at: float = 0.0

    def attach(self, source_manager: VideoSourceManager) -> None:
        """Bind start/stop lifecycle hooks to the shared VideoSourceManager."""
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
                self._active = False
                self._status = "DISABLED"
                self._alert_active = False
                self._scene_gate = "disabled"
        if self._enabled and self._source_manager and self._source_manager.is_monitoring():
            self.start()
        return self.get_status()

    def start(self) -> None:
        """Reset temporal state and start background clip classification."""
        if self._source_manager is None:
            return

        self.stop()

        with self._lock:
            if not self._enabled:
                self._status = "DISABLED"
                return
            self._stop_event.clear()
            self.validator.reset()
            self._active = True
            self._status = "BUFFERING"
            self._alert_active = False
            self._violent_probability = 0.0
            self._non_violent_probability = 1.0
            self._smoothed_probability = 0.0
            self._predicted_label = "Non-Violent"
            self._consecutive_hits = 0
            self._inference_ms = 0.0
            self._clips_evaluated = 0
            self._scene_gate = "buffering"
            self._last_updated = None
            self._error = None
            self._recent_predictions.clear()
            self._last_person_seen_at = 0.0

            worker = threading.Thread(
                target=self._run_loop,
                name="aegis-violence-classifier",
                daemon=True,
            )
            self._worker = worker
            worker.start()

    def stop(self) -> None:
        """Stop the violence classifier worker and reset live state."""
        with self._lock:
            worker = self._worker
            self._stop_event.set()

        if (
            worker is not None
            and worker.is_alive()
            and worker is not threading.current_thread()
        ):
            worker.join(timeout=3.0)

        with self._lock:
            self.validator.reset()
            self._worker = None
            self._active = False
            self._status = "IDLE" if self._enabled else "DISABLED"
            self._alert_active = False
            self._violent_probability = 0.0
            self._non_violent_probability = 1.0
            self._smoothed_probability = 0.0
            self._predicted_label = "Non-Violent"
            self._consecutive_hits = 0
            self._inference_ms = 0.0
            self._clips_evaluated = 0
            self._scene_gate = "idle"
            self._last_updated = None
            self._error = None
            self._recent_predictions.clear()

    def _should_wait_for_person_detector(self) -> bool:
        """Wait for initial YOLO11n warmup before running the empty-scene gate."""
        det_status = self.person_pipeline.get_status()
        if not det_status["enabled"] or not det_status["tracking_active"]:
            return False
        if det_status["error"] is not None:
            return False
        return det_status["frames_processed"] < 2

    def _should_skip_empty_scene(self) -> bool:
        """Avoid false alarms on empty rooms when YOLO11n detects zero people."""
        det_status = self.person_pipeline.get_status()
        if not det_status["enabled"] or not det_status["tracking_active"]:
            return False
        if det_status["frames_processed"] < 2:
            return False

        now = time.time()
        if det_status["people_count"] > 0:
            self._last_person_seen_at = now
            return False

        return (now - self._last_person_seen_at) > self.person_grace_sec

    def _run_loop(self) -> None:
        assert self._source_manager is not None
        try:
            self.classifier.ensure_loaded()
        except Exception as exc:
            with self._lock:
                self._active = False
                self._status = "ERROR"
                self._error = f"Failed to load violence model: {exc}"
            return

        last_frame_id = 0

        while not self._stop_event.is_set() and self._source_manager.is_monitoring():
            cycle_start = time.perf_counter()

            if not self.enabled:
                self._stop_event.wait(0.2)
                continue

            entries = self._source_manager.buffer.get_recent(30)
            if len(entries) < self.min_clip_frames:
                with self._lock:
                    self._status = "BUFFERING"
                    self._scene_gate = f"buffering ({len(entries)}/{self.min_clip_frames})"
                self._stop_event.wait(0.25)
                continue

            newest_id = entries[-1].frame_id
            if newest_id == last_frame_id:
                self._stop_event.wait(0.15)
                continue
            last_frame_id = newest_id

            if self._should_wait_for_person_detector():
                with self._lock:
                    self._status = "BUFFERING"
                    self._scene_gate = "waiting_person_detector"
                self._stop_event.wait(0.2)
                continue

            if self._should_skip_empty_scene():
                val = self.validator.update(0.0)
                with self._lock:
                    self._status = "NORMAL"
                    self._alert_active = False
                    self._violent_probability = 0.0
                    self._non_violent_probability = 1.0
                    self._smoothed_probability = val["smoothed_probability"]
                    self._predicted_label = "Non-Violent"
                    self._consecutive_hits = val["consecutive_hits"]
                    self._scene_gate = "no_people"
                    self._last_updated = time.time()
                self._stop_event.wait(self.eval_interval_sec)
                continue

            frames = [entry.frame for entry in entries]
            try:
                pred: ViolencePrediction = self.classifier.predict_clip(frames)
            except Exception as exc:
                with self._lock:
                    self._error = f"Violence inference error: {exc}"
                self._stop_event.wait(0.5)
                continue

            val = self.validator.update(pred.violent_probability)
            record = {
                **pred.to_dict(),
                "status": val["status"],
                "smoothed_probability": val["smoothed_probability"],
                "smoothed_pct": round(val["smoothed_probability"] * 100.0, 1),
                "alert_active": val["alert_active"],
            }

            with self._lock:
                self._status = val["status"]
                self._alert_active = val["alert_active"]
                self._violent_probability = round(pred.violent_probability, 4)
                self._non_violent_probability = round(pred.non_violent_probability, 4)
                self._smoothed_probability = val["smoothed_probability"]
                self._predicted_label = pred.predicted_label
                self._consecutive_hits = val["consecutive_hits"]
                self._inference_ms = round(pred.inference_ms, 1)
                self._clips_evaluated += 1
                self._scene_gate = "active"
                self._last_updated = pred.timestamp
                self._error = None
                self._recent_predictions.appendleft(record)

            elapsed = time.perf_counter() - cycle_start
            remaining = self.eval_interval_sec - elapsed
            if remaining > 0.05:
                self._stop_event.wait(remaining)

        with self._lock:
            self._active = False

    def get_status(self) -> dict:
        with self._lock:
            return {
                "enabled": self._enabled,
                "active": self._active,
                "status": self._status,
                "alert_active": self._alert_active,
                "model_name": self.classifier.MODEL_NAME,
                "model_repo": self.classifier.MODEL_REPO,
                "architecture": self.classifier.ARCHITECTURE,
                "license": self.classifier.LICENSE,
                "runtime": "ONNX Runtime (CPU)",
                "model_loaded": self.classifier.is_loaded,
                "labels": self.classifier.labels,
                "violent_probability": self._violent_probability,
                "violent_pct": round(self._violent_probability * 100.0, 1),
                "non_violent_probability": self._non_violent_probability,
                "smoothed_probability": self._smoothed_probability,
                "smoothed_pct": round(self._smoothed_probability * 100.0, 1),
                "predicted_label": self._predicted_label,
                "consecutive_hits": self._consecutive_hits,
                "required_hits": self.validator.required_consecutive,
                "threshold": self.validator.clip_threshold,
                "inference_ms": self._inference_ms,
                "clips_evaluated": self._clips_evaluated,
                "eval_interval_sec": self.eval_interval_sec,
                "scene_gate": self._scene_gate,
                "last_updated": self._last_updated,
                "error": self._error,
                "recent_predictions": list(self._recent_predictions),
            }


violence_pipeline = ViolencePipeline()
