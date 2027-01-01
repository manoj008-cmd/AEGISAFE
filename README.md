---
title: AegisSafe
emoji: 🛡️
colorFrom: yellow
colorTo: gray
sdk: docker
app_port: 7860
short_description: Real-time AI Violence & Fall Detection API
---

# AegisSafe — AI-Based Violence & Distress Monitoring

A modular, real-time safety surveillance application built with **React + Vite**, **FastAPI**, **PyTorch**, **Ultralytics YOLO11n + ByteTrack**, **ONNX Runtime**, **OpenCV**, and **SQLite**, optimized for Windows + NVIDIA GTX 1650 (4 GB VRAM, 8 GB RAM).

## Deployment
- **Live Domain:** [https://aegisafe-f7bj.vercel.app/](https://aegisafe-f7bj.vercel.app/)
- **Deployment URL:** [https://aegisafe-f7bj-3dx02gles-manoj-kumars-projects-d17c0678.vercel.app](https://aegisafe-f7bj-3dx02gles-manoj-kumars-projects-d17c0678.vercel.app)
- **Vercel Deployment ID:** `Bd7vAWLfVs8z9YVV56cFZAd3ChF9` ([Vercel Dashboard](https://vercel.com/manoj-kumars-projects-d17c0678/aegisafe-f7bj/Bd7vAWLfVs8z9YVV56cFZAd3ChF9))

## Features
- **Video Acquisition Engine**: Laptop webcam, Android IP Webcam / RTSP streams, and MP4/AVI/MOV video uploads over a bounded 30-frame ring buffer with MJPEG streaming.
- **Person Detection & Tracking**: Pretrained `yolo11n.pt` + ByteTrack (`cuda:0` FP16) with persistent `Person <id>` labels and confidence overlays.
- **Violence Classification**: Pretrained `mostafaalazzaly/aleris-violence-detector-x3d-resnet18` (`Apache-2.0`, ONNX Runtime CPU) with 5-clip temporal consistency validation and empty-scene gating.
- **Fall & Posture Distress Analysis**: Pretrained `melihuzunoglu/human-fall-detection` (`AGPL-3.0`, YOLOv11n) detecting `Fallen`, `Sitting`, and `Standing` with temporal confirmation (`FALL_DETECTED` / `PROLONGED_LYING`).
- **Alert Validation, Evidence & SQLite History**: Independent violence and fall rules, confidence thresholds, person-presence gate, per-type cooldowns, automatic JPEG snapshot + H.264 MP4 clip capture, WebSocket broadcasts (`/ws/alerts`), and Incident Acknowledge/Resolve workflows.
- **Notifications & Analytics**: SMTP Email (with snapshot attachment) and TextBee SMS alerts with retry logic, Recharts 7-day trend & live telemetry charts, and CPU/RAM/GPU VRAM system health monitoring.

## Documentation
- [Installation & Usage Guide](documentation/INSTALLATION_AND_USAGE.md)
- [System Architecture](documentation/ARCHITECTURE.md)
- [Project Demonstration Guide](documentation/PROJECT_DEMO_GUIDE.md)

## Quick Start
1. **Backend**:
   ```powershell
   cd backend
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```
2. **Frontend**:
   ```powershell
   cd frontend
   npm install
   npm run dev -- --port 5173
   ```
