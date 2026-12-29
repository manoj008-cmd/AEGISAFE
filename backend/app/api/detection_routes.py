"""FastAPI routes for Phase 3 YOLO11n + ByteTrack person detections."""

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from app.detection import detection_pipeline

router = APIRouter(tags=["Person Detection & Tracking"])


class ToggleDetectionRequest(BaseModel):
    enabled: bool


@router.get("/api/detections")
def get_detections():
    """Return current YOLO11n + ByteTrack people count, IDs, confidences, and FPS."""
    return detection_pipeline.get_status()


@router.post("/api/detections/toggle")
async def toggle_detections(payload: ToggleDetectionRequest):
    """Enable or disable live person detection and bounding box overlay."""
    return await run_in_threadpool(detection_pipeline.set_enabled, payload.enabled)
