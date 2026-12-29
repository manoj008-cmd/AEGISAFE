from contextlib import asynccontextmanager
from datetime import datetime
import os

import cv2
import torch
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.alerts import alert_engine
from app.api import (
    analytics_router,
    detection_router,
    distress_router,
    incident_router,
    notification_router,
    video_router,
    violence_router,
)
from app.detection import detection_pipeline, distress_pipeline, violence_pipeline
from app.video import video_manager
from app.websocket import alert_ws_manager


@asynccontextmanager
async def lifespan(app: FastAPI):
    detection_pipeline.attach(video_manager)
    violence_pipeline.attach(video_manager)
    distress_pipeline.attach(video_manager)
    alert_engine.attach(video_manager)
    try:
        yield
    finally:
        alert_engine.stop()
        distress_pipeline.stop()
        violence_pipeline.stop()
        detection_pipeline.stop()
        video_manager.stop()


app = FastAPI(
    title="AegisSafe API",
    description="AI-Based Violence and Distress Monitoring",
    version="1.0.0",
    lifespan=lifespan,
)

# React frontend connection (local dev + Vercel / Hugging Face Spaces origins)
extra_origins = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5174",
        *extra_origins,
    ],
    allow_origin_regex=r"^https?://((localhost|127\.0\.0\.1)(:\d+)?|[\w-]+\.vercel\.app|[\w-]+\.hf\.space)$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(video_router)
app.include_router(detection_router)
app.include_router(violence_router)
app.include_router(distress_router)
app.include_router(incident_router)
app.include_router(notification_router)
app.include_router(analytics_router)
detection_pipeline.attach(video_manager)
violence_pipeline.attach(video_manager)
distress_pipeline.attach(video_manager)
alert_engine.attach(video_manager)


@app.get("/")
def root():
    return {
        "project": "AegisSafe",
        "message": "Safety monitoring backend running",
        "status": "online",
    }


@app.get("/api/health")
def health():
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
    }


@app.get("/api/system")
def system_info():
    gpu_available = torch.cuda.is_available()
    return {
        "project": "AegisSafe",
        "backend": "FastAPI",
        "opencv_version": cv2.__version__,
        "pytorch_version": torch.__version__,
        "gpu_available": gpu_available,
        "gpu_name": (
            torch.cuda.get_device_name(0) if gpu_available else "CPU mode"
        ),
        "inference_device": ("cuda:0" if gpu_available else "cpu"),
    }


@app.websocket("/ws/alerts")
async def alert_websocket(websocket: WebSocket):
    await alert_ws_manager.connect(websocket)
    try:
        await websocket.send_json(
            {
                "type": "connection",
                "message": "Connected to AegisSafe",
                "timestamp": datetime.now().isoformat(),
            }
        )
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        alert_ws_manager.disconnect(websocket)
    except Exception:
        alert_ws_manager.disconnect(websocket)
