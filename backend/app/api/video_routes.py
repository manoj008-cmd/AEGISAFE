"""FastAPI routes for Phase 2 video acquisition, uploads, and live MJPEG streaming."""

import asyncio
from datetime import datetime
from pathlib import Path
import re
import time
from typing import Literal, Union
import uuid

import cv2
import torch
from fastapi import APIRouter, File, HTTPException, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.database import incident_store
from app.detection import detection_pipeline, distress_pipeline, violence_pipeline
from app.video.source_manager import (
    ALLOWED_VIDEO_EXTENSIONS,
    SAMPLE_VIDEOS_DIR,
    UPLOADS_DIR,
    video_manager,
)

router = APIRouter(tags=["Video Acquisition"])

CHUNK_SIZE = 1024 * 1024  # 1 MB chunks keep RAM usage low on 8 GB systems.


class StartMonitoringRequest(BaseModel):
    source_type: Literal["webcam", "ip_camera", "video_file"]
    source: Union[str, int] = Field(
        ..., description="Webcam index (0), stream URL, or uploaded filename"
    )
    loop: bool = Field(
        default=True,
        description="Whether uploaded video files loop continuously during preview",
    )


def _sanitize_filename(raw_name: str) -> str:
    base = Path(raw_name or "upload.mp4").name
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(base).stem).strip("._") or "video"
    ext = Path(base).suffix.lower()
    return f"{stem}{ext}"


def _inspect_video_file(path: Path) -> dict:
    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            raise ValueError("Uploaded file could not be decoded as a valid video")
        ret, frame = cap.read()
        if not ret or frame is None:
            raise ValueError("Uploaded video contains no readable frames")
        height, width = frame.shape[:2]
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        duration = round(frame_count / fps, 2) if fps > 0 and frame_count > 0 else None
        return {
            "width": width,
            "height": height,
            "resolution": f"{width}x{height}",
            "fps": round(fps, 2) if fps > 0 else None,
            "frame_count": frame_count if frame_count > 0 else None,
            "duration_seconds": duration,
        }
    finally:
        cap.release()


def _list_video_entries() -> list[dict]:
    entries: list[dict] = []
    for folder, location in (
        (UPLOADS_DIR, "uploads"),
        (SAMPLE_VIDEOS_DIR, "sample_videos"),
    ):
        if not folder.exists():
            continue
        for item in folder.iterdir():
            if not item.is_file():
                continue
            if item.suffix.lower() not in ALLOWED_VIDEO_EXTENSIONS:
                continue
            stat = item.stat()
            entries.append(
                {
                    "filename": item.name,
                    "location": location,
                    "size_bytes": stat.st_size,
                    "modified_at": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                }
            )
    entries.sort(key=lambda entry: entry["modified_at"], reverse=True)
    return entries


@router.get("/api/monitoring/status")
def monitoring_status():
    status = video_manager.get_status()
    det = detection_pipeline.get_status()
    vio = violence_pipeline.get_status()
    dis = distress_pipeline.get_status()
    inc_summary = incident_store.list_incidents(limit=1)
    return {
        **status,
        "people_count": det["people_count"],
        "tracking_active": det["tracking_active"],
        "detection_enabled": det["enabled"],
        "detection_model": det["detection_model"],
        "tracker": det["tracker"],
        "detection_fps": det["detection_fps"],
        "inference_ms": det["inference_ms"],
        "violence_status": vio["status"],
        "violence_probability": vio["violent_probability"],
        "violence_alert": vio["alert_active"],
        "distress_status": dis["status"],
        "distress_alert": dis["alert_active"],
        "fallen_count": dis["fallen_count"],
        "active_incidents": inc_summary["active_count"],
    }


