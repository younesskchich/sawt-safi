"""Spleeter 2-stem fallback (vocals vs accompaniment).

Spleeter needs TensorFlow 1.x-era wheels, so it is only used when it is actually
importable; the registry in ``__init__`` checks before selecting it.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable

from ..config import settings
from .base import Separator, SeparationError


class SpleeterSeparator(Separator):
    name = "spleeter"

    def __init__(self, stems: str | None = None):
        self.stems = stems or settings.spleeter_stems
        self.model = f"spleeter:{self.stems}"

    def available(self) -> bool:
        try:
            import spleeter  # noqa: F401
        except Exception:
            return False
        return True

    def separate(
        self,
        audio_in: Path,
        out_dir: Path,
        progress: Callable[[float], None],
        cancel: threading.Event,
    ) -> Path:
        try:
            from spleeter.separator import Separator as SpleeterCore
        except Exception as exc:  # pragma: no cover - import guarded by available()
            raise SeparationError(f"spleeter unavailable: {exc}") from exc

        out_dir.mkdir(parents=True, exist_ok=True)
        progress(5.0)
        core = SpleeterCore(self.stems)
        progress(15.0)
        if cancel.is_set():
            raise SeparationError("cancelled", code="cancelled")
        # Writes <out_dir>/<stem>/vocals.wav
        core.separate_to_file(str(audio_in), str(out_dir), codec="wav", sync=True)
        progress(95.0)
        found = sorted(out_dir.rglob("vocals.wav"))
        if not found:
            raise SeparationError("spleeter produced no vocals track")
        progress(100.0)
        return found[0]
