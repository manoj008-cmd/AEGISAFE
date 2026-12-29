# AegisSafe — System Architecture

## Overview
AegisSafe uses a decoupled, multi-stage pipeline designed to run within 4 GB GTX 1650 VRAM and 8 GB system RAM.

```text
[Webcam / IP Stream / MP4-AVI-MOV]
               │
               ▼
   VideoSourceManager + FrameBuffer (30-frame bounded ring buffer)
       ├──► DetectionPipeline (GPU FP16: YOLO11n + ByteTrack, imgsz=640)
       │         └─► Annotated MJPEG stream + tracked Person IDs
       ├──► ViolencePipeline (CPU ONNX: Aleris X3D-M + ResNet18, 16x224x224, ~1.0s interval)
       │         └─► TemporalViolenceValidator (multi-clip consistency + empty-scene gate)
       └──► DistressPipeline (GPU FP16: Fall-YOLO11n, Fallen/Sitting/Standing, ~0.5s interval)
                 └─► TemporalDistressValidator (fall confirmation + prolonged lying timer)
                                │
                                ▼
                    AlertValidationEngine (0.5s cycle)
            (Separate violence & fall rules • Confidence • Temporal •
             Person presence • Per-type cooldown • Global/rule switches)
                                │
          ┌─────────────────────┼─────────────────────┐
          ▼                     ▼                     ▼
  EvidenceCapture        IncidentStore         AlertWebSocketManager
  (JPG + MP4 clip)      (SQLite WAL DB)       + NotificationService
                                               (SMTP Email & TextBee SMS)
```

## Pretrained Models Used
| Module | Model / Source | Format | Supported Labels | Execution |
|---|---|---|---|---|
| Person Detection & Tracking | `yolo11n.pt` (Ultralytics + ByteTrack) | PyTorch | `person` (class 0) | GTX 1650 FP16 |
| Violence Classification | `mostafaalazzaly/aleris-violence-detector-x3d-resnet18` (Apache-2.0) | ONNX (66.52 MB) | `Non-Violent`, `Violent` | ONNX Runtime CPU |
| Fall & Posture Detection | `melihuzunoglu/human-fall-detection` (AGPL-3.0) | PyTorch YOLOv11 (5.21 MB) | `Fallen`, `Sitting`, `Standing` | GTX 1650 FP16 |

## Key API Endpoints
- **Video & Monitoring**: `GET /api/monitoring/status`, `POST /api/monitoring/start`, `POST /api/monitoring/stop`, `GET /api/video/cameras`, `GET/POST /api/video/upload(s)`, `GET /api/video/stream`, `GET /api/video/snapshot`
- **AI Telemetry**: `GET /api/detections`, `POST /api/detections/toggle`, `GET /api/violence/status`, `POST /api/violence/toggle`, `GET /api/distress/status`, `POST /api/distress/toggle`
- **Incidents & Evidence**: `GET /api/incidents`, `POST /api/incidents/{id}/acknowledge`, `POST /api/incidents/{id}/resolve`, `DELETE /api/incidents/{id}`, `GET /api/evidence/images/{file}`, `GET /api/evidence/videos/{file}`
- **Alerts & Notifications**: `GET /api/alerts/status`, `GET/PUT /api/alerts/settings`, `GET/PUT /api/notifications/settings`, `POST /api/notifications/test`, `GET /api/notifications/logs`
- **Analytics & Health**: `GET /api/analytics/summary`, `GET /api/system/health`, `WS /ws/alerts`
