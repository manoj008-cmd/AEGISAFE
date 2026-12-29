"""FastAPI routes for Phase 5 distress/fall posture analysis."""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from app.detection import distress_pipeline

router = APIRouter(tags=["Distress & Fall Analysis"])


class ToggleDistressRequest(BaseModel):
    enabled: bool


@router.get("/api/distress/status")
def get_distress_status():
    """Return current fall/posture state, supported classes, duration, and events."""
    return distress_pipeline.get_status()


@router.post("/api/distress/toggle")
async def toggle_distress_analysis(payload: ToggleDistressRequest):
    """Enable or disable background fall/posture distress analysis."""
    return await run_in_threadpool(distress_pipeline.set_enabled, payload.enabled)
