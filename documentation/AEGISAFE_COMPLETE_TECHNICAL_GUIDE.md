# AegisSafe — Complete Technical Architecture, AI Models, Algorithms & Methodology Guide

**AegisSafe** is a modular, real-time AI-powered video surveillance, violence classification, fall/distress detection, and incident-management system built for edge/desktop GPUs (**Windows + NVIDIA GTX 1650 4 GB VRAM, 8 GB RAM**) and containerized CPU cloud deployments.

---

## 1. System Overview & Core Design Goals

AegisSafe ingests video from **three input sources** (local laptop webcam, Android IP Webcam / RTSP network stream, or uploaded `.mp4`/`.avi`/`.mov` video files) through a single unified acquisition engine, processes frames asynchronously across **three independent pretrained AI pipelines**, validates alerts through a **5-gate temporal/presence/cooldown engine**, captures photographic and H.264 video evidence, persists records in **SQLite (WAL mode)**, pushes real-time alerts over **WebSockets**, and dispatches **SMTP Email + TextBee SMS** notifications.

### Architectural Principles
1. **Decoupled Producer–Consumer Video Pipeline:** Video capture pushes frames into a bounded `30`-frame ring buffer (`FrameBuffer`); AI workers consume snapshots independently so slow neural-network inference never blocks camera capture or live MJPEG preview.
2. **VRAM & Memory Efficiency (4 GB GTX 1650 / 8 GB RAM):**
   - Lightweight YOLO11n and Fall-YOLO11n run on GPU (`cuda:0`, FP16) when CUDA is available.
   - The `69.75 MB` X3D-M + ResNet18 ONNX violence classifier runs on **ONNX Runtime CPU** (`CPUExecutionProvider`) so GPU VRAM is reserved for object/posture detection.
   - Lazy model loading ensures models load into memory only on first monitoring start.
3. **Adaptive Hardware Scaling (GPU vs. CPU):** When CUDA is unavailable (e.g., cloud Docker containers), the backend automatically switches YOLO input size from `640` to `320`, lowers MJPEG FPS from `25` to `10`, reduces JPEG quality from `80` to `65`, and paces worker intervals to prevent CPU starvation.
4. **False-Alarm Suppression:** Single-frame spikes cannot trigger incidents; empty-scene gating + multi-frame/multi-clip temporal validators + per-rule cooldowns + person-presence verification filter out transient false positives.

---

## 2. Technology Stack

### Backend (`backend/`)
| Layer | Technology / Library | Role in AegisSafe |
| :--- | :--- | :--- |
| **Web Framework & ASGI** | `FastAPI`, `Uvicorn[standard]` | REST API, MJPEG `StreamingResponse`, ASGI WebSocket server (`/ws/alerts`) |
| **Deep Learning (Detection/Posture)** | `PyTorch`, `TorchVision`, `Ultralytics` | YOLO11n + ByteTrack person tracking & YOLOv11 fall/posture detection |
| **Deep Learning (Violence)** | `ONNX Runtime` (`CPUExecutionProvider`) | Inference for X3D-M + ResNet18 fusion violence classifier |
| **Computer Vision & Video** | `OpenCV` (`cv2`), `PyAV` (`av`), `Pillow`, `NumPy` | Frame capture, resizing, ImageNet tensor prep, bounding-box rendering, JPEG/H.264 MP4 encoding |
| **Database** | `SQLite 3` (WAL mode) | Persistent storage for incidents, alert thresholds, notification settings, and delivery logs |
| **Notifications** | `smtplib` + `email.message`, `requests` | TLS/SSL SMTP emails with JPEG attachments and TextBee Android SMS gateway |
| **System Telemetry & Validation** | `psutil`, `pydantic-settings`, `python-multipart` | CPU/RAM monitoring, request schema validation, chunked video uploads (`1 MB` chunks) |
| **Testing** | `pytest` (15 automated integration/unit tests) | End-to-end verification across video, tracking, violence, distress, alerts, DB, and notifications |

