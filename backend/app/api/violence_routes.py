"""FastAPI routes for Phase 4 pretrained violence detection."""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from app.detection import violence_pipeline

router = APIRouter(tags=["Violence Detection"])


class ToggleViolenceRequest(BaseModel):
    enabled: bool


@router.get("/api/violence/status")
def get_violence_status():
    """Return current violence probability, temporal validation state, and clip history."""
    return violence_pipeline.get_status()


@router.post("/api/violence/toggle")
async def toggle_violence_detection(payload: ToggleViolenceRequest):
    """Enable or disable background violence classification."""
    return await run_in_threadpool(violence_pipeline.set_enabled, payload.enabled)
