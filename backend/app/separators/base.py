"""Separator interface shared by every backend."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable

ProgressFn = Callable[[float], None]


class SeparationError(Exception):
    def __init__(self, message: str, code: str = "separation_failed"):
        super().__init__(message)
        self.code = code
        self.message = message


class Separator:
    """Turns a stereo PCM wav into a vocals-only wav."""

    name = "base"
    model = "base"
    requires_network = False

    def available(self) -> bool:  # pragma: no cover - trivial
        return False

    def describe(self) -> dict[str, str]:
        return {"separator": self.name, "model": self.model}

    def separate(
        self,
        audio_in: Path,
        out_dir: Path,
        progress: ProgressFn,
        cancel: threading.Event,
    ) -> Path:  # pragma: no cover - interface
        raise NotImplementedError