### Frontend (`frontend/`)
| Layer | Technology / Library | Role in AegisSafe |
| :--- | :--- | :--- |
| **UI Framework & Bundler** | `React 19`, `Vite 8` | SPA dashboard with hot-reload dev mode and static `dist/` production builds |
| **HTTP Client** | `Axios` | Typed API module (`src/api.js`) configurable via `VITE_API_BASE` |
| **Charts & Icons** | `Recharts`, `Lucide React` | Live telemetry sparklines/charts, 7-day incident analytics, Tactical Amber & Carbon icons |
| **Typography & Styling** | Custom CSS (`App.css`), `Inter`, `Space Grotesk`, `JetBrains Mono` | Dark tactical operations UI (`#09090B` canvas, `#121215` carbon panels, `#F59E0B` amber, `#EF4444` crimson) |

### Deployment & Infrastructure
| Target | Configuration Files | Role |
| :--- | :--- | :--- |
| **Frontend Hosting (Vercel)** | `frontend/vercel.json`, `frontend/.npmrc` | Static Vite hosting with SPA URL rewrites (`/(.*) -> /index.html`) |
| **Backend Container (Docker)** | `Dockerfile`, `.dockerignore` | `python:3.11-slim-bookworm` + `ffmpeg` + CPU PyTorch + automatic Hugging Face model weight downloads |
| **Live Production Deployment** | `https://aegisafe-f7bj.vercel.app/` | Deployed Vercel frontend |

---

## 3. Complete Architecture & Data Flow

```mermaid
flowchart TB
    subgraph Sources["Video Input Layer (VideoSourceManager)"]
        WC["Laptop Webcam (CAP_DSHOW / V4L2)"]
        IP["Android IP Webcam / RTSP"]
        VF["Uploaded Video (MP4 / AVI / MOV)"]
    end

    BUF["Bounded Ring Buffer (FrameBuffer, capacity = 30 frames)"]

    Sources --> BUF

    subgraph AI["Independent AI Worker Threads"]
        P1["DetectionPipeline (YOLO11n + ByteTrack)"]
        P2["ViolencePipeline (Aleris X3D-M + ResNet18 ONNX)"]
        P3["DistressPipeline (YOLOv11 Fall / Posture)"]
    end

    BUF --> P1
    BUF --> P2
    BUF --> P3
    P1 -->|Tracked IDs & Empty-Scene Gate| P2
    P1 -->|Tracked IDs & IoU Matching| P3

    subgraph Alerting["Alert Validation & Side Effects"]
        AE["AlertValidationEngine (0.5s loop, 5-Gate Validator)"]
        EV["Evidence Capture (JPEG Snapshot + H.264 MP4 via PyAV)"]
        DB["SQLite WAL Store (backend/aegissafe.db)"]
        WS["AlertWebSocketManager (/ws/alerts)"]
        NF["NotificationService (SMTP Email + TextBee SMS)"]
    end

    P1 --> AE
    P2 --> AE
    P3 --> AE
    AE -->|Confirmed Incident| EV
    EV --> DB
    AE --> DB
    DB --> WS
    AE --> NF

    subgraph UI["React + Vite Dashboard"]
        MJPEG["Live MJPEG Stream (/api/video/stream)"]
        POLL["Adaptive Non-Overlapping REST Polling"]
        WSC["WebSocket Live Toast Listener"]
    end

    P1 -->|Annotated JPEG| MJPEG
    WS --> WSC
    DB --> POLL
```

### Lifecycle Coupling via `FastAPI lifespan`
In `backend/app/main.py`, `lifespan` registers all four background consumers onto the singleton `video_manager` (`VideoSourceManager`) via `attach(video_manager)`:
1. `detection_pipeline.attach(video_manager)`
2. `violence_pipeline.attach(video_manager)`
3. `distress_pipeline.attach(video_manager)`
4. `alert_engine.attach(video_manager)`

Whenever `POST /api/monitoring/start` opens a video source successfully, `video_manager` invokes every `on_start` hook — automatically starting all four worker threads cleanly. Calling `POST /api/monitoring/stop` or shutting down FastAPI invokes every `on_stop` hook, stops worker threads with `threading.Event` joins (`timeout=3.0s`), resets temporal states and ByteTrack tracker IDs, and releases `cv2.VideoCapture`.

