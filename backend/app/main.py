"""FastAPI service: upload, status, media, download — plus the built SPA."""

from __future__ import annotations

import logging
import os
import re
import time
from pathlib import Path

from contextlib import asynccontextmanager

from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask

from . import media, separators
from .config import check_binaries, settings
from .jobs import enqueue, start_workers, store

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
)
log = logging.getLogger("voiceonly")


STARTED_AT = time.time()


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.ensure_dirs()
    start_workers()
    active = separators.describe_active()
    log.info(
        "voiceonly up | temp=%s ttl=%ss workers=%s separator=%s/%s auth=%s",
        settings.temp_dir,
        settings.ttl_seconds,
        settings.workers,
        active["separator"],
        active["model"],
        settings.auth_required,
    )
    yield


app = FastAPI(
    title="صوت صافي · VoiceOnly",
    version="1.0.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "Content-Length", "Accept-Ranges", "Content-Range"],
)


def _error(code: str, message: str, status: int) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


@app.middleware("http")
async def passphrase_gate(request: Request, call_next):
    """One shared passphrase, for a personal instance. No accounts, no sessions DB."""
    if not settings.auth_required:
        return await call_next(request)

    path = request.url.path
    guarded = path.startswith("/api") and path not in {"/api/health"}
    supplied = (
        request.headers.get("x-voiceonly-key")
        or request.query_params.get("k")
        or request.cookies.get("vo_key")
    )
    if guarded and supplied != settings.app_password:
        return _error("unauthorized", "passphrase required", 401)

    response = await call_next(request)
    if request.query_params.get("k") == settings.app_password:
        response.set_cookie(
            "vo_key",
            settings.app_password,
            max_age=30 * 24 * 3600,
            httponly=True,
            samesite="lax",
        )
    return response


# ---------------------------------------------------------------- meta


@app.get("/api/health")
def health() -> dict:
    return {
        "ok": True,
        "binaries": check_binaries(),
        "separator": separators.describe_active(),
        "queue_depth": store.pending(),
        "workers": settings.workers,
        "uptime_s": int(time.time() - STARTED_AT),
    }


@app.get("/api/config")
def config() -> dict:
    active = separators.describe_active()
    return {
        "max_upload_bytes": settings.max_upload_bytes,
        "max_duration_s": settings.max_duration_s,
        "accepted_mime": ["video/mp4", "video/quicktime", "video/webm"],
        "accepted_ext": ["mp4", "mov", "webm"],
        "ttl_seconds": settings.ttl_seconds,
        "separator": active["separator"],
        "model": active["model"],
        "auth_required": settings.auth_required,
        "enhance_default": settings.enhance_default,
        "queue_depth": store.pending(),
        "workers": settings.workers,
    }


# ---------------------------------------------------------------- upload


def _safe_name(raw: str) -> str:
    name = Path(raw or "video.mp4").name
    name = re.sub(r"[^\w.\- ()\u0600-\u06FF]", "_", name)
    return name[:120] or "video.mp4"


@app.post("/api/process")
async def process(
    request: Request,
    filename: str = Query("video.mp4"),
    enhance: bool = Query(False),
) -> JSONResponse:
    if store.pending() >= settings.max_queue:
        return _error("queue_full", "a job is already queued", 429)

    declared = request.headers.get("content-length")
    if declared and int(declared) > settings.max_upload_bytes:
        return _error("too_large", f"file is larger than {settings.max_upload_mb} MB", 413)

    job = store.create(_safe_name(filename), int(declared or 0), enhance)
    written = 0
    try:
        with job.src.open("wb") as sink:
            async for chunk in request.stream():
                if not chunk:
                    continue
                written += len(chunk)
                if written > settings.max_upload_bytes:
                    raise ValueError("too_large")
                sink.write(chunk)
    except ValueError:
        store.drop(job.id)
        return _error("too_large", f"file is larger than {settings.max_upload_mb} MB", 413)
    except Exception as exc:  # client hung up mid-upload
        store.drop(job.id)
        log.warning("upload aborted for %s: %s", job.id, exc)
        return _error("internal", "upload aborted", 400)

    if written == 0:
        store.drop(job.id)
        return _error("unsupported_format", "empty upload", 400)

    job.size = written
    try:
        enqueue(job)
    except Exception:
        store.drop(job.id)
        return _error("queue_full", "a job is already queued", 429)

    log.info("job %s queued (%s, %.1f MB, enhance=%s)", job.id, job.filename, written / 1e6, enhance)
    return JSONResponse({"job_id": job.id}, status_code=202)


@app.get("/api/status/{job_id}")
def status(job_id: str) -> JSONResponse:
    job = store.get(job_id)
    if job is None:
        return _error("expired", "job not found or already cleaned up", 404)
    return JSONResponse(job.snapshot(queue_position=store.position(job_id)))


# ---------------------------------------------------------------- media


def _serve(job_id: str, kind: str, download: bool) -> FileResponse | JSONResponse:
    job = store.get(job_id)
    if job is None:
        return _error("expired", "job not found or already cleaned up", 404)

    if kind == "original":
        path = job.src
    else:
        path = job.out_path
    if not path.exists():
        return _error("expired", "file no longer on disk", 404)

    if download and job.state == "done" and job.result:
        def _mark() -> None:
            job.downloaded_at = time.time()

        return FileResponse(
            path,
            media_type="video/mp4",
            filename=job.result["filename"],
            background=BackgroundTask(_mark),
        )

    return FileResponse(
        path,
        media_type="video/mp4" if kind == "clean" or job.filename.lower().endswith(".mp4") else "video/quicktime",
        headers={"Content-Disposition": "inline", "Cache-Control": "private, max-age=300"},
    )


@app.get("/api/media/{job_id}/{kind}")
def media_file(job_id: str, kind: str):
    if kind not in {"original", "clean"}:
        return _error("unsupported_format", "unknown media kind", 404)
    return _serve(job_id, kind, download=False)


@app.get("/api/download/{job_id}")
def download(job_id: str):
    return _serve(job_id, "clean", download=True)


@app.delete("/api/job/{job_id}")
def drop(job_id: str) -> dict:
    job = store.get(job_id)
    if job is not None:
        job.cancel.set()
        store.drop(job_id)
    return {"deleted": True}


# ---------------------------------------------------------------- static UI

DIST = Path(os.environ.get("FRONTEND_DIST", Path(__file__).resolve().parents[2] / "frontend" / "dist"))

if DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/")
    def index():
        return FileResponse(DIST / "index.html", media_type="text/html")

    @app.get("/{path:path}")
    def spa(path: str):
        candidate = DIST / path
        if candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(DIST / "index.html", media_type="text/html")
else:  # dev: the Vite server serves the UI
    log.warning("frontend build not found at %s; serving API only", DIST)

