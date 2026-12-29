"""API route modules for AegisSafe."""

from app.api.analytics_routes import router as analytics_router
from app.api.detection_routes import router as detection_router
from app.api.distress_routes import router as distress_router
from app.api.incident_routes import router as incident_router
from app.api.notification_routes import router as notification_router
from app.api.video_routes import router as video_router
from app.api.violence_routes import router as violence_router

__all__ = [
    "analytics_router",
    "detection_router",
    "distress_router",
    "incident_router",
    "notification_router",
    "video_router",
    "violence_router",
]
