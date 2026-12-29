# AegisSafe — Installation and Usage Guide

## System Requirements
- **OS**: Windows 10 / 11 (64-bit)
- **GPU**: NVIDIA GeForce GTX 1650 (4 GB VRAM) with up-to-date NVIDIA Driver
- **RAM**: 8 GB+
- **Software**: Python 3.11+ (verified on Python 3.13.5), Node.js 22 LTS, npm

## Directory Layout
```text
f:\LETS TRYY\
├── backend\
│   ├── app\
│   │   ├── alerts\        # AlertValidationEngine, evidence capture, SMTP/TextBee notifier
│   │   ├── api\           # REST & MJPEG endpoints
│   │   ├── database\      # SQLite persistence (aegissafe.db)
│   │   ├── detection\     # YOLO11n+ByteTrack, Aleris Violence ONNX, Fall-YOLO11n
│   │   ├── video\         # Bounded FrameBuffer + VideoSourceManager
│   │   ├── websocket\     # Live /ws/alerts broadcast manager
│   │   └── main.py        # FastAPI application entrypoint
│   ├── evidence\          # Saved incident snapshots (images/) & MP4 clips (videos/)
│   ├── tests\             # Pytest unit & integration suite
│   ├── uploads\           # Uploaded MP4/AVI/MOV test videos
│   ├── weights\           # Local pretrained weights & configs
│   └── requirements.txt
├── frontend\              # React + Vite dashboard
├── sample_videos\         # Optional local test clips
└── documentation\         # Project documentation
```

## Running the Application

### 1. Start the FastAPI Backend (Port 8000)
```powershell
cd "f:\LETS TRYY\backend"
.\venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
- API root: `http://127.0.0.1:8000/`
- Swagger docs: `http://127.0.0.1:8000/docs`

### 2. Start the React Frontend (Port 5173)
```powershell
cd "f:\LETS TRYY\frontend"
npm run dev -- --port 5173
```
- Dashboard: `http://localhost:5173/`

## Configuring Notifications
1. Open **Settings** in the AegisSafe dashboard.
2. **Email (SMTP)**: Enable email alerts, configure SMTP host/port (e.g., `smtp.gmail.com:587` with an App Password), sender, and comma-separated recipients.
3. **SMS (TextBee)**: Enable SMS alerts, enter your TextBee Device ID, API Key, and E.164 recipient numbers (e.g., `+919876543210`).
4. Click **Save Notification Settings** and verify delivery using **Send Test Email** / **Send Test SMS**.

## Running Tests & Production Build
```powershell
cd "f:\LETS TRYY\backend"
.\venv\Scripts\python.exe -m pytest -v tests\

cd "f:\LETS TRYY\frontend"
npm run build
```
