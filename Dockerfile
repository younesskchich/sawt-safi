# صوت صافي / VoiceOnly — one image: ffmpeg + Demucs + FastAPI + the built UI.
#
#   docker build -t voiceonly .
#   docker run -p 8000:8000 -e APP_PASSWORD=my-pass -v voiceonly-jobs:/data/jobs voiceonly
#
# htdemucs wants ~1.5 GB RSS per run. On a 2 GB box keep WORKERS=1.

FROM node:20-slim AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci --no-audit --no-fund || npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    OMP_NUM_THREADS=2 \
    TEMP_DIR=/data/jobs \
    FRONTEND_DIST=/app/frontend/dist

# ffmpeg for the audio/video work, libgomp1 for torch
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg libgomp1 ca-certificates \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# CPU-only torch keeps the image ~2 GB smaller than the default CUDA wheels
COPY backend/requirements.txt backend/requirements-separation.txt ./backend/
RUN pip install --extra-index-url https://download.pytorch.org/whl/cpu \
      -r backend/requirements.txt \
 && pip install --extra-index-url https://download.pytorch.org/whl/cpu \
      -r backend/requirements-separation.txt

# bake the model into the image so the first request is not a 300 MB download
ENV TORCH_HOME=/opt/torch
RUN python -c "import demucs.pretrained, demucs.hdemucs; demucs.pretrained.get_model('htdemucs')" \
 || echo "model prefetch skipped; it will download on first use"

COPY backend/ ./backend/
COPY --from=ui /ui/dist ./frontend/dist

RUN useradd -m -u 10001 app && mkdir -p /data/jobs && chown -R app:app /data /app /opt/torch
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3).status==200 else 1)"

WORKDIR /app/backend
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
