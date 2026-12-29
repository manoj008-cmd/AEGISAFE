"""FastAPI routes for Phase 6 incident history, alert settings, and evidence files."""

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.alerts import (
    EVIDENCE_IMAGES_DIR,
    EVIDENCE_VIDEOS_DIR,
    alert_engine,
    delete_evidence_files,
)
from app.database import incident_store
from app.websocket import alert_ws_manager

router = APIRouter(tags=["Alerts & Incident Management"])


class ResolveIncidentRequest(BaseModel):
    note: Optional[str] = Field(default=None, max_length=500)


class AlertSettingsUpdateRequest(BaseModel):
    alerts_enabled: Optional[bool] = None
    violence_enabled: Optional[bool] = None
    fall_enabled: Optional[bool] = None
    cooldown_seconds: Optional[float] = Field(default=None, ge=0.0, le=3600.0)
    violence_confidence_threshold: Optional[float] = Field(
        default=None, ge=0.1, le=0.99
    )
    fall_confidence_threshold: Optional[float] = Field(
        default=None, ge=0.1, le=0.99
    )
    min_consecutive_hits: Optional[int] = Field(default=None, ge=1, le=20)
    require_person_presence: Optional[bool] = None


@router.get("/api/incidents")
def list_incidents(
    status: Optional[str] = Query(default=None),
    incident_type: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
):
    """List SQLite-persisted incidents with status counts and optional filters."""
    return incident_store.list_incidents(
        status=status,
        incident_type=incident_type,
        limit=limit,
    )


@router.get("/api/incidents/{incident_id}")
def get_incident(incident_id: int):
    incident = incident_store.get_incident(incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident


@router.post("/api/incidents/{incident_id}/acknowledge")
async def acknowledge_incident(incident_id: int):
    try:
        updated = incident_store.acknowledge_incident(incident_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if updated is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    await alert_ws_manager.broadcast(
        {"type": "incident_updated", "incident": updated}
    )
    return updated


@router.post("/api/incidents/{incident_id}/resolve")
async def resolve_incident(
    incident_id: int, payload: Optional[ResolveIncidentRequest] = None
):
    note = payload.note if payload else None
    updated = incident_store.resolve_incident(incident_id, note=note)
    if updated is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    await alert_ws_manager.broadcast(
        {"type": "incident_updated", "incident": updated}
    )
    return updated


@router.delete("/api/incidents/{incident_id}")
async def delete_incident(incident_id: int):
    deleted = incident_store.delete_incident(incident_id)
    if deleted is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    delete_evidence_files(
        deleted.get("snapshot_filename"),
        deleted.get("video_filename"),
    )
    await alert_ws_manager.broadcast(
        {"type": "incident_deleted", "incident_id": incident_id}
    )
    return {"deleted": incident_id}


@router.get("/api/alerts/status")
def get_alerts_status():
    """Return live alert validation rules, cooldown timers, and last alert."""
    return alert_engine.get_status()


@router.get("/api/alerts/settings")
def get_alert_settings():
    """Return persisted alert validation configuration from SQLite."""
    return incident_store.get_settings()


@router.put("/api/alerts/settings")
def update_alert_settings(payload: AlertSettingsUpdateRequest):
    """Update persisted alert validation configuration."""
    return incident_store.update_settings(payload.model_dump(exclude_none=True))


@router.get("/api/evidence/images/{filename}")
def get_evidence_image(filename: str, download: bool = Query(default=False)):
    safe_name = Path(filename).name
    if safe_name != filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    target = (EVIDENCE_IMAGES_DIR / safe_name).resolve()
    if EVIDENCE_IMAGES_DIR.resolve() not in target.parents or not target.exists():
        raise HTTPException(status_code=404, detail="Evidence image not found")
    return FileResponse(
        target,
        media_type="image/jpeg",
        filename=safe_name if download else None,
    )


@router.get("/api/evidence/videos/{filename}")
def get_evidence_video(filename: str, download: bool = Query(default=False)):
    safe_name = Path(filename).name
    if safe_name != filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    target = (EVIDENCE_VIDEOS_DIR / safe_name).resolve()
    if EVIDENCE_VIDEOS_DIR.resolve() not in target.parents or not target.exists():
        raise HTTPException(status_code=404, detail="Evidence video not found")
    return FileResponse(
        target,
        media_type="video/mp4",
        filename=safe_name if download else None,
    )