---

## 4. AI Models, Algorithms & Mathematical Methodology

AegisSafe uses **three specialized pretrained models** rather than a single monolithic network. None are trained from scratch.

### Model 1 — Person Detection & Multi-Object Tracking (`YOLO11n` + `ByteTrack`)
- **Implementation:** `backend/app/detection/person_tracker.py` & `backend/app/detection/pipeline.py`
- **Weights File:** `backend/weights/yolo11n.pt` (`5.61 MB`, Ultralytics YOLO11 Nano)
- **Target Class:** COCO class `0` (`person` only, filtered via `classes=[0]`)
- **Algorithms Used:**
  1. **YOLO11n (Anchor-Free Single-Stage Detector):** Extracts multi-scale spatial features (C3k2 / SPPF / C2PSA attention backbone + decoupled head) in a single forward pass to predict bounding boxes `[x1, y1, x2, y2]` and objectness/class confidence scores (`conf >= 0.35`).
  2. **ByteTrack Multi-Object Tracker (`bytetrack.yaml`, `persist=True`):**
     - Uses a **Kalman Filter** to predict each tracked person's next bounding-box state across frames.
     - Performs **two-stage data association** (Hungarian algorithm over IoU/motion cost): first matching high-confidence detections to active tracks, then matching remaining low-confidence detections to recover occluded people without dropping track IDs.
     - Assigns persistent labels (`Person 1`, `Person 2`, ...) across frames; `tracker.reset()` clears `model.predictor = None` whenever a new camera/video starts so IDs begin cleanly.
- **Hardware & Anti-Backlog Optimization:**
  - **GPU (`cuda:0`):** `imgsz=640`, `half=True` (FP16), `jpeg_quality=80`, no sleep delay between frames.
  - **CPU (`cpu`):** `imgsz=320`, `half=False` (FP32), `jpeg_quality=65`, `0.25s` minimum cycle pace (`~4 FPS` cap) so CPU cores are shared cleanly with video decode and FastAPI.
  - **Newest-Frame Jump:** In `DetectionPipeline._run_loop()`, after `wait_for_frame()`, it fetches `buffer.get_latest()` to skip stale intermediate frames and eliminate cumulative latency.

---

### Model 2 — Spatio-Temporal Violence Detection (`Aleris X3D-M + ResNet18 Fusion`)
- **Implementation:** `backend/app/detection/violence_classifier.py` & `backend/app/detection/violence_pipeline.py`
- **Source Repository:** `mostafaalazzaly/aleris-violence-detector-x3d-resnet18` (`Apache-2.0`)
- **Weights File:** `backend/weights/violence/aleris-violence-detector-x3d-resnet18.onnx` (`69.76 MB` / `66.52 MiB`)
- **Classes (`labels.json`):** `0 -> Non-Violent`, `1 -> Violent`
- **Runtime:** ONNX Runtime `CPUExecutionProvider` (`intra_op_num_threads = max(1, min(2, cpu_count))`, `inter_op_num_threads = 1`), preserving GTX 1650 VRAM for YOLO models.
- **Algorithms & Preprocessing Methodology:**
  1. **Temporal Clip Sampling (`preprocess_frames`):**
     - Pulls up to `30` recent frames from `FrameBuffer` (requires `min_clip_frames = 16`).
     - Uniformly samples `16` frame indices using `np.linspace(0, len(frames) - 1, 16, dtype=int)`.
  2. **Spatial & Color Normalization:**
     - Resizes each frame to `224 × 224` (`cv2.INTER_LINEAR`), converts `BGR -> RGB`, scales to `[0, 1]`, and applies ImageNet channel normalization:
       $$\hat{x}_c = \frac{x_c - \mu_c}{\sigma_c}, \quad \mu = [0.485, 0.456, 0.406], \quad \sigma = [0.229, 0.224, 0.225]$$
     - Formats tensor as `(1, 16, 3, 224, 224)` (`B, T, C, H, W`, `float32`).
  3. **Dual-Stream Fusion Architecture (`model_config.json`):**
     - **X3D-M (3D Spatio-Temporal CNN):** Captures motion dynamics across the 16-frame clip (punches, kicks, rapid physical aggression).
     - **ResNet18 (2D Spatial CNN):** Extracts static frame-level visual cues.
     - **Feature Concatenation + MLP Classifier:** Features are fused (`1024 -> 512 -> 256 -> 2` with dropout `[0.5, 0.4, 0.3, 0.2]`) and converted to class probabilities via numerically stable softmax:
       $$P(y_i) = \frac{e^{z_i - \max(z)}}{\sum_j e^{z_j - \max(z)}}$$
  4. **Empty-Scene Gate:** If `DetectionPipeline` reports `people_count == 0` for longer than `person_grace_sec = 2.5s`, ONNX inference is skipped and `TemporalViolenceValidator` updates with `0.0` (`scene_gate = "no_people"`), preventing false violence alerts on empty rooms or camera flicker.
  5. **Temporal Consistency Validation (`TemporalViolenceValidator`):**
     - Maintains a sliding window of `window_size = 5` clip probabilities and computes moving average `smoothed = mean(history)`.
     - Counts `consecutive_hits` where `violent_probability >= 0.70` and `recent_hits` in the last `3` clips.
     - **States:**
       - `VIOLENCE_CONFIRMED` (`alert_active=True`): `consecutive_hits >= 3` **OR** (`recent_hits >= 2` and `smoothed >= 0.65`).
       - `SUSPICIOUS` (`alert_active=False`): `violent_probability >= 0.70` **OR** `smoothed >= 0.55`.
       - `NORMAL`: otherwise.
  - **Evaluation Interval:** `1.0s` (GPU) / `2.5s` (CPU).

