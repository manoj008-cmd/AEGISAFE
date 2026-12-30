"""Independent background distress/fall-analysis pipeline with temporal confirmation."""

from collections import deque
import threading
import time
from typing import Optional

import torch

from app.detection.distress_analyzer import DistressAnalyzer
from app.detection.pipeline import DetectionPipeline, detection_pipeline
from app.video.source_manager import VideoSourceManager


class TemporalDistressValidator:
    """Confirms sustained Fallen / lying postures across consecutive checks."""

    def __init__(
        self,
        required_hits: int = 3,
        confidence_threshold: float = 0.45,
        prolonged_lying_sec: float = 4.0,
    ) -> None:
        self.required_hits = required_hits
        self.confidence_threshold = confidence_threshold
        self.prolonged_lying_sec = prolonged_lying_sec

        self._consecutive_hits: int = 0
        self._fallen_started_at: Optional[float] = None

    def reset(self) -> None:
        self._consecutive_hits = 0
        self._fallen_started_at = None

    def update(
        self,
        fallen_count: int,
        max_fallen_confidence: float,
        sitting_count: int = 0,
        standing_count: int = 0,
        now: Optional[float] = None,
    ) -> dict:
        ts = time.time() if now is None else now
        is_fallen = fallen_count > 0 and max_fallen_confidence >= self.confidence_threshold

        if is_fallen:
            self._consecutive_hits += 1
            if self._fallen_started_at is None:
                self._fallen_started_at = ts
            duration_sec = max(0.0, ts - self._fallen_started_at)
        else:
            self._consecutive_hits = 0
            self._fallen_started_at = None
            duration_sec = 0.0

        if is_fallen and duration_sec >= self.prolonged_lying_sec and self._consecutive_hits >= self.required_hits:
            status = "PROLONGED_LYING"
            alert_active = True
            action_summary = "Person lying on ground (prolonged)"
        elif is_fallen and self._consecutive_hits >= self.required_hits:
            status = "FALL_DETECTED"
            alert_active = True
            action_summary = "Person falling / on ground"
        elif is_fallen:
            status = "POSSIBLE_FALL"
            alert_active = False
            action_summary = "Potential fall detected (validating)"
        else:
            status = "NORMAL"
            alert_active = False
            if sitting_count > 0 or standing_count > 0:
                action_summary = "Normal posture (Sitting / Standing)"
            else:
                action_summary = "Monitoring posture"

        return {
            "status": status,
            "alert_active": alert_active,
            "action_summary": action_summary,
            "consecutive_hits": self._consecutive_hits,
            "fallen_duration_sec": round(duration_sec, 1),
        }


