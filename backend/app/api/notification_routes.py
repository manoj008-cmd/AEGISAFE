"""FastAPI routes for Phase 7 email (SMTP) and SMS (TextBee) notifications."""

from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.alerts import notification_service
from app.database import incident_store

router = APIRouter(tags=["Notifications"])


class NotificationSettingsUpdate(BaseModel):
    email_enabled: Optional[bool] = None
    smtp_host: Optional[str] = Field(default=None, max_length=255)
    smtp_port: Optional[int] = Field(default=None, ge=1, le=65535)
    smtp_username: Optional[str] = Field(default=None, max_length=255)
    smtp_password: Optional[str] = Field(default=None, max_length=255)
    email_from: Optional[str] = Field(default=None, max_length=255)
    email_recipients: Optional[str] = Field(default=None, max_length=1000)
    use_tls: Optional[bool] = None
    sms_enabled: Optional[bool] = None
    textbee_api_key: Optional[str] = Field(default=None, max_length=255)
    textbee_device_id: Optional[str] = Field(default=None, max_length=255)
    sms_recipients: Optional[str] = Field(default=None, max_length=1000)


class TestNotificationRequest(BaseModel):
    channel: Literal["email", "sms"]


@router.get("/api/notifications/settings")
def get_notification_settings():
    """Return SMTP and TextBee SMS settings (secrets masked)."""
    return incident_store.get_notification_settings(include_secrets=False)


@router.put("/api/notifications/settings")
def update_notification_settings(payload: NotificationSettingsUpdate):
    """Persist SMTP and TextBee SMS settings to SQLite."""
    return incident_store.update_notification_settings(
        payload.model_dump(exclude_none=True)
    )


@router.post("/api/notifications/test")
async def test_notification(payload: TestNotificationRequest):
    """Trigger a test Email or TextBee SMS notification using saved settings."""
    try:
        return await run_in_threadpool(
            notification_service.send_test_notification, payload.channel
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/notifications/logs")
def get_notification_logs(limit: int = Query(default=50, ge=1, le=200)):
    """Return recent email and SMS notification delivery attempts."""
    logs = incident_store.list_notification_logs(limit=limit)
    return {"total": len(logs), "logs": logs}