---

### Model 3 — Fall & Posture Distress Analysis (`Human Fall Detection YOLOv11`)
- **Implementation:** `backend/app/detection/distress_analyzer.py` & `backend/app/detection/distress_pipeline.py`
- **Source Repository:** `melihuzunoglu/human-fall-detection` (`AGPL-3.0`)
- **Weights File:** `backend/weights/action/fall_detection_yolo11.pt` (`5.47 MB`, YOLOv11n)
- **Supported Labels:** `{0: "Fallen", 1: "Sitting", 2: "Standing"}`
- **Scope Note:** Explicitly scoped to posture/fall/prolonged-lying states; general physical aggression is handled by the violence model rather than inferred from posture labels.
- **Algorithms & Methodology:**
  1. **Single-Frame Posture Detection:** Runs `model.predict(frame, imgsz=640|320, conf=0.35, half=use_half)` to classify every visible person's body state (`Fallen`, `Sitting`, `Standing`).
  2. **IoU Cross-Model Subject Linking (`match_tracked_person`):**
     - Matches each posture bounding box $B_p$ against tracked ByteTrack boxes $B_t$ using **Intersection over Union**:
       $$\text{IoU}(B_p, B_t) = \frac{|B_p \cap B_t|}{|B_p \cup B_t|}$$
     - Links to the highest-IoU `Person <id>` whenever $\text{IoU} > 0.20$.
  3. **Empty-Scene Gate:** Skips posture inference if YOLO11n sees `0` people beyond `person_grace_sec = 2.5s`.
  4. **Temporal Fall & Duration State Machine (`TemporalDistressValidator`):**
     - Requires `fallen_count > 0` and `max_fallen_confidence >= 0.45` across consecutive checks (`required_hits = 3`), tracking continuous `duration_sec = now - fallen_started_at`.
     - **States:**
       - `POSSIBLE_FALL` (`alert_active=False`): fallen posture detected, `consecutive_hits < 3`.
       - `FALL_DETECTED` (`alert_active=True`): `consecutive_hits >= 3` and `duration_sec < 4.0s`.
       - `PROLONGED_LYING` (`alert_active=True`): `consecutive_hits >= 3` and `duration_sec >= 4.0s`.
       - `NORMAL`: `Sitting` / `Standing` / no fall.
  - **Evaluation Interval:** `0.5s` (GPU) / `1.5s` (CPU).

---

