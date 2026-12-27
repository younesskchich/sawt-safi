"""The pipeline: probe → extract → separate → (polish) → remux → report."""

from __future__ import annotations

import json
import time
import traceback
from pathlib import Path

from . import media, separators
from .config import settings
from .jobs import Job

BANDS = {
    "bass": (30.0, 160.0),
    "speech": (300.0, 3400.0),
    "air": (6500.0, 12000.0),
}


def _band_set(path: Path) -> dict[str, float]:
    return {name: media.band_rms_db(path, lo, hi) for name, (lo, hi) in BANDS.items()}


def run_job(job: Job) -> dict:
    started = time.time()
    job.begin()

    work = job.dir
    audio = work / "audio.wav"
    sep_dir = work / "sep"
    polished = work / "polished.wav"

    try:
        # 1. inspect + validate -------------------------------------------
        job.mark_stage("extract")
        info = media.probe(job.src)
        media.validate(info)
        job.set_stage_progress("extract", 30.0)

        # 2. pull the audio out, video untouched --------------------------
        media.extract_audio(job.src, audio)
        job.finish_stage("extract")
        _check_cancel(job)

        # 3. isolate the voice -------------------------------------------
        job.mark_stage("separate")
        separator = separators.resolve()
        vocals = separator.separate(
            audio,
            sep_dir,
            progress=lambda p: job.set_stage_progress("separate", p),
            cancel=job.cancel,
        )
        job.finish_stage("separate")
        _check_cancel(job)

        # 4. optional spoken-word polish ---------------------------------
        voice_track = vocals
        if job.enhance:
            job.mark_stage("polish")
            voice_track = media.enhance_audio(vocals, polished)
            job.finish_stage("polish")
            _check_cancel(job)

        # 5. rebuild the video around the clean voice --------------------
        job.mark_stage("remux")
        job.set_stage_progress("remux", 20.0)
        video_mode = media.remux(job.src, voice_track, job.out_path, info)
        job.finish_stage("remux")

        # 6. measure and report ------------------------------------------
        job.mark_stage("finalize")
        before = _band_set(job.src)
        after = _band_set(job.out_path)
        reductions = {
            name: round(before[name] - after[name], 2)
            for name in ("bass", "air")
            if before.get(name) is not None and after.get(name) is not None
        }
        music_reduction = round(sum(reductions.values()) / len(reductions), 2) if reductions else None

        out_size = job.out_path.stat().st_size
        stem = Path(job.filename).stem[:60] or "video"
        result = {
            "download_url": f"/api/download/{job.id}",
            "original_url": f"/api/media/{job.id}/original",
            "clean_url": f"/api/media/{job.id}/clean",
            "filename": f"{stem}-voiceonly.mp4",
            "size_bytes": out_size,
            "duration_s": round(info.duration, 2),
            "video_mode": video_mode,
            "video_codec": info.video_codec,
            "width": info.width,
            "height": info.height,
            "fps": info.fps,
            "audio_bitrate": "192k",
            "separator": separator.name,
            "model": separator.model,
            "enhanced": bool(job.enhance),
            "processing_ms": int((time.time() - started) * 1000),
            "bands_before": before,
            "bands_after": after,
            "music_reduction_db": music_reduction,
        }
        (work / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        job.complete(result)

        # 7. free the intermediates; keep only what the UI still needs
        for leftover in (audio, polished):
            leftover.unlink(missing_ok=True)
        for leftover in sep_dir.rglob("*"):
            if leftover.is_file():
                leftover.unlink(missing_ok=True)
        return result

    except Exception as exc:
        code = getattr(exc, "code", "internal")
        message = getattr(exc, "message", str(exc))
        if code == "internal":
            (work / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
        job.fail(code, message)
        raise


def _check_cancel(job: Job) -> None:
    if job.cancel.is_set():
        from .separators.base import SeparationError

        raise SeparationError("cancelled", code="cancelled")
