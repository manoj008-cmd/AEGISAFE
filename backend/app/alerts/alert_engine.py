"""Multi-stage alert validation engine linking AI pipelines to SQLite incidents."""

from datetime import datetime
import threading
import time
from typing import Optional

from app.alerts.evidence_capture import capture_evidence
from app.alerts.notifier import NotificationService, notification_service
from app.database.incident_store import IncidentStore, incident_store
from app.detection.distress_pipeline import DistressPipeline, distress_pipeline
from app.detection.pipeline import DetectionPipeline, detection_pipeline
from app.detection.violence_pipeline import ViolencePipeline, violence_pipeline
from app.video.source_manager import VideoSourceManager
from app.websocket.alert_manager import AlertWebSocketManager, alert_ws_manager


class AlertValidationEngine:
    """Validates violence and fall detections separately before creating incidents."""

    def __init__(
        self,
        store: Optional[IncidentStore] = None,
        person_pipeline: Optional[DetectionPipeline] = None,
        vio_pipeline: Optional[ViolencePipeline] = None,
        dis_pipeline: Optional[DistressPipeline] = None,
        ws_manager: Optional[AlertWebSocketManager] = None,
        notifier: Optional[NotificationService] = None,
        eval_interval_sec: float = 0.5,
    ) -> None:
        self.store = store or incident_store
        self.person_pipeline = person_pipeline or detection_pipeline
        self.violence_pipeline = vio_pipeline or violence_pipeline
        self.distress_pipeline = dis_pipeline or distress_pipeline
        self.ws_manager = ws_manager or alert_ws_manager
        self.notifier = notifier or NotificationService(store=self.store)
        self.eval_interval_sec = eval_interval_sec

        self._source_manager: Optional[VideoSourceManager] = None
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._worker: Optional[threading.Thread] = None

        self._active: bool = False
        self._last_alert_at: dict[str, float] = {"violence": 0.0, "fall": 0.0}
        self._last_validation: dict[str, dict] = {}
        self._last_incident: Optional[dict] = None

    def attach(self, source_manager: VideoSourceManager) -> None:
        self._source_manager = source_manager
        source_manager.register_lifecycle_hooks(
            on_start=self.start,
            on_stop=self.stop,
        )

    def start(self) -> None:
        if self._source_manager is None:
            return
        self.stop()

        with self._lock:
            self._stop_event.clear()
            self._active = True
            self._last_validation = {}
            worker = threading.Thread(
                target=self._run_loop,
                name="aegis-alert-validator",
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
            self._worker = None
            self._active = False
            self._last_validation = {}

    def _run_loop(self) -> None:
        assert self._source_manager is not None
        while not self._stop_event.is_set() and self._source_manager.is_monitoring():
            self.evaluate_once()
            self._stop_event.wait(self.eval_interval_sec)

        with self._lock:
            self._active = False

    def _cooldown_remaining(self, rule_type: str, cooldown_sec: float, now: float) -> float:
        last_ts = self._last_alert_at.get(rule_type, 0.0)
        if last_ts <= 0.0:
            return 0.0
        return max(0.0, round(cooldown_sec - (now - last_ts), 1))

    def _check_person_presence(
        self, settings: dict, det_status: dict, extra_count: int = 0
    ) -> tuple[bool, int]:
        people_count = int(det_status.get("people_count", 0) or 0)
        effective_count = max(people_count, extra_count)
        if not settings["require_person_presence"]:
            return True, effective_count
        if not det_status.get("enabled") or not det_status.get("tracking_active"):
            return effective_count > 0 or True, effective_count
        return people_count >= 1, people_count

    def _evaluate_violence_rule(
        self,
        settings: dict,
        mon_status: dict,
        det_status: dict,
        vio_status: dict,
        now: float,
    ) -> Optional[dict]:
        cooldown_rem = self._cooldown_remaining(
            "violence", settings["cooldown_seconds"], now
        )
        raw_prob = float(vio_status.get("violent_probability", 0.0) or 0.0)
        smoothed_prob = float(vio_status.get("smoothed_probability", 0.0) or 0.0)
        effective_conf = max(raw_prob, smoothed_prob)
        hits = int(vio_status.get("consecutive_hits", 0) or 0)
        person_ok, people_count = self._check_person_presence(settings, det_status)
        if vio_status.get("scene_gate") == "no_people" and settings["require_person_presence"]:
            person_ok = False

        checks = {
            "alerts_enabled": bool(settings["alerts_enabled"] and settings["violence_enabled"]),
            "temporal_confirmed": bool(
                vio_status.get("active")
                and vio_status.get("alert_active")
                and hits >= int(settings["min_consecutive_hits"])
            ),
            "confidence_met": effective_conf >= float(settings["violence_confidence_threshold"]),
            "person_present": person_ok,
            "cooldown_ready": cooldown_rem <= 0.0,
        }
        self._last_validation["violence"] = {
            **checks,
            "cooldown_remaining_sec": cooldown_rem,
            "confidence": round(effective_conf, 4),
            "hits": hits,
        }

        if not all(checks.values()):
            return None

        severity = "CRITICAL" if effective_conf >= 0.85 else "HIGH"
        return self._record_incident(
            rule_type="violence",
            title="Violence Detected",
            severity=severity,
            confidence=effective_conf,
            people_count=people_count,
            mon_status=mon_status,
            description=(
                f"Confirmed violent activity ({effective_conf * 100:.1f}% confidence across "
                f"{hits} consecutive clips with {people_count} tracked person(s))."
            ),
            validation={
                "rule": "violence",
                "confidence": round(effective_conf, 4),
                "threshold": settings["violence_confidence_threshold"],
                "consecutive_hits": hits,
                "required_hits": settings["min_consecutive_hits"],
                "person_presence_verified": person_ok,
                "people_count": people_count,
            },
            now=now,
        )

    def _evaluate_fall_rule(
        self,
        settings: dict,
        mon_status: dict,
        det_status: dict,
        dis_status: dict,
        now: float,
    ) -> Optional[dict]:
        cooldown_rem = self._cooldown_remaining("fall", settings["cooldown_seconds"], now)
        fallen_count = int(dis_status.get("fallen_count", 0) or 0)
        fall_conf = float(dis_status.get("max_fallen_confidence", 0.0) or 0.0)
        hits = int(dis_status.get("consecutive_hits", 0) or 0)
        duration_sec = float(dis_status.get("fallen_duration_sec", 0.0) or 0.0)
        person_ok, people_count = self._check_person_presence(
            settings, det_status, extra_count=fallen_count
        )

        checks = {
            "alerts_enabled": bool(settings["alerts_enabled"] and settings["fall_enabled"]),
            "temporal_confirmed": bool(
                dis_status.get("active")
                and dis_status.get("status") in {"FALL_DETECTED", "PROLONGED_LYING"}
                and hits >= int(settings["min_consecutive_hits"])
            ),
            "confidence_met": (
                fallen_count >= 1
                and fall_conf >= float(settings["fall_confidence_threshold"])
            ),
            "person_present": person_ok and fallen_count >= 1,
            "cooldown_ready": cooldown_rem <= 0.0,
        }
        self._last_validation["fall"] = {
            **checks,
            "cooldown_remaining_sec": cooldown_rem,
            "confidence": round(fall_conf, 4),
            "hits": hits,
            "duration_sec": duration_sec,
        }

        if not all(checks.values()):
            return None

        is_prolonged = dis_status.get("status") == "PROLONGED_LYING"
        title = "Prolonged Lying on Ground" if is_prolonged else "Person Fall Detected"
        severity = "CRITICAL" if (is_prolonged or fall_conf >= 0.80) else "HIGH"
        return self._record_incident(
            rule_type="fall",
            title=title,
            severity=severity,
            confidence=fall_conf,
            people_count=max(people_count, fallen_count),
            mon_status=mon_status,
            description=(
                f"{title} ({fall_conf * 100:.1f}% confidence, {fallen_count} fallen "
                f"subject(s), duration {duration_sec:.1f}s)."
            ),
            validation={
                "rule": "fall",
                "distress_status": dis_status.get("status"),
                "confidence": round(fall_conf, 4),
                "threshold": settings["fall_confidence_threshold"],
                "consecutive_hits": hits,
                "required_hits": settings["min_consecutive_hits"],
                "fallen_duration_sec": duration_sec,
                "person_presence_verified": person_ok,
                "people_count": max(people_count, fallen_count),
            },
            now=now,
        )

    def _record_incident(
        self,
        rule_type: str,
        title: str,
        severity: str,
        confidence: float,
        people_count: int,
        mon_status: dict,
        description: str,
        validation: dict,
        now: float,
    ) -> dict:
        self._last_alert_at[rule_type] = now
        stem = f"{rule_type}_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}"

        snapshot_file: Optional[str] = None
        video_file: Optional[str] = None
        if self._source_manager is not None and self._source_manager.is_monitoring():
            snapshot_file, video_file = capture_evidence(
                stem=stem,
                source_manager=self._source_manager,
                person_pipeline=self.person_pipeline,
            )

        incident = self.store.create_incident(
            incident_type=rule_type,
            title=title,
            severity=severity,
            confidence=confidence,
            people_count=people_count,
            source=mon_status.get("source"),
            source_type=mon_status.get("source_type"),
            description=description,
            validation=validation,
            snapshot_filename=snapshot_file,
            video_filename=video_file,
        )
        self._last_incident = incident
        self.ws_manager.broadcast_sync(
            {
                "type": "incident_alert",
                "incident": incident,
                "timestamp": incident["created_at"],
            }
        )
        self.notifier.notify_incident_async(incident)
        return incident

    def evaluate_once(self, now: Optional[float] = None) -> list[dict]:
        """Evaluate violence and fall rules once and return any created incidents."""
        ts = time.time() if now is None else now
        settings = self.store.get_settings()
        mon_status = (
            self._source_manager.get_status()
            if self._source_manager is not None
            else {"monitoring": False, "source": None, "source_type": None}
        )
        det_status = self.person_pipeline.get_status()
        vio_status = self.violence_pipeline.get_status()
        dis_status = self.distress_pipeline.get_status()

        created: list[dict] = []
        with self._lock:
            vio_incident = self._evaluate_violence_rule(
                settings, mon_status, det_status, vio_status, ts
            )
            if vio_incident is not None:
                created.append(vio_incident)

            fall_incident = self._evaluate_fall_rule(
                settings, mon_status, det_status, dis_status, ts
            )
            if fall_incident is not None:
                created.append(fall_incident)

        return created

    def get_status(self) -> dict:
        settings = self.store.get_settings()
        now = time.time()
        with self._lock:
            return {
                "active": self._active,
                "alerts_enabled": settings["alerts_enabled"],
                "violence_enabled": settings["violence_enabled"],
                "fall_enabled": settings["fall_enabled"],
                "cooldown_seconds": settings["cooldown_seconds"],
                "cooldown_remaining": {
                    "violence": self._cooldown_remaining(
                        "violence", settings["cooldown_seconds"], now
                    ),
                    "fall": self._cooldown_remaining(
                        "fall", settings["cooldown_seconds"], now
                    ),
                },
                "validation_state": dict(self._last_validation),
                "last_incident": self._last_incident,
            }


alert_engine = AlertValidationEngine()