## 5. Video Acquisition & Streaming Pipeline

Implemented in `backend/app/video/source_manager.py`, `backend/app/video/frame_buffer.py`, and `backend/app/api/video_routes.py`.

1. **Unified Input Handling (`VideoSourceManager`):**
   - **Webcam (`source_type="webcam"`):** Probed via `probe_webcams(max_index=3)`. Opens with `cv2.CAP_DSHOW` on Windows (falling back to default OpenCV backend on Linux/Docker), with `CAP_PROP_BUFFERSIZE = 1` for minimal capture lag.
   - **IP / RTSP Camera (`source_type="ip_camera"`):** Validates `http://`, `https://`, `rtsp://`, `rtsps://` schemes and redacts any embedded URL credentials (`_mask_stream_url`) before exposing source labels to the UI/DB.
   - **Video File (`source_type="video_file"`):** Resolves files safely inside `backend/uploads/` or `sample_videos/` (rejecting path traversal). Supports optional continuous looping (`loop=True`) and paces playback by `(1.0 / source_fps)` capped at `[1, 120]` FPS (default `25 FPS`).
2. **Thread-Safe Ring Buffer (`FrameBuffer`):**
   - `collections.deque(maxlen=30)` protected by `threading.Condition()`.
   - Stores `FrameEntry(frame_id, timestamp, frame, width, height, jpeg_bytes)`.
   - Lazy-encodes JPEG previews once (`encode_entry_jpeg`) so multiple viewers do not re-compress the same raw frame.
3. **Chunked Video Uploads (`POST /api/video/upload`):**
   - Accepts `.mp4`, `.avi`, `.mov`; sanitizes filenames (`_sanitize_filename`) and appends UUID hex suffixes on collision.
   - Streams uploads to disk in `1 MB` chunks (`CHUNK_SIZE = 1048576`) to avoid RAM spikes on 8 GB systems, then verifies decodeability via OpenCV (`_inspect_video_file`).
4. **Live MJPEG Stream (`GET /api/video/stream`):**
   - Asynchronous generator (`StreamingResponse`, `multipart/x-mixed-replace; boundary=frame`) with client-disconnect detection (`request.is_disconnected()`).
   - Serves annotated frames from `DetectionPipeline.next_mjpeg_chunk()` when AI overlay is enabled, or raw frames from `VideoSourceManager.next_mjpeg_chunk()` when paused, rate-limited to `25 FPS` (GPU) / `10 FPS` (CPU).

---

## 6. Alert Validation, Evidence Capture & Notifications

### 5-Gate Alert Validation (`AlertValidationEngine`)
Running every `0.5s` in `backend/app/alerts/alert_engine.py`, `AlertValidationEngine` evaluates **Violence** and **Fall** rules independently (so a fall never triggers a violence incident):

| Gate | Violence Rule Requirement | Fall / Distress Rule Requirement |
| :--- | :--- | :--- |
| 1. Master & Rule Toggle | `alerts_enabled` AND `violence_enabled` | `alerts_enabled` AND `fall_enabled` |
| 2. Temporal Confirmation | `active == True`, `alert_active == True`, `consecutive_hits >= min_consecutive_hits` (default `3`) | `active == True`, `status in {"FALL_DETECTED", "PROLONGED_LYING"}`, `consecutive_hits >= min_consecutive_hits` (default `3`) |
| 3. Confidence Threshold | `max(raw_prob, smoothed_prob) >= violence_confidence_threshold` (default `0.70`) | `fallen_count >= 1` AND `max_fallen_confidence >= fall_confidence_threshold` (default `0.50`) |
| 4. Person Presence Gate | `people_count >= 1` (if `require_person_presence` enabled) and `scene_gate != "no_people"` | `person_present` AND `fallen_count >= 1` |
| 5. Per-Rule Cooldown | `now - last_alert_at["violence"] >= cooldown_seconds` (default `20.0s`) | `now - last_alert_at["fall"] >= cooldown_seconds` (default `20.0s`) |

- **Severity Assignment:**
  - Violence: `CRITICAL` if confidence $\ge 0.85$, else `HIGH`.
  - Fall: `CRITICAL` if `PROLONGED_LYING` or confidence $\ge 0.80$, else `HIGH`.

