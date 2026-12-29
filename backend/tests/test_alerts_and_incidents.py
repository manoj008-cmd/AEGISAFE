"""Phase 6 tests for alert validation rules, evidence capture, SQLite store, and APIs."""

from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
import numpy as np

from app.alerts import AlertValidationEngine, EVIDENCE_IMAGES_DIR, EVIDENCE_VIDEOS_DIR
from app.database import IncidentStore, incident_store
from app.main import app
from app.video import VideoSourceManager


class _FakePipeline:
    def __init__(self, payload: dict) -> None:
        self.payload = payload
        self.enabled = bool(payload.get("enabled", True))

    def get_status(self) -> dict:
        return dict(self.payload)

    def get_latest_annotated_jpeg(self):
        return None


def _make_engine(tmp_path: Path, det: dict, vio: dict, dis: dict):
    db_path = tmp_path / "test_aegissafe.db"
    store = IncidentStore(db_path=db_path)

    src_mgr = VideoSourceManager(buffer_capacity=15, jpeg_quality=80)
    # Seed buffer with sample BGR frames and mark monitoring active via fake wrapper
    for i in range(6):
        frame = np.full((120, 160, 3), i * 30, dtype=np.uint8)
        src_mgr.buffer.push(frame)

    fake_mgr = SimpleNamespace(
        buffer=src_mgr.buffer,
        is_monitoring=lambda: True,
        get_status=lambda: {
            "monitoring": True,
            "source": "Laptop Webcam #0",
            "source_type": "webcam",
            "fps": 15.0,
        },
        register_lifecycle_hooks=lambda **kwargs: None,
    )

    engine = AlertValidationEngine(
        store=store,
        person_pipeline=_FakePipeline(det),
        vio_pipeline=_FakePipeline(vio),
        dis_pipeline=_FakePipeline(dis),
    )
    engine.attach(fake_mgr)
    return store, engine


def test_alert_validation_rules_and_evidence_capture(tmp_path):
    det_ok = {"enabled": True, "tracking_active": True, "people_count": 2}
    vio_low_conf = {
        "active": True,
        "alert_active": True,
        "violent_probability": 0.40,
        "smoothed_probability": 0.42,
        "consecutive_hits": 3,
        "scene_gate": "active",
    }
    dis_none = {
        "active": True,
        "status": "NORMAL",
        "fallen_count": 0,
        "max_fallen_confidence": 0.0,
        "consecutive_hits": 0,
        "fallen_duration_sec": 0.0,
    }

    store, engine = _make_engine(tmp_path, det_ok, vio_low_conf, dis_none)
    created_files: list[tuple[str | None, str | None]] = []

    try:
        # 1. Below confidence threshold -> suppressed
        assert engine.evaluate_once(now=100.0) == []

        # 2. Temporal consistency not met (hits < 3) -> suppressed
        engine.violence_pipeline.payload.update(
            {"violent_probability": 0.85, "smoothed_probability": 0.82, "consecutive_hits": 1}
        )
        assert engine.evaluate_once(now=101.0) == []

        # 3. Person-presence check: 0 people -> suppressed even with high score
        engine.violence_pipeline.payload["consecutive_hits"] = 3
        engine.person_pipeline.payload["people_count"] = 0
        assert engine.evaluate_once(now=102.0) == []

        # 4. Alerts disabled globally -> suppressed
        engine.person_pipeline.payload["people_count"] = 2
        store.update_settings({"alerts_enabled": False})
        assert engine.evaluate_once(now=103.0) == []

        # 5. All gates pass -> creates violence incident + snapshot + MP4 clip
        store.update_settings({"alerts_enabled": True, "cooldown_seconds": 15.0})
        incidents = engine.evaluate_once(now=110.0)
        assert len(incidents) == 1
        vio_inc = incidents[0]
        created_files.append((vio_inc["snapshot_filename"], vio_inc["video_filename"]))

        assert vio_inc["incident_type"] == "violence"
        assert vio_inc["status"] == "NEW"
        assert vio_inc["severity"] == "CRITICAL"
        assert vio_inc["snapshot_filename"] is not None
        assert (EVIDENCE_IMAGES_DIR / vio_inc["snapshot_filename"]).exists()
        assert vio_inc["video_filename"] is not None
        assert (EVIDENCE_VIDEOS_DIR / vio_inc["video_filename"]).exists()

        # 6. Cooldown prevents repeated violence alert within 15s
        assert engine.evaluate_once(now=115.0) == []

        # 7. Fall rule runs independently (fall NEVER classifies as violence)
        engine.violence_pipeline.payload["alert_active"] = False
        engine.distress_pipeline.payload.update(
            {
                "active": True,
                "status": "PROLONGED_LYING",
                "fallen_count": 1,
                "max_fallen_confidence": 0.86,
                "consecutive_hits": 4,
                "fallen_duration_sec": 4.5,
            }
        )
        fall_incidents = engine.evaluate_once(now=116.0)
        assert len(fall_incidents) == 1
        fall_inc = fall_incidents[0]
        created_files.append((fall_inc["snapshot_filename"], fall_inc["video_filename"]))

        assert fall_inc["incident_type"] == "fall"
        assert fall_inc["title"] == "Prolonged Lying on Ground"
        assert fall_inc["severity"] == "CRITICAL"

        # 8. After cooldown expires, another violence alert can trigger
        engine.distress_pipeline.payload["status"] = "NORMAL"
        engine.distress_pipeline.payload["fallen_count"] = 0
        engine.violence_pipeline.payload["alert_active"] = True
        later = engine.evaluate_once(now=130.0)
        assert len(later) == 1
        created_files.append((later[0]["snapshot_filename"], later[0]["video_filename"]))
    finally:
        store.close()
        for snap, vid in created_files:
            if snap:
                (EVIDENCE_IMAGES_DIR / snap).unlink(missing_ok=True)
            if vid:
                (EVIDENCE_VIDEOS_DIR / vid).unlink(missing_ok=True)