class DistressPipeline:
    """Runs paced YOLOv11 fall/posture inference over the shared FrameBuffer."""

    def __init__(
        self,
        analyzer: Optional[DistressAnalyzer] = None,
        person_pipeline: Optional[DetectionPipeline] = None,
        eval_interval_sec: Optional[float] = None,
        person_grace_sec: float = 2.5,
    ) -> None:
        self.analyzer = analyzer or DistressAnalyzer()
        self.person_pipeline = person_pipeline or detection_pipeline
        self.eval_interval_sec = (
            eval_interval_sec
            if eval_interval_sec is not None
            else (0.5 if torch.cuda.is_available() else 1.5)
        )
        self.person_grace_sec = person_grace_sec

        self.validator = TemporalDistressValidator()
        self._source_manager: Optional[VideoSourceManager] = None
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._worker: Optional[threading.Thread] = None

        self._enabled: bool = True
        self._active: bool = False
        self._status: str = "IDLE"
        self._alert_active: bool = False
        self._action_summary: str = "Waiting for video input"
        self._fallen_count: int = 0
        self._sitting_count: int = 0
        self._standing_count: int = 0
        self._max_fallen_confidence: float = 0.0
        self._consecutive_hits: int = 0
        self._fallen_duration_sec: float = 0.0
        self._postures: list[dict] = []
        self._inference_ms: float = 0.0
        self._checks_evaluated: int = 0
        self._scene_gate: str = "idle"
        self._last_updated: Optional[float] = None
        self._error: Optional[str] = None
        self._recent_events: deque[dict] = deque(maxlen=10)
        self._last_person_seen_at: float = 0.0

    def attach(self, source_manager: VideoSourceManager) -> None:
        """Bind lifecycle hooks to the shared VideoSourceManager."""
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
                self._action_summary = "Distress analysis disabled"
                self._scene_gate = "disabled"
        if self._enabled and self._source_manager and self._source_manager.is_monitoring():
            self.start()
        return self.get_status()

    def start(self) -> None:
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
            self._status = "NORMAL"
            self._alert_active = False
            self._action_summary = "Monitoring posture"
            self._fallen_count = 0
            self._sitting_count = 0
            self._standing_count = 0
            self._max_fallen_confidence = 0.0
            self._consecutive_hits = 0
            self._fallen_duration_sec = 0.0
            self._postures = []
            self._inference_ms = 0.0
            self._checks_evaluated = 0
            self._scene_gate = "starting"
            self._last_updated = None
            self._error = None
            self._recent_events.clear()
            self._last_person_seen_at = 0.0

            worker = threading.Thread(
                target=self._run_loop,
                name="aegis-distress-analyzer",
                daemon=True,
            )
            self._worker = worker
            worker.start()

    def stop(self) -> None:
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
            self._action_summary = "Waiting for video input"
            self._fallen_count = 0
            self._sitting_count = 0
            self._standing_count = 0
            self._max_fallen_confidence = 0.0
            self._consecutive_hits = 0
            self._fallen_duration_sec = 0.0
            self._postures = []
            self._inference_ms = 0.0
            self._checks_evaluated = 0
            self._scene_gate = "idle"
            self._last_updated = None
            self._error = None
            self._recent_events.clear()

    def _should_wait_for_person_detector(self) -> bool:
        det_status = self.person_pipeline.get_status()
        if not det_status["enabled"] or not det_status["tracking_active"]:
            return False
        if det_status["error"] is not None:
            return False
        return det_status["frames_processed"] < 2

    def _should_skip_empty_scene(self, det_status: dict) -> bool:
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
            self.analyzer.ensure_loaded()
        except Exception as exc:
            with self._lock:
                self._active = False
                self._status = "ERROR"
                self._error = f"Failed to load distress model: {exc}"
            return

        last_frame_id = 0

        while not self._stop_event.is_set() and self._source_manager.is_monitoring():
            cycle_start = time.perf_counter()

            if not self.enabled:
                self._stop_event.wait(0.2)
                continue

            entry = self._source_manager.buffer.wait_for_frame(
                last_frame_id, timeout=0.25
            )
            if entry is None:
                continue

            newest = self._source_manager.buffer.get_latest()
            if newest is not None:
                entry = newest
            last_frame_id = entry.frame_id

            if self._should_wait_for_person_detector():
                with self._lock:
                    self._scene_gate = "waiting_person_detector"
                self._stop_event.wait(0.2)
                continue

            det_status = self.person_pipeline.get_status()
            if self._should_skip_empty_scene(det_status):
                val = self.validator.update(0, 0.0, 0, 0)
                with self._lock:
                    self._status = val["status"]
                    self._alert_active = False
                    self._action_summary = "No people detected"
                    self._fallen_count = 0
                    self._sitting_count = 0
                    self._standing_count = 0
                    self._max_fallen_confidence = 0.0
                    self._consecutive_hits = val["consecutive_hits"]
                    self._fallen_duration_sec = 0.0
                    self._postures = []
                    self._scene_gate = "no_people"
                    self._last_updated = time.time()
                self._stop_event.wait(self.eval_interval_sec)
                continue

            try:
                res = self.analyzer.analyze_frame(
                    entry.frame, tracked_persons=det_status.get("detections")
                )
            except Exception as exc:
                with self._lock:
                    self._error = f"Distress inference error: {exc}"
                self._stop_event.wait(0.4)
                continue

            val = self.validator.update(
                fallen_count=res["fallen_count"],
                max_fallen_confidence=res["max_fallen_confidence"],
                sitting_count=res["sitting_count"],
                standing_count=res["standing_count"],
                now=res["timestamp"],
            )
            postures_dict = [p.to_dict() for p in res["postures"]]

            with self._lock:
                self._status = val["status"]
                self._alert_active = val["alert_active"]
                self._action_summary = val["action_summary"]
                self._fallen_count = res["fallen_count"]
                self._sitting_count = res["sitting_count"]
                self._standing_count = res["standing_count"]
                self._max_fallen_confidence = round(res["max_fallen_confidence"], 4)
                self._consecutive_hits = val["consecutive_hits"]
                self._fallen_duration_sec = val["fallen_duration_sec"]
                self._postures = postures_dict
                self._inference_ms = round(res["inference_ms"], 1)
                self._checks_evaluated += 1
                self._scene_gate = "active"
                self._last_updated = res["timestamp"]
                self._error = None

                if res["fallen_count"] > 0 or val["alert_active"]:
                    self._recent_events.appendleft(
                        {
                            "timestamp": res["timestamp"],
                            "status": val["status"],
                            "action_summary": val["action_summary"],
                            "fallen_count": res["fallen_count"],
                            "max_fallen_pct": round(res["max_fallen_confidence"] * 100.0, 1),
                            "duration_sec": val["fallen_duration_sec"],
                            "inference_ms": round(res["inference_ms"], 1),
                        }
                    )

            elapsed = time.perf_counter() - cycle_start
            remaining = self.eval_interval_sec - elapsed
            if remaining > 0.02:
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
                "action_summary": self._action_summary,
                "model_name": self.analyzer.MODEL_NAME,
                "model_repo": self.analyzer.MODEL_REPO,
                "architecture": self.analyzer.ARCHITECTURE,
                "license": self.analyzer.LICENSE,
                "device": self.analyzer.device,
                "model_loaded": self.analyzer.is_loaded,
                "supported_classes": self.analyzer.SUPPORTED_CLASSES,
                "unsupported_note": self.analyzer.UNSUPPORTED_NOTE,
                "fallen_count": self._fallen_count,
                "sitting_count": self._sitting_count,
                "standing_count": self._standing_count,
                "max_fallen_confidence": self._max_fallen_confidence,
                "max_fallen_pct": round(self._max_fallen_confidence * 100.0, 1),
                "consecutive_hits": self._consecutive_hits,
                "required_hits": self.validator.required_hits,
                "fallen_duration_sec": self._fallen_duration_sec,
                "prolonged_lying_sec": self.validator.prolonged_lying_sec,
                "postures": list(self._postures),
                "inference_ms": self._inference_ms,
                "checks_evaluated": self._checks_evaluated,
                "eval_interval_sec": self.eval_interval_sec,
                "scene_gate": self._scene_gate,
                "last_updated": self._last_updated,
                "error": self._error,
                "recent_events": list(self._recent_events),
            }


distress_pipeline = DistressPipeline()
