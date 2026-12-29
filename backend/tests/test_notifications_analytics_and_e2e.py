"""Phase 7 tests for SMTP email, TextBee SMS, analytics summary, and system health."""

from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.alerts import EVIDENCE_IMAGES_DIR, NotificationService
from app.database import IncidentStore, incident_store
from app.main import app


def test_notification_service_email_and_textbee_sms(tmp_path):
    store = IncidentStore(db_path=tmp_path / "notif_test.db")
    snap_name = "test_phase7_email_snap.jpg"
    EVIDENCE_IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    snap_path = EVIDENCE_IMAGES_DIR / snap_name
    snap_path.write_bytes(b"\xff\xd8\xff\xe0MOCKJPEG")

    try:
        store.update_notification_settings(
            {
                "email_enabled": True,
                "smtp_host": "smtp.example.com",
                "smtp_port": 587,
                "smtp_username": "alerts@example.com",
                "smtp_password": "secret-app-password",
                "email_from": "alerts@example.com",
                "email_recipients": "ops1@example.com, ops2@example.com",
                "use_tls": True,
                "sms_enabled": True,
                "textbee_api_key": "tb-secret-key",
                "textbee_device_id": "device-123",
                "sms_recipients": "+919876543210, +919811112222",
            }
        )

        masked = store.get_notification_settings(include_secrets=False)
        assert masked["smtp_password"] == "********"
        assert masked["smtp_password_set"] is True
        assert masked["textbee_api_key"] == "********"
        assert masked["textbee_api_key_set"] is True

        # Saving masked placeholders must preserve existing secrets
        store.update_notification_settings(
            {"smtp_password": "********", "textbee_api_key": "********"}
        )
        unmasked = store.get_notification_settings(include_secrets=True)
        assert unmasked["smtp_password"] == "secret-app-password"
        assert unmasked["textbee_api_key"] == "tb-secret-key"

        notifier = NotificationService(store=store)
        inc = store.create_incident(
            incident_type="violence",
            title="Violence Detected",
            severity="CRITICAL",
            confidence=0.91,
            people_count=2,
            source="Laptop Webcam #0",
            source_type="webcam",
            description="Confirmed violent activity",
            validation={"rule": "violence"},
            snapshot_filename=snap_name,
        )

        with patch("app.alerts.notifier.smtplib.SMTP") as mock_smtp, patch(
            "app.alerts.notifier.requests.post"
        ) as mock_post:
            smtp_instance = MagicMock()
            mock_smtp.return_value.__enter__.return_value = smtp_instance

            resp_mock = MagicMock()
            resp_mock.raise_for_status.return_value = None
            mock_post.return_value = resp_mock

            results = notifier.notify_incident(inc)
            assert len(results) == 2
            assert all(r["sent"] is True for r in results)

            # Verify SMTP called with STARTTLS, login, and attachment
            smtp_instance.starttls.assert_called_once()
            smtp_instance.login.assert_called_once_with(
                "alerts@example.com", "secret-app-password"
            )
            sent_msg = smtp_instance.send_message.call_args[0][0]
            assert "Violence Detected" in sent_msg["Subject"]
            assert len(list(sent_msg.iter_attachments())) == 1

            # Verify TextBee API call payload and headers
            mock_post.assert_called_once()
            call_kwargs = mock_post.call_args.kwargs
            assert (
                mock_post.call_args.args[0]
                == "https://api.textbee.dev/api/v1/gateway/devices/device-123/send-sms"
            )
            assert call_kwargs["headers"]["x-api-key"] == "tb-secret-key"
            assert call_kwargs["json"]["recipients"] == [
                "+919876543210",
                "+919811112222",
            ]
            assert "Violence Detected" in call_kwargs["json"]["message"]

        logs = store.list_notification_logs()
        assert len(logs) == 2
        assert {l["channel"] for l in logs} == {"email", "sms"}
        assert all(l["status"] == "SENT" for l in logs)

        summary = store.get_analytics_summary(days=7)
        assert summary["total_incidents"] == 1
        assert summary["by_type"]["violence"] == 1
        assert summary["by_severity"]["CRITICAL"] == 1
        assert summary["notifications"]["sent"] == 2
        assert len(summary["daily_trend"]) == 7
    finally:
        snap_path.unlink(missing_ok=True)
        store.close()


def test_analytics_health_and_notification_endpoints():
    client = TestClient(app)
    orig_notif = incident_store.get_notification_settings(include_secrets=True)

    try:
        # System health endpoint returns CPU, RAM, GPU, FPS, and 3 AI models
        health_res = client.get("/api/system/health")
        assert health_res.status_code == 200
        health = health_res.json()
        assert "cpu" in health and "percent" in health["cpu"]
        assert "ram" in health and health["ram"]["total_mb"] > 0
        assert "gpu" in health and "available" in health["gpu"]
        assert len(health["models"]) == 3

        # Analytics summary endpoint
        an_res = client.get("/api/analytics/summary", params={"days": 7})
        assert an_res.status_code == 200
        an = an_res.json()
        assert len(an["daily_trend"]) == 7
        assert "live_snapshot" in an

        # Notification settings GET/PUT & logs
        put_res = client.put(
            "/api/notifications/settings",
            json={
                "email_enabled": False,
                "smtp_host": "smtp.test.local",
                "sms_enabled": False,
                "textbee_device_id": "dev-99",
            },
        )
        assert put_res.status_code == 200
        assert put_res.json()["smtp_host"] == "smtp.test.local"
        assert put_res.json()["textbee_device_id"] == "dev-99"

        # Test notification gracefully reports missing recipients/config without crashing
        test_sms = client.post("/api/notifications/test", json={"channel": "sms"})
        assert test_sms.status_code == 200
        assert test_sms.json()["sent"] is False

        logs_res = client.get("/api/notifications/logs")
        assert logs_res.status_code == 200
        assert logs_res.json()["total"] >= 1
    finally:
        incident_store.update_notification_settings(
            {
                "email_enabled": orig_notif["email_enabled"],
                "smtp_host": orig_notif["smtp_host"],
                "smtp_port": orig_notif["smtp_port"],
                "smtp_username": orig_notif["smtp_username"],
                "smtp_password": orig_notif["smtp_password"],
                "email_from": orig_notif["email_from"],
                "email_recipients": orig_notif["email_recipients"],
                "use_tls": orig_notif["use_tls"],
                "sms_enabled": orig_notif["sms_enabled"],
                "textbee_api_key": orig_notif["textbee_api_key"],
                "textbee_device_id": orig_notif["textbee_device_id"],
                "sms_recipients": orig_notif["sms_recipients"],
            }
        )
