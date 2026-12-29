FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=7860 \
    HOME=/home/user \
    YOLO_CONFIG_DIR=/tmp/Ultralytics \
    MPLCONFIGDIR=/tmp/matplotlib

WORKDIR /app

# System dependencies for OpenCV, PyAV (H.264 clip encoding), and model downloads
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libgl1 \
    libglib2.0-0 \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Install CPU PyTorch first, then backend dependencies
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir --upgrade pip setuptools wheel \
    && pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r /app/backend/requirements.txt

# Copy backend source and model configs
COPY backend /app/backend

# Create runtime directories and fetch pretrained weights into backend/weights/
RUN mkdir -p \
    /app/backend/uploads \
    /app/backend/evidence/images \
    /app/backend/evidence/videos \
    /app/backend/weights/violence \
    /app/backend/weights/action \
    /app/sample_videos \
    && cd /app/backend/weights \
    && python -c "from ultralytics import YOLO; YOLO('yolo11n.pt')" \
    && curl -fsSL "https://huggingface.co/mostafaalazzaly/aleris-violence-detector-x3d-resnet18/resolve/main/aleris-violence-detector-x3d-resnet18.onnx" \
       -o /app/backend/weights/violence/aleris-violence-detector-x3d-resnet18.onnx \
    && curl -fsSL "https://huggingface.co/melihuzunoglu/human-fall-detection/resolve/main/best.pt" \
       -o /app/backend/weights/action/fall_detection_yolo11.pt

# Hugging Face Spaces runs containers as UID 1000
RUN useradd -m -u 1000 user \
    && chown -R user:user /app /tmp

USER user
WORKDIR /app/backend

EXPOSE 7860

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
