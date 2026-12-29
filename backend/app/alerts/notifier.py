"""SMTP Email and TextBee SMS notification dispatcher for validated incidents."""

from email.message import EmailMessage
from pathlib import Path
import smtplib
import ssl
import threading
import time
from typing import Optional

import requests

from app.alerts.evidence_capture import EVIDENCE_IMAGES_DIR
from app.database.incident_store import IncidentStore, incident_store

TEXTBEE_ENDPOINT_TEMPLATE = (
    "https://api.textbee.dev/api/v1/gateway/devices/{device_id}/send-sms"
)


def _parse_recipients(raw: str) -> list[str]:
    if not raw:
        return []
    parts = [p.strip() for p in raw.replace(";", ",").split(",")]
    return [p for p in parts if p]


class NotificationService:
    """Dispatches incident alerts via SMTP email and TextBee SMS gateway."""

    def __init__(self, store: Optional[IncidentStore] = None) -> None:
        self.store = store or incident_store

    def send_email_alert(
        self,
        incident: dict,
        settings: Optional[dict] = None,
        force: bool = False,
    ) -> dict:
        cfg = settings or self.store.get_notification_settings(include_secrets=True)
        if not force and not cfg["email_enabled"]:
            return {"sent": False, "channel": "email", "detail": "Email alerts disabled"}

        recipients = _parse_recipients(cfg["email_recipients"])
        host = cfg["smtp_host"]
        port = int(cfg["smtp_port"])
        username = cfg["smtp_username"]
        password = cfg["smtp_password"]
        sender = cfg["email_from"] or username

        if not host or not sender or not recipients:
            detail = "Missing SMTP host, sender, or recipients"
            self.store.add_notification_log(
                channel="email",
                recipient=",".join(recipients) or "none",
                status="FAILED",
                detail=detail,
                incident_id=incident.get("id"),
            )
            return {"sent": False, "channel": "email", "detail": detail}

        msg = EmailMessage()
        msg["Subject"] = (
            f"[AegisSafe {incident['severity']}] {incident['title']} "
            f"({incident['incident_code']})"
        )
        msg["From"] = sender
        msg["To"] = ", ".join(recipients)

        body = (
            f"AegisSafe Safety Alert\n"
            f"======================\n"
            f"Incident Code : {incident['incident_code']}\n"
            f"Title         : {incident['title']}\n"
            f"Type          : {incident['incident_type']}\n"
            f"Severity      : {incident['severity']}\n"
            f"Confidence    : {incident.get('confidence_pct', 0)}%\n"
            f"People Count  : {incident.get('people_count', 0)}\n"
            f"Source        : {incident.get('source') or 'N/A'}\n"
            f"Timestamp     : {incident.get('created_at')}\n\n"
            f"Details:\n{incident.get('description', '')}\n"
        )
        msg.set_content(body)

        snap_name = incident.get("snapshot_filename")
        if snap_name:
            snap_path = (EVIDENCE_IMAGES_DIR / Path(snap_name).name).resolve()
            if EVIDENCE_IMAGES_DIR.resolve() in snap_path.parents and snap_path.exists():
                msg.add_attachment(
                    snap_path.read_bytes(),
                    maintype="image",
                    subtype="jpeg",
                    filename=snap_path.name,
                )

        last_exc: Optional[Exception] = None
        for attempt in range(1, 4):
            try:
                if port == 465:
                    context = ssl.create_default_context()
                    with smtplib.SMTP_SSL(host, port, timeout=15, context=context) as smtp:
                        if username and password:
                            smtp.login(username, password)
                        smtp.send_message(msg)
                else:
                    with smtplib.SMTP(host, port, timeout=15) as smtp:
                        if cfg.get("use_tls", True):
                            smtp.starttls(context=ssl.create_default_context())
                        if username and password:
                            smtp.login(username, password)
                        smtp.send_message(msg)

                detail = f"Email sent to {len(recipients)} recipient(s)"
                self.store.add_notification_log(
                    channel="email",
                    recipient=", ".join(recipients),
                    status="SENT",
                    detail=detail,
                    incident_id=incident.get("id"),
                )
                return {"sent": True, "channel": "email", "detail": detail}
            except smtplib.SMTPAuthenticationError as exc:
                last_exc = exc
                break
            except Exception as exc:
                last_exc = exc
                if attempt < 3:
                    time.sleep(2.0)

        detail = f"SMTP error: {last_exc}"
        self.store.add_notification_log(
            channel="email",
            recipient=", ".join(recipients),
            status="FAILED",
            detail=detail,
            incident_id=incident.get("id"),
        )
        return {"sent": False, "channel": "email", "detail": detail}

    def send_sms_alert(
        self,
        incident: dict,
        settings: Optional[dict] = None,
        force: bool = False,
    ) -> dict:
        cfg = settings or self.store.get_notification_settings(include_secrets=True)
        if not force and not cfg["sms_enabled"]:
            return {"sent": False, "channel": "sms", "detail": "SMS alerts disabled"}

        recipients = _parse_recipients(cfg["sms_recipients"])
        api_key = cfg["textbee_api_key"]
        device_id = cfg["textbee_device_id"]

        if not api_key or not device_id or not recipients:
            detail = "Missing TextBee API key, device ID, or SMS recipients"
            self.store.add_notification_log(
                channel="sms",
                recipient=",".join(recipients) or "none",
                status="FAILED",
                detail=detail,
                incident_id=incident.get("id"),
            )
            return {"sent": False, "channel": "sms", "detail": detail}

        url = TEXTBEE_ENDPOINT_TEMPLATE.format(device_id=device_id)
        sms_text = (
            f"[AegisSafe {incident['severity']}] {incident['title']} "
            f"({incident.get('confidence_pct', 0)}%) on {incident.get('source') or 'Camera'} "
            f"at {incident.get('created_at', '')[:19]}."
        )

        last_exc: Optional[Exception] = None
        for attempt in range(1, 4):
            try:
                resp = requests.post(
                    url,
                    headers={"x-api-key": api_key, "Content-Type": "application/json"},
                    json={"recipients": recipients, "message": sms_text},
                    timeout=15,
                )
                resp.raise_for_status()
                detail = f"TextBee SMS queued for {len(recipients)} recipient(s)"
                self.store.add_notification_log(
                    channel="sms",
                    recipient=", ".join(recipients),
                    status="SENT",
                    detail=detail,
                    incident_id=incident.get("id"),
                )
                return {"sent": True, "channel": "sms", "detail": detail}
            except requests.HTTPError as exc:
                last_exc = exc
                if exc.response is not None and exc.response.status_code < 500:
                    break
                if attempt < 3:
                    time.sleep(2.0)
            except Exception as exc:
                last_exc = exc
                if attempt < 3:
                    time.sleep(2.0)

        detail = f"TextBee SMS error: {last_exc}"
        self.store.add_notification_log(
            channel="sms",
            recipient=", ".join(recipients),
            status="FAILED",
            detail=detail,
            incident_id=incident.get("id"),
        )
        return {"sent": False, "channel": "sms", "detail": detail}

    def notify_incident(self, incident: dict) -> list[dict]:
        cfg = self.store.get_notification_settings(include_secrets=True)
        results: list[dict] = []
        if cfg["email_enabled"]:
            results.append(self.send_email_alert(incident, settings=cfg))
        if cfg["sms_enabled"]:
            results.append(self.send_sms_alert(incident, settings=cfg))
        return results

    def notify_incident_async(self, incident: dict) -> None:
        cfg = self.store.get_notification_settings(include_secrets=True)
        if not cfg["email_enabled"] and not cfg["sms_enabled"]:
            return
        thread = threading.Thread(
            target=self.notify_incident,
            args=(incident,),
            name="aegis-notifier",
            daemon=True,
        )
        thread.start()

    def send_test_notification(self, channel: str) -> dict:
        sample_incident = {
            "id": None,
            "incident_code": "TEST-NOTIFICATION",
            "incident_type": "test",
            "title": "AegisSafe Test Alert",
            "severity": "HIGH",
            "confidence_pct": 100.0,
            "people_count": 1,
            "source": "System Diagnostics",
            "created_at": "2026-12-29T00:00:00",
            "description": "Test notification verifying AegisSafe Phase 7 delivery configuration.",
            "snapshot_filename": None,
        }
        if channel == "email":
            return self.send_email_alert(sample_incident, force=True)
        if channel == "sms":
            return self.send_sms_alert(sample_incident, force=True)
        raise ValueError(f"Unsupported notification channel: {channel}")


notification_service = NotificationService()
