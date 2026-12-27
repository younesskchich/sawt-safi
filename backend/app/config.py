"""Runtime configuration, all from environment variables (see .env.example)."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path


def _env(name: str, default: str) -> str:
    value = os.environ.get(name)
    return default if value is None or value.strip() == "" else value.strip()


def _int(name: str, default: int) -> int:
    try:
        return int(_env(name, str(default)))
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(_env(name, str(default)))
    except ValueError:
        return default


def _bool(name: str, default: bool) -> bool:
    return _env(name, "1" if default else "0").lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    # storage
    temp_dir: Path = field(default_factory=lambda: Path(_env("TEMP_DIR", "/data/jobs")))
    ttl_seconds: int = field(default_factory=lambda: _int("JOB_TTL_SECONDS", 900))
    download_grace_seconds: int = field(default_factory=lambda: _int("DOWNLOAD_GRACE_SECONDS", 120))
    cleanup_interval_seconds: int = field(default_factory=lambda: _int("CLEANUP_INTERVAL_SECONDS", 60))

    # limits
    max_upload_mb: int = field(default_factory=lambda: _int("MAX_UPLOAD_MB", 100))
    max_duration_s: int = field(default_factory=lambda: _int("MAX_DURATION_SECONDS", 180))
    job_timeout_s: int = field(default_factory=lambda: _int("JOB_TIMEOUT_SECONDS", 1800))

    # processing
    separator: str = field(default_factory=lambda: _env("SEPARATOR", "auto").lower())
    demucs_model: str = field(default_factory=lambda: _env("DEMUCS_MODEL", "htdemucs"))
    demucs_device: str = field(default_factory=lambda: _env("DEMUCS_DEVICE", "cpu"))
    demucs_shifts: int = field(default_factory=lambda: _int("DEMUCS_SHIFTS", 1))
    # measured wall-clock seconds per second of audio; drives the progress estimate
    demucs_rtf: float = field(default_factory=lambda: _float("DEMUCS_RTF", 1.2))
    spleeter_stems: str = field(default_factory=lambda: _env("SPLEETER_STEMS", "2stems"))
    enhance_default: bool = field(default_factory=lambda: _bool("ENHANCE_DEFAULT", True))
    workers: int = field(default_factory=lambda: max(1, _int("WORKERS", 1)))
    max_queue: int = field(default_factory=lambda: max(1, _int("MAX_QUEUE", 3)))

    # remote separators (optional)
    replicate_token: str = field(default_factory=lambda: _env("REPLICATE_API_TOKEN", ""))
    replicate_version: str = field(default_factory=lambda: _env("REPLICATE_MODEL_VERSION", ""))
    hf_token: str = field(default_factory=lambda: _env("HF_TOKEN", ""))
    hf_separation_url: str = field(
        default_factory=lambda: _env(
            "HF_SEPARATION_URL",
            "https://api-inference.huggingface.co/models/facebook/demucs",
        )
    )

    # access
    app_password: str = field(default_factory=lambda: _env("APP_PASSWORD", ""))
    cors_origins: list[str] = field(
        default_factory=lambda: [o.strip() for o in _env("CORS_ORIGINS", "*").split(",") if o.strip()]
    )
    public_base_url: str = field(default_factory=lambda: _env("PUBLIC_BASE_URL", ""))

    # binaries
    ffmpeg: str = field(default_factory=lambda: _env("FFMPEG_BIN", "ffmpeg"))
    ffprobe: str = field(default_factory=lambda: _env("FFPROBE_BIN", "ffprobe"))

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def auth_required(self) -> bool:
        return bool(self.app_password)

    def ensure_dirs(self) -> None:
        self.temp_dir.mkdir(parents=True, exist_ok=True)


settings = Settings()


def check_binaries() -> dict[str, bool]:
    return {
        "ffmpeg": shutil.which(settings.ffmpeg) is not None,
        "ffprobe": shutil.which(settings.ffprobe) is not None,
    }
