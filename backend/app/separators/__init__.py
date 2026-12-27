"""Separator registry: pick the best backend this deployment can actually run."""

from __future__ import annotations

from ..config import settings
from .base import Separator, SeparationError
from .demucs_sep import DemucsSeparator
from .dsp_sep import DspSeparator
from .remote_sep import HfInferenceSeparator, ReplicateSeparator
from .spleeter_sep import SpleeterSeparator

__all__ = [
    "Separator",
    "SeparationError",
    "resolve",
    "candidates",
    "describe_active",
]


def candidates() -> list[Separator]:
    return [
        DemucsSeparator(),
        SpleeterSeparator(),
        ReplicateSeparator(),
        HfInferenceSeparator(),
        DspSeparator(),
    ]


def resolve(force: str | None = None) -> Separator:
    wanted = (force or settings.separator or "auto").lower()
    built = {s.name: s for s in candidates()}
    if wanted != "auto":
        chosen = built.get(wanted)
        if chosen is None:
            raise SeparationError(f"unknown SEPARATOR={wanted}")
        if not chosen.available():
            raise SeparationError(f"SEPARATOR={wanted} is not available in this environment")
        return chosen

    for name in ("demucs", "spleeter", "replicate", "huggingface", "dsp"):
        candidate = built[name]
        if candidate.available():
            return candidate
    return built["dsp"]


def describe_active() -> dict[str, str]:
    try:
        sep = resolve()
        return sep.describe()
    except SeparationError:
        return {"separator": "unavailable", "model": "unavailable"}
