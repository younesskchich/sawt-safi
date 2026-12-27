"""Demucs (htdemucs / mdx) vocal isolation, run as a subprocess.

Using the CLI rather than the Python API keeps the model in its own process, so a
run cannot leave the web worker holding gigabytes of torch memory, and the tqdm
progress on stderr gives us a real percentage for the progress bar.
"""

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path
from typing import Callable

from ..config import settings
from .base import Separator, SeparationError

_PCT = re.compile(r"(\d{1,3})%\|")


class DemucsSeparator(Separator):
    name = "demucs"

    def __init__(self, model: str | None = None, device: str | None = None):
        self.model = model or settings.demucs_model
        self.device = device or settings.demucs_device

    def available(self) -> bool:
        try:
            import demucs  # noqa: F401
        except Exception:
            return False
        return True

    def _cmd(self, audio_in: Path, out_dir: Path) -> list[str]:
        runner = Path(__file__).with_name("demucs_runner.py")
        return [
            sys.executable,
            str(runner),
            "--two-stems",
            "vocals",
            "-n",
            self.model,
            "-d",
            self.device,
            "-j",
            "1",
            "--shifts",
            str(max(1, settings.demucs_shifts)),
            "--overlap",
            "0.25",
            "--filename",
            "{stem}/{track}.{ext}",
            "-o",
            str(out_dir),
            str(audio_in),
        ]

    def separate(
        self,
        audio_in: Path,
        out_dir: Path,
        progress: Callable[[float], None],
        cancel: threading.Event,
    ) -> Path:
        out_dir.mkdir(parents=True, exist_ok=True)
        env = dict(os.environ)
        env.setdefault("OMP_NUM_THREADS", str(max(1, os.cpu_count() or 1)))
        env.setdefault("MKL_NUM_THREADS", env["OMP_NUM_THREADS"])
        env.setdefault("TORCH_HOME", str(settings.temp_dir / ".torch"))

        proc = subprocess.Popen(
            self._cmd(audio_in, out_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            env=env,
            start_new_session=True,
        )

        peak = 0.0
        tail: list[str] = []
        audio_seconds = _wav_seconds(audio_in)
        estimate = max(3.0, audio_seconds * settings.demucs_rtf)
        started = time.time()
        stop = threading.Event()

        def tick() -> None:
            while not stop.wait(0.5):
                frac = min(1.0, (time.time() - started) / estimate)
                # ease toward 96% so a slow run never looks finished
                progress(min(96.0, 4.0 + 92.0 * frac))

        ticker = threading.Thread(target=tick, daemon=True)
        ticker.start()

        def pump() -> None:
            nonlocal peak
            assert proc.stderr is not None
            for line in proc.stderr:
                tail.append(line.rstrip())
                del tail[:-40]
                match = _PCT.search(line)
                if match:
                    value = min(96.0, float(match.group(1)))
                    if value > peak:
                        peak = value

        reader = threading.Thread(target=pump, daemon=True)
        reader.start()

        timed_out = False
        try:
            while True:
                try:
                    proc.wait(timeout=1.0)
                    break
                except subprocess.TimeoutExpired:
                    if cancel.is_set():
                        _terminate(proc)
                        raise SeparationError("cancelled", code="cancelled")
                    if settings.job_timeout_s and _elapsed(proc) > settings.job_timeout_s:
                        timed_out = True
                        _terminate(proc)
                        break
        finally:
            stop.set()
            reader.join(timeout=5)

        if timed_out:
            raise SeparationError("separation timed out", code="timeout")
        if cancel.is_set():
            raise SeparationError("cancelled", code="cancelled")
        if proc.returncode != 0:
            raise SeparationError("demucs failed: " + " | ".join(tail[-4:]))

        vocals = self._find_vocals(out_dir)
        if vocals is None:
            raise SeparationError("demucs produced no vocals track")
        progress(100.0)
        return vocals

    def _find_vocals(self, out_dir: Path) -> Path | None:
        # Demucs' layout under -o varies with --filename and version:
        #   <out>/<model>/<track>/<stem>.wav   or   <out>/<model>/<stem>/<track>.wav
        # so match on the file name itself and ignore the directory shape.
        candidates = [
            p
            for p in out_dir.rglob("*")
            if p.is_file()
            and p.suffix.lower() in {".wav", ".flac"}
            and (p.parent.name == "vocals" or p.stem == "vocals")
        ]
        return sorted(candidates)[0] if candidates else None


def _wav_seconds(path: Path) -> float:
    try:
        with wave.open(str(path)) as handle:
            frames = handle.getnframes()
            rate = handle.getframerate() or 44100
            return frames / rate
    except Exception:
        return 30.0


def _elapsed(proc: subprocess.Popen) -> float:
    try:
        import time

        return time.time() - proc._start_time  # type: ignore[attr-defined]
    except Exception:
        return 0.0


def _terminate(proc: subprocess.Popen) -> None:
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except Exception:
        proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            proc.kill()


def demucs_cli_present() -> bool:
    return shutil.which("demucs") is not None
