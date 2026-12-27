#!/bin/bash
cd /workspace/voiceonly/backend
export TEMP_DIR=/tmp/vo-jobs
export SEPARATOR=auto
export DEMUCS_MODEL=htdemucs
export WORKERS=1
export JOB_TTL_SECONDS=900
export APP_PASSWORD=voiceonly
export FRONTEND_DIST=/workspace/voiceonly/frontend/dist
exec python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --log-level info