@router.post("/api/monitoring/start")
async def start_monitoring(payload: StartMonitoringRequest):
    try:
        return await run_in_threadpool(
            video_manager.start,
            payload.source_type,
            payload.source,
            payload.loop,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (TimeoutError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/api/monitoring/stop")
async def stop_monitoring():
    return await run_in_threadpool(video_manager.stop)


@router.get("/api/video/cameras")
async def list_cameras():
    cameras = await run_in_threadpool(video_manager.probe_webcams, 3)
    return {"cameras": cameras}


@router.get("/api/video/uploads")
def list_uploads():
    videos = _list_video_entries()
    return {"total": len(videos), "videos": videos}


@router.post("/api/video/upload")
async def upload_video(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Unsupported video format. Allowed formats: MP4, AVI, MOV",
        )

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = _sanitize_filename(file.filename)
    destination = UPLOADS_DIR / safe_name
    if destination.exists():
        stem = Path(safe_name).stem
        destination = UPLOADS_DIR / f"{stem}_{uuid.uuid4().hex[:6]}{ext}"

    total_bytes = 0
    try:
        with destination.open("wb") as out_file:
            while True:
                chunk = await file.read(CHUNK_SIZE)
                if not chunk:
                    break
                total_bytes += len(chunk)
                out_file.write(chunk)
    except Exception as exc:
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"Upload failed: {exc}") from exc
    finally:
        await file.close()

    if total_bytes == 0:
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    try:
        meta = await run_in_threadpool(_inspect_video_file, destination)
    except ValueError as exc:
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "filename": destination.name,
        "size_bytes": total_bytes,
        "message": "Video uploaded and verified",
        **meta,
    }


@router.delete("/api/video/uploads/{filename}")
def delete_upload(filename: str):
    safe_name = Path(filename).name
    if safe_name != filename:
        raise HTTPException(status_code=400, detail="Invalid filename")

    target = (UPLOADS_DIR / safe_name).resolve()
    if UPLOADS_DIR.resolve() not in target.parents or not target.exists():
        raise HTTPException(status_code=404, detail="Uploaded video not found")

    status = video_manager.get_status()
    if (
        status["monitoring"]
        and status["source_type"] == "video_file"
        and status["source"] == safe_name
    ):
        raise HTTPException(
            status_code=409,
            detail="Stop monitoring this video before deleting it",
        )

    target.unlink()
    return {"deleted": safe_name}


@router.get("/api/video/stream")
async def video_stream(request: Request):
    if not video_manager.is_monitoring():
        raise HTTPException(
            status_code=409,
            detail="No active video source. Start monitoring first.",
        )

    async def mjpeg_generator():
        last_raw_id = 0
        last_annotated_seq = 0
        min_interval = 1.0 / (25.0 if torch.cuda.is_available() else 10.0)
        last_sent = 0.0
        while video_manager.is_monitoring():
            if await request.is_disconnected():
                break
            if last_sent > 0:
                elapsed = time.perf_counter() - last_sent
                if elapsed < min_interval:
                    await asyncio.sleep(min_interval - elapsed)

            if detection_pipeline.enabled and (
                detection_pipeline.get_latest_annotated_jpeg() is not None
            ):
                last_annotated_seq, chunk = await run_in_threadpool(
                    detection_pipeline.next_mjpeg_chunk, last_annotated_seq, 0.25
                )
            else:
                last_raw_id, chunk = await run_in_threadpool(
                    video_manager.next_mjpeg_chunk, last_raw_id, 0.25
                )

            if chunk is not None:
                last_sent = time.perf_counter()
                yield chunk

    return StreamingResponse(
        mjpeg_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate",
            "Pragma": "no-cache",
        },
    )


@router.get("/api/video/snapshot")
def video_snapshot():
    jpeg = None
    if detection_pipeline.enabled:
        jpeg = detection_pipeline.get_latest_annotated_jpeg()
    if jpeg is None:
        jpeg = video_manager.buffer.get_latest_jpeg(quality=85)
    if jpeg is None:
        raise HTTPException(status_code=404, detail="No buffered frame available")

    return Response(
        content=jpeg,
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store"},
    )