### Automatic Evidence Capture (`backend/app/alerts/evidence_capture.py`)
When an incident is confirmed while monitoring is active:
1. **JPEG Snapshot (`backend/evidence/images/<stem>.jpg`):** Saves the latest annotated JPEG (`DetectionPipeline`) or raw JPEG (`FrameBuffer`, quality `85`).
2. **H.264 MP4 Clip (`backend/evidence/videos/<stem>.mp4`):**
   - Pulls up to `30` recent frames from `FrameBuffer`, crops/resizes to even pixel dimensions (`width - width % 2`, `height - height % 2`) for `yuv420p` browser compatibility, and encodes via **PyAV (`libx264`, `preset="ultrafast"`, `movflags="faststart"`)** at `[8, 30]` FPS (falling back to OpenCV `mp4v` if needed).

### WebSockets & Multi-Channel Notifications
- **WebSocket (`backend/app/websocket/alert_manager.py`):** Captures the FastAPI `asyncio` event loop during `connect()` and uses `asyncio.run_coroutine_threadsafe` (`broadcast_sync`) so background worker threads push `incident_alert`, `incident_updated`, and `incident_deleted` JSON payloads to all connected dashboards immediately.
- **Email & TextBee SMS (`backend/app/alerts/notifier.py`):** Dispatched asynchronously on a daemon thread (`notify_incident_async`):
  - **SMTP Email:** Supports SSL (`port 465`) and STARTTLS (`port 587`), attaches the captured JPEG evidence snapshot, and retries transient failures up to **3 attempts** (`2.0s` delay; skips retries on `SMTPAuthenticationError`).
  - **TextBee SMS:** Sends JSON `{recipients, message}` with `x-api-key` header to `https://api.textbee.dev/api/v1/gateway/devices/{device_id}/send-sms` with **3 retries** on network/5xx errors (`< 500` client errors fail fast).

---

## 7. SQLite Database Schema (`backend/aegissafe.db`)

Managed by `IncidentStore` (`backend/app/database/incident_store.py`) with `PRAGMA journal_mode=WAL;` and a `threading.RLock()` for concurrent thread safety:

1. **`incidents`**: `id`, `incident_code` (`INC-YYYYMMDD-HHMMSS-<hex>`), `incident_type` (`violence` / `fall`), `title`, `severity`, `status` (`NEW` → `ACKNOWLEDGED` → `RESOLVED`), `confidence`, `people_count`, `source`, `source_type`, `description`, `validation_json`, `snapshot_filename`, `video_filename`, `created_at`, `updated_at`, `acknowledged_at`, `resolved_at`, `resolution_note`.
2. **`alert_settings`** (singleton row `id = 1`): `alerts_enabled`, `violence_enabled`, `fall_enabled`, `cooldown_seconds`, `violence_confidence_threshold`, `fall_confidence_threshold`, `min_consecutive_hits`, `require_person_presence`, `updated_at`.
3. **`notification_settings`** (singleton row `id = 1`): `email_enabled`, `smtp_host`, `smtp_port`, `smtp_username`, `smtp_password`, `email_from`, `email_recipients`, `use_tls`, `sms_enabled`, `textbee_api_key`, `textbee_device_id`, `sms_recipients`, `updated_at` *(secrets are masked with `********` on `GET /api/notifications/settings`)*.
4. **`notification_logs`**: `id`, `incident_id`, `channel` (`email` / `sms`), `recipient`, `status` (`SENT` / `FAILED`), `detail`, `created_at`.

---

## 8. API & WebSocket Endpoints

