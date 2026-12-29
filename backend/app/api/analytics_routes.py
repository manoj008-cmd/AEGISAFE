"""FastAPI routes for Phase 7 analytics summaries and system health metrics."""

from datetime import datetime

from fastapi import APIRouter, Query
import psutil
import torch

from app.database import incident_store
from app.detection import detection_pipeline, distress_pipeline, violence_pipeline
from app.video import video_manager

router = APIRouter(tags=["Analytics & System Health"])

# Prime psutil's non-blocking CPU delta counter once at module load.
psutil.cpu_percent(interval=None)


@router.get("/api/analytics/summary")
def get_analytics_summary(days: int = Query(default=7, ge=1, le=30)):
    """Return SQLite incident statistics, daily trends, and live AI snapshot."""
    summary = incident_store.get_analytics_summary(days=days)
    mon = video_manager.get_status()
    det = detection_pipeline.get_status()
    vio = violence_pipeline.get_status()
    dis = distress_pipeline.get_status()
    return {
        **summary,
        "live_snapshot": {
            "monitoring": mon["monitoring"],
            "people_count": det["people_count"],
            "stream_fps": mon["fps"],
            "detection_fps": det["detection_fps"],
            "violent_probability": vio["violent_probability"],
            "smoothed_violence_probability": vio["smoothed_probability"],
            "violence_status": vio["status"],
            "distress_status": dis["status"],
            "fallen_count": dis["fallen_count"],
        },
        "generated_at": datetime.now().isoformat(),
    }


@router.get("/api/system/health")
def get_system_health():
    """Return CPU, RAM, GTX 1650 VRAM, FPS, and loaded AI model statuses."""
    vm = psutil.virtual_memory()
    cpu_pct = psutil.cpu_percent(interval=None)
    cpu_cores = psutil.cpu_count(logical=True) or 1

    gpu_available = torch.cuda.is_available()
    vram_alloc_mb = 0.0
    vram_peak_mb = 0.0
    vram_free_mb = 0.0
    vram_total_mb = 0.0
    gpu_name = "CPU mode"
    if gpu_available:
        gpu_name = torch.cuda.get_device_name(0)
        vram_alloc_mb = round(torch.cuda.memory_allocated(0) / (1024**2), 1)
        vram_peak_mb = round(torch.cuda.max_memory_allocated(0) / (1024**2), 1)
        free_b, total_b = torch.cuda.mem_get_info(0)
        vram_free_mb = round(free_b / (1024**2), 1)
        vram_total_mb = round(total_b / (1024**2), 1)

    mon = video_manager.get_status()
    det = detection_pipeline.get_status()
    vio = violence_pipeline.get_status()
    dis = distress_pipeline.get_status()

    return {
        "timestamp": datetime.now().isoformat(),
        "cpu": {
            "percent": round(cpu_pct, 1),
            "cores": cpu_cores,
        },
        "ram": {
            "used_mb": round((vm.total - vm.available) / (1024**2), 1),
            "total_mb": round(vm.total / (1024**2), 1),
            "percent": round(vm.percent, 1),
        },
        "gpu": {
            "available": gpu_available,
            "name": gpu_name,
            "vram_allocated_mb": vram_alloc_mb,
            "vram_peak_mb": vram_peak_mb,
            "vram_free_mb": vram_free_mb,
            "vram_total_mb": vram_total_mb,
        },
        "performance": {
            "monitoring": mon["monitoring"],
            "stream_fps": mon["fps"],
            "detection_fps": det["detection_fps"],
            "person_inference_ms": det["inference_ms"],
            "violence_inference_ms": vio["inference_ms"],
            "distress_inference_ms": dis["inference_ms"],
            "buffer_size": mon["buffer_size"],
            "buffer_capacity": mon["buffer_capacity"],
        },
        "models": [
            {
                "name": "YOLO11n + ByteTrack",
                "role": "Person Detection & Tracking",
                "device": det["device"],
                "loaded": det["model_loaded"],
                "active": det["tracking_active"],
                "enabled": det["enabled"],
            },
            {
                "name": vio["model_name"],
                "role": "Violence Detection",
                "device": vio["runtime"],
                "loaded": vio["model_loaded"],
                "active": vio["active"],
                "enabled": vio["enabled"],
            },
            {
                "name": dis["model_name"],
                "role": "Fall & Posture Analysis",
                "device": dis["device"],
                "loaded": dis["model_loaded"],
                "active": dis["active"],
                "enabled": dis["enabled"],
            },
        ],
    }
