# Ada2Physique backend — Cloud Run / Docker
# Phase 2 (video analysis) needs ≥ 2 GiB memory and ≥ 2 vCPU on Cloud Run; request timeout ≥ 300 s.
FROM python:3.11-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

# System libs: MediaPipe (GLES/EGL), OpenCV runtime, fonts for the report image.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgles2 libegl1 libgl1 libglib2.0-0 fonts-dejavu-core curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Pose model: pinned version + checksum so builds are reproducible.
ENV POSE_MODEL_PATH=/app/models/pose_landmarker_full.task
RUN mkdir -p /app/models \
    && curl -fsSL -o "$POSE_MODEL_PATH" \
       https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/1/pose_landmarker_full.task \
    && echo "5134a3aad27a58b93da0088d431f366da362b44e3ccfbe3462b3827a839011b1  $POSE_MODEL_PATH" | sha256sum -c -

# Copy only the physique package + shared db client it reuses.
COPY physique ./physique

EXPOSE 8080
CMD ["uvicorn", "physique.app:app", "--host", "0.0.0.0", "--port", "8080"]