| Category | Method & Path | Purpose |
| :--- | :--- | :--- |
| **System** | `GET /`, `GET /api/health`, `GET /api/system` | Service status, OpenCV/PyTorch versions, CUDA/CPU inference device |
| **Video & Monitoring** | `GET /api/monitoring/status`, `POST /api/monitoring/start`, `POST /api/monitoring/stop` | Active feed status, unified AI summary, start/stop webcam, IP stream, or video file |
| | `GET /api/video/cameras`, `GET /api/video/uploads`, `POST /api/video/upload`, `DELETE /api/video/uploads/{filename}` | Probe local cameras, list/upload/delete `.mp4`/`.avi`/`.mov` files |
| | `GET /api/video/stream`, `GET /api/video/snapshot` | Live MJPEG stream (annotated or raw) and single-frame JPEG snapshot |
| **AI Pipelines** | `GET /api/detections`, `POST /api/detections/toggle` | YOLO11n + ByteTrack counts, IDs, boxes, FPS; toggle overlay |
| | `GET /api/violence/status`, `POST /api/violence/toggle` | X3D-M + ResNet18 probability, smoothed score, hits, clip history; toggle |
| | `GET /api/distress/status`, `POST /api/distress/toggle` | YOLOv11 posture classes, fallen duration, recent events; toggle |
| **Alerts & Incidents** | `GET /api/alerts/status`, `GET /api/alerts/settings`, `PUT /api/alerts/settings` | Live 5-gate state, cooldown timers, read/update SQLite alert thresholds |
| | `GET /api/incidents`, `GET /api/incidents/{id}`, `POST /api/incidents/{id}/acknowledge`, `POST /api/incidents/{id}/resolve`, `DELETE /api/incidents/{id}` | Incident lifecycle management & cascade cleanup of evidence files |
| | `GET /api/evidence/images/{filename}`, `GET /api/evidence/videos/{filename}` | View or download (`?download=true`) JPEG snapshots and MP4 clips |
| **Notifications** | `GET /api/notifications/settings`, `PUT /api/notifications/settings`, `POST /api/notifications/test`, `GET /api/notifications/logs` | Configure SMTP/TextBee, dispatch test email/SMS, inspect delivery logs |
| **Analytics & Health** | `GET /api/analytics/summary?days=7`, `GET /api/system/health` | 7-day incident trends, counts by type/status, CPU/RAM/GPU VRAM/model metrics |
| **WebSocket** | `WS /ws/alerts` | Real-time push for new alerts (`incident_alert`) and incident state updates |

---

## 9. Frontend Architecture (`frontend/src/App.jsx`)

- **Pages (Sidebar + `Ctrl+K` Command Palette):**
  1. **Dashboard:** Hero command bar, 4 KPI metric cards with live SVG sparklines (`Camera Sources`, `People Detected`, `Active Incidents`, `System Status`), tactical HUD live viewport, hardware/VRAM telemetry bars, AI module status rows, and recent alerts.
  2. **Live Monitoring:** Expanded live MJPEG player + source switcher (`Webcam`, `IP Stream`, `Video File`) + live ByteTrack table + Violence probability readout + Distress/Fall posture breakdown.
  3. **Video Analysis:** Chunked video upload with progress bar, sample/uploaded clip browser, loop toggle, and live detection preview.
  4. **Incident History:** Filterable (`Status`, `Type`) incident cards with `Acknowledge`, `Resolve` (with optional note), `View Evidence` modal (image + HTML5 `<video>` player), `Download Clip`, and `Delete`.
  5. **Analytics:** Recharts visualizations (7-day Violence vs. Fall stacked/grouped bar chart + live AI telemetry line chart) and live model/CPU/RAM/VRAM table.
  6. **Settings:** Persisted alert validation threshold form, SMTP Email & TextBee SMS configuration, live `Send Test Email` / `Send Test SMS` buttons, and recent notification delivery log viewer.
- **Polling Strategy:** Uses an `inFlightRefreshRef` lock so slow requests never overlap. Fast telemetry polls every `1200 ms` (local) / `2500 ms` (remote) during active monitoring (`4000 ms` / `6000 ms` idle), while heavier SQLite/psutil endpoints (`/api/system`, `/api/incidents`, `/api/system/health`, `/api/analytics/summary`) refresh every 3rd cycle.

---

## 10. Step-by-Step Runtime Execution Flow (How It Runs)

