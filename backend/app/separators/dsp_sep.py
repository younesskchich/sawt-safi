"""Lightweight DSP fallback: no model, no network, ~200 MB RSS.

This is not AI separation. It is a spectral-subtraction gate that assumes the music
bed is more stationary than the voice: per frequency bin it estimates the steady
floor over time and subtracts it, then keeps a soft vocal band. It removes drones,
pads, sustained chords and steady drums well, and it keeps speech transients. A
real model does better on dense mixes, which is why it is the last resort.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable

import numpy as np

from .base import Separator, SeparationError


class DspSeparator(Separator):
    name = "dsp"
    model = "spectral-gate-v1"

    def available(self) -> bool:
        return True

    def separate(
        self,
        audio_in: Path,
        out_dir: Path,
        progress: Callable[[float], None],
        cancel: threading.Event,
    ) -> Path:
        from scipy.io import wavfile
        from scipy.signal import istft, medfilt, stft

        out_dir.mkdir(parents=True, exist_ok=True)
        sr, data = wavfile.read(str(audio_in))
        if data.ndim > 1:
            mono = data.astype(np.float32).mean(axis=1) / 32768.0
        else:
            mono = data.astype(np.float32) / 32768.0
        if mono.size < sr // 2:
            raise SeparationError("audio too short to separate")
        progress(10.0)
        if cancel.is_set():
            raise SeparationError("cancelled", code="cancelled")

        nper = 2048
        hop = 512
        freqs, times, Z = stft(mono, fs=sr, nperseg=nper, noverlap=nper - hop, window="hann")
        mag = np.abs(Z)
        phase = Z / (mag + 1e-12)
        progress(35.0)

        # steady floor per bin (music tends to sit there), then subtract it
        floor = np.percentile(mag, 18, axis=1, keepdims=True)
        ratio = mag / (floor + 1e-9)
        mask = np.clip(1.0 - 2.0 / np.maximum(ratio, 1e-6), 0.0, 1.0)

        # soft vocal band: keep the speech range, roll off the extremes
        f = freqs[:, None]
        band = np.ones_like(mag)
        band *= np.clip((f - 70.0) / 90.0, 0.0, 1.0)          # below ~160 Hz mostly music
        band *= np.clip((9000.0 - f) / 3000.0, 0.0, 1.0)      # hiss/cymbal top
        band *= 1.0 + 0.35 * np.exp(-0.5 * ((f - 1800.0) / 900.0) ** 2)  # speech presence
        mask = np.clip(mask * band, 0.0, 1.0)

        # smooth the mask so it does not sound watery
        for t in range(mask.shape[1]):
            mask[:, t] = medfilt(mask[:, t], kernel_size=5)
        progress(65.0)
        if cancel.is_set():
            raise SeparationError("cancelled", code="cancelled")

        _, recon = istft(Z * mask * phase, fs=sr, nperseg=nper, noverlap=nper - hop, window="hann")
        recon = recon[: mono.size].astype(np.float32)
        if recon.size < mono.size:
            recon = np.pad(recon, (0, mono.size - recon.size))

        peak = float(np.max(np.abs(recon))) or 1.0
        if peak > 0.99:
            recon = recon * (0.99 / peak)
        progress(85.0)

        stereo = np.stack([recon, recon], axis=1)
        out = out_dir / "vocals.wav"
        wavfile.write(str(out), sr, (stereo * 32767.0).astype(np.int16))
        progress(100.0)
        return out