def test_incident_lifecycle_settings_evidence_and_websocket():
    client = TestClient(app)
    created_id = None
    original_settings = incident_store.get_settings()

    try:
        # WebSocket connects and receives welcome payload
        with client.websocket_connect("/ws/alerts") as ws:
            welcome = ws.receive_json()
            assert welcome["type"] == "connection"

        # Settings GET & PUT persist cleanly
        upd = client.put(
            "/api/alerts/settings",
            json={"cooldown_seconds": 25.0, "alerts_enabled": True},
        )
        assert upd.status_code == 200
        assert upd.json()["cooldown_seconds"] == 25.0
        assert client.get("/api/alerts/settings").json()["cooldown_seconds"] == 25.0

        # Alerts status endpoint responds
        al_status = client.get("/api/alerts/status")
        assert al_status.status_code == 200
        assert "cooldown_remaining" in al_status.json()

        # Create a test incident with real snapshot bytes to test acknowledge/resolve/evidence/delete
        snap_name = "test_phase6_snap.jpg"
        (EVIDENCE_IMAGES_DIR).mkdir(parents=True, exist_ok=True)
        (EVIDENCE_IMAGES_DIR / snap_name).write_bytes(b"\xff\xd8\xff\xe0TESTJPEG")

        inc = incident_store.create_incident(
            incident_type="fall",
            title="Person Fall Detected",
            severity="HIGH",
            confidence=0.81,
            people_count=1,
            source="test_clip.mp4",
            source_type="video_file",
            description="Test fall incident",
            validation={"rule": "fall"},
            snapshot_filename=snap_name,
        )
        created_id = inc["id"]

        # List & filter incidents
        listed = client.get("/api/incidents", params={"incident_type": "fall"}).json()
        assert any(item["id"] == created_id for item in listed["incidents"])

        # Serve snapshot evidence file
        img_res = client.get(f"/api/evidence/images/{snap_name}")
        assert img_res.status_code == 200
        assert img_res.headers["content-type"] == "image/jpeg"

        # Acknowledge -> ACKNOWLEDGED
        ack_res = client.post(f"/api/incidents/{created_id}/acknowledge")
        assert ack_res.status_code == 200
        assert ack_res.json()["status"] == "ACKNOWLEDGED"
        assert ack_res.json()["acknowledged_at"] is not None

        # Resolve -> RESOLVED with note
        res_res = client.post(
            f"/api/incidents/{created_id}/resolve",
            json={"note": "Verified false alarm by operator"},
        )
        assert res_res.status_code == 200
        assert res_res.json()["status"] == "RESOLVED"
        assert res_res.json()["resolution_note"] == "Verified false alarm by operator"

        # Cannot re-acknowledge a resolved incident
        re_ack = client.post(f"/api/incidents/{created_id}/acknowledge")
        assert re_ack.status_code == 409

        # Delete removes DB entry and snapshot file
        del_res = client.delete(f"/api/incidents/{created_id}")
        assert del_res.status_code == 200
        assert not (EVIDENCE_IMAGES_DIR / snap_name).exists()
        assert client.get(f"/api/incidents/{created_id}").status_code == 404
        created_id = None
    finally:
        if created_id is not None:
            deleted = incident_store.delete_incident(created_id)
            if deleted and deleted.get("snapshot_filename"):
                (EVIDENCE_IMAGES_DIR / deleted["snapshot_filename"]).unlink(missing_ok=True)
        incident_store.update_settings(
            {
                "alerts_enabled": original_settings["alerts_enabled"],
                "violence_enabled": original_settings["violence_enabled"],
                "fall_enabled": original_settings["fall_enabled"],
                "cooldown_seconds": original_settings["cooldown_seconds"],
                "violence_confidence_threshold": original_settings[
                    "violence_confidence_threshold"
                ],
                "fall_confidence_threshold": original_settings[
                    "fall_confidence_threshold"
                ],
                "min_consecutive_hits": original_settings["min_consecutive_hits"],
                "require_person_presence": original_settings["require_person_presence"],
            }
        )