1. **Startup:** FastAPI loads routers, initializes `aegissafe.db` (WAL mode + default settings), primes `psutil`, and binds pipeline lifecycle hooks via `lifespan`. React connects to `VITE_API_BASE` (default `http://127.0.0.1:8000`) and opens `WS /ws/alerts`.
2. **Source Activation (`POST /api/monitoring/start`):**
   - `VideoSourceManager` opens the webcam/RTSP/video file and spawns `aegis-capture-<type>`, pushing raw BGR frames into `FrameBuffer(maxlen=30)`.
   - Start hooks immediately spawn 4 background daemon threads:
     - `aegis-person-detector` (YOLO11n + ByteTrack)
     - `aegis-violence-classifier` (X3D-M + ResNet18 ONNX)
     - `aegis-distress-analyzer` (YOLOv11 Fall/Posture)
     - `aegis-alert-validator` (5-Gate Alert Engine)
3. **Continuous Processing:**
   - Capture thread updates `FrameBuffer`; `DetectionPipeline` draws ByteTrack boxes onto the newest frame and notifies `/api/video/stream` subscribers.
   - `ViolencePipeline` samples 16 frames from the last 30 frames every `1.0s`/`2.5s` (when people are present) and updates temporal violence hits.
   - `DistressPipeline` checks the latest frame every `0.5s`/`1.5s`, links fallen boxes to ByteTrack IDs via IoU, and tracks fall duration.
4. **Incident Triggering:** When `AlertValidationEngine` sees all 5 gates pass for Violence or Fall:
   - Captures a JPEG snapshot + 30-frame H.264 MP4 clip from `FrameBuffer`.
   - Inserts the incident into SQLite `incidents`.
   - Broadcasts `{type: "incident_alert", incident}` over `/ws/alerts` to update the React dashboard immediately.
   - Dispatches SMTP Email (with JPEG attached) and TextBee SMS in a background thread and logs results to `notification_logs`.
5. **Operator Resolution:** The operator reviews the snapshot/clip in **Incident History**, clicks **Acknowledge** and **Resolve** (recording timestamps & resolution notes in SQLite), and broadcasts `incident_updated` over WebSockets.

---

## 11. Verification & Deployment Notes

### Automated Test Suite (`backend/tests/`, 15/15 Passing)
- `test_video_acquisition.py`: Ring buffer eviction, lazy JPEG caching, video upload/stream/cleanup, URL/camera validation.
- `test_person_detection.py`: YOLO11n + ByteTrack inference, drawing non-mutation, `/api/detections` endpoints.
- `test_violence_detection.py`: 16-frame preprocessing `(1, 16, 3, 224, 224)`, ONNX inference, temporal spike rejection, empty-scene gating.
- `test_distress_analysis.py`: Fall/Sitting/Standing inference, IoU person matching, `POSSIBLE_FALL` → `FALL_DETECTED` → `PROLONGED_LYING` state transitions.
- `test_alerts_and_incidents.py`: 5-gate validation, cooldown isolation between violence and fall, H.264 evidence capture, SQLite lifecycle, WebSocket broadcasts.
- `test_notifications_analytics_and_e2e.py`: SMTP/TextBee mocks with retries, SQLite analytics summary, CPU/RAM/GPU `/api/system/health`.

### Running Locally vs. Cloud Deployment
- **Local Development (Recommended for Real-Time GPU + Webcam):** Run FastAPI (`uvicorn app.main:app --reload --host 127.0.0.1 --port 8000`) with `backend/venv` CUDA PyTorch on GTX 1650 + React (`npm run dev -- --port 5173`).
- **Cloud Container (`Dockerfile`):** Installs CPU PyTorch on `python:3.11-slim-bookworm`, downloads the 3 model weights (~81 MB total), and runs Uvicorn on `${PORT:-7860}`. Requires **>= 2 GB RAM** (e.g., Hugging Face `cpu-basic` 16 GB RAM or paid VPS); 512 MB RAM / 0.1 vCPU free tiers will bottleneck or hit Out-of-Memory errors under concurrent PyTorch + ONNX inference.
- **Public Frontend:** Deployed on Vercel at `https://aegisafe-f7bj.vercel.app/` (`VITE_API_BASE` configures which backend instance it connects to).
