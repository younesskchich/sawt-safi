"""ffprobe / ffmpeg helpers: inspection, extraction, enhancement, remuxing."""

from __future__ import annotations

import json
import math
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .config import settings


class MediaError(Exception):
    """A user-facing media problem, carrying the API error code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class MediaInfo:
    duration: float
    video_codec: str
    width: int
    height: int
    fps: float
    pix_fmt: str
    has_audio: bool
    audio_codec: str
    audio_channels: int
    audio_sample_rate: int
    container: str


def _run(cmd: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def probe(path: Path) -> MediaInfo:
    proc = _run(
        [
            settings.ffprobe,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]
    )
    if proc.returncode != 0:
        raise MediaError("unsupported_format", f"ffprobe could not read the file: {proc.stderr.strip()[:200]}")
    try:
        data = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise MediaError("unsupported_format", "unreadable media metadata") from exc

    streams = data.get("streams", [])
    fmt = data.get("format", {})
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)

    if video is None:
        raise MediaError("unsupported_format", "no video stream in this file")

    try:
        duration = float(fmt.get("duration") or video.get("duration") or 0.0)
    except (TypeError, ValueError):
        duration = 0.0

    fps = 0.0
    for key in ("avg_frame_rate", "r_frame_rate"):
        raw = video.get(key) or "0/0"
        try:
            num, den = raw.split("/")
            if float(den) > 0:
                fps = round(float(num) / float(den), 3)
                if fps > 0:
                    break
        except (ValueError, ZeroDivisionError):
            continue

    return MediaInfo(
        duration=duration,
        video_codec=(video.get("codec_name") or "").lower(),
        width=int(video.get("width") or 0),
        height=int(video.get("height") or 0),
        fps=fps,
        pix_fmt=(video.get("pix_fmt") or "").lower(),
        has_audio=audio is not None,
        audio_codec=(audio.get("codec_name") or "").lower() if audio else "",
        audio_channels=int(audio.get("channels") or 0) if audio else 0,
        audio_sample_rate=int(audio.get("sample_rate") or 0) if audio else 0,
        container=(fmt.get("format_name") or "").lower(),
    )


ALLOWED_CONTAINERS = ("mp4", "mov", "m4a", "3gp", "matroska", "webm")


def validate(info: MediaInfo) -> None:
    if not any(tag in info.container for tag in ALLOWED_CONTAINERS):
        raise MediaError("unsupported_format", f"container not supported: {info.container}")
    if not info.has_audio:
        raise MediaError("no_audio", "this video has no audio track")
    if info.duration <= 0.2:
        raise MediaError("unsupported_format", "video is too short to contain speech")
    if info.duration > settings.max_duration_s:
        raise MediaError("duration_too_long", f"video is longer than {settings.max_duration_s}s")


def extract_audio(src: Path, dst: Path) -> Path:
    """Decode the audio track to 44.1k stereo PCM. The video stream is untouched."""
    proc = _run(
        [
            settings.ffmpeg,
            "-v",
            "error",
            "-y",
            "-i",
            str(src),
            "-map",
            "0:a:0",
            "-vn",
            "-ac",
            "2",
            "-ar",
            "44100",
            "-c:a",
            "pcm_s16le",
            str(dst),
        ],
        timeout=600,
    )
    if proc.returncode != 0 or not dst.exists() or dst.stat().st_size == 0:
        raise MediaError("separation_failed", f"audio extraction failed: {proc.stderr.strip()[:200]}")
    return dst


ENHANCE_CHAIN = (
    # clear the rumble below the voice, take a little mud out of the low mids,
    # lift presence so poetry reads on a phone speaker, then level it for a Story
    "highpass=f=85:poles=2,"
    "equalizer=f=240:width_type=q:w=1.1:g=-2.5,"
    "equalizer=f=3100:width_type=q:w=1.4:g=2.5,"
    "acompressor=threshold=-18dB:ratio=2.8:attack=8:release=180:makeup=1.5,"
    "loudnorm=I=-16:TP=-1.5:LRA=11"
)


def enhance_audio(src: Path, dst: Path) -> Path:
    proc = _run(
        [
            settings.ffmpeg,
            "-v",
            "error",
            "-y",
            "-i",
            str(src),
            "-af",
            ENHANCE_CHAIN,
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(dst),
        ],
        timeout=600,
    )
    if proc.returncode != 0 or not dst.exists():
        # enhancement is a polish step; fall back to the raw vocals rather than failing the job
        return src
    return dst


INSTAGRAM_SAFE_VIDEO = {"h264", "hevc"}
INSTAGRAM_SAFE_PIX = {"yuv420p", "yuvj420p"}


def remux(src: Path, audio: Path, dst: Path, info: MediaInfo) -> str:
    """Put the isolated voice back under the original video stream.

    Video is stream-copied whenever the source is already an MP4-friendly codec at
    8-bit 4:2:0, so the picture is bit-identical. Anything else (VP9/AV1/10-bit/odd
    dimensions) is re-encoded to H.264 yuv420p, because Instagram rejects those.
    """
    even_dims = info.width % 2 == 0 and info.height % 2 == 0
    can_copy = (
        info.video_codec in INSTAGRAM_SAFE_VIDEO
        and info.pix_fmt in INSTAGRAM_SAFE_PIX
        and even_dims
        and "webm" not in info.container
    )

    base = [
        settings.ffmpeg,
        "-v",
        "error",
        "-y",
        "-i",
        str(src),
        "-i",
        str(audio),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
    ]
    tail = [
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-movflags",
        "+faststart",
        "-map_metadata",
        "0",
    ]
    if info.duration > 0:
        tail += ["-t", f"{info.duration:.3f}"]

    if can_copy:
        cmd = base + ["-c:v", "copy"] + tail + [str(dst)]
        mode = "copy"
    else:
        cmd = base + [
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-vf",
            "scale=trunc(iw/2)*2:trunc(ih/2)*2",
        ] + tail + [str(dst)]
        mode = "transcode"

    proc = _run(cmd, timeout=settings.job_timeout_s)
    if proc.returncode != 0 or not dst.exists() or dst.stat().st_size == 0:
        raise MediaError("internal", f"remux failed: {proc.stderr.strip()[:300]}")
    return mode


def video_stream_md5(path: Path) -> str:
    """Hash of the decoded-free video packet stream; equal hashes mean a true stream copy."""
    proc = _run(
        [
            settings.ffmpeg,
            "-v",
            "error",
            "-i",
            str(path),
            "-map",
            "0:v:0",
            "-c",
            "copy",
            "-f",
            "md5",
            "-",
        ],
        timeout=300,
    )
    return proc.stdout.strip()


def band_rms_db(path: Path, low: float, high: float, sample_rate: int = 16000) -> float:
    """RMS level (dBFS) of one frequency band, measured on a mono decode."""
    import numpy as np

    raw = subprocess.run(
        [
            settings.ffmpeg,
            "-v",
            "error",
            "-i",
            str(path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(sample_rate),
            "-f",
            "f32le",
            "-",
        ],
        capture_output=True,
        timeout=300,
    ).stdout
    if not raw:
        return float("nan")
    samples = np.frombuffer(raw, dtype=np.float32)
    if samples.size < 256:
        return float("nan")
    spec = np.abs(np.fft.rfft(samples * np.hanning(samples.size)))
    freqs = np.fft.rfftfreq(samples.size, 1.0 / sample_rate)
    band = spec[(freqs >= low) & (freqs <= high)]
    if band.size == 0:
        return float("nan")
    energy = float(np.mean(band**2))
    if energy <= 1e-20:
        return -120.0
    return round(10.0 * math.log10(energy), 2)
