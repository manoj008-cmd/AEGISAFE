# AegisSafe — Project Demonstration & Real-World Validation Guide

## Pre-Demo Verification Checklist
1. **Confirm Both Servers Are Running**
   - Backend health: `http://127.0.0.1:8000/api/health`
   - System & GPU: `http://127.0.0.1:8000/api/system/health` (verify `NVIDIA GeForce GTX 1650`)
   - Dashboard: `http://localhost:5173/`
2. **Test All Three Video Sources**
   - **Laptop Webcam**: Select Camera `#0` in Dashboard / Live Monitoring and verify live MJPEG preview, FPS, and ByteTrack `Person 1`, `Person 2` boxes.
   - **Android IP Webcam**: Connect to an Android stream URL (e.g. `http://<phone-ip>:8080/video`) and verify live detection & tracking.
   - **Video Upload**: Upload MP4/AVI/MOV clips in **Video Analysis** (test normal walking, sports/fast motion, simulated fight, fall/lying down, and an empty room).
3. **Verify Alert Validation & Evidence**
   - Confirm an empty scene triggers `scene_gate: no_people` without generating false alerts.
   - Confirm a sustained fall generates a `fall` incident (`FALL_DETECTED` / `PROLONGED_LYING`) without being mislabeled as `violence`.
   - Open **Incident History**, inspect the saved snapshot & MP4 evidence clip via **View Evidence**, and test **Acknowledge** and **Resolve**.
4. **Verify Notifications & Analytics**
   - In **Settings**, test SMTP Email and TextBee SMS delivery with real credentials before live demonstration.
   - Open **Analytics** to inspect 7-day trends, live telemetry charts, CPU/RAM/GTX 1650 VRAM usage, and model statuses.

## Real-World Limitations to Note
- Automated pytest tests validate pipeline wiring, database persistence, notification formatting, and validation rules on synthetic inputs; they do **not** measure real-world precision/recall.
- Always evaluate with real camera angles, lighting conditions, and non-violent high-motion activities (e.g., sports) to tune confidence thresholds and cooldowns in **Settings**.
- `melihuzunoglu/human-fall-detection` supports `Fallen`, `Sitting`, and `Standing` only; it does not classify arbitrary medical emergencies outside those postures.
