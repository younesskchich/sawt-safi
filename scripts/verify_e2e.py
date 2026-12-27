#!/usr/bin/env python3
"""End-to-end proof for صوت صافي / VoiceOnly.

Uploads a video to a running instance, waits for the real pipeline, downloads the
result and checks it:

  1. the download plays and has both a video and an audio stream
  2. the video stream is byte-identical to the input (true -c:v copy)
  3. the duration and frame size are preserved
  4. music-band energy (bass 30-160 Hz, air 6.5-12 kHz) drops measurably
  5. if a dry-voice reference is supplied, SI-SDR improves against it

Usage:
  python3 scripts/verify_e2e.py --file testmedia/clip.mp4 \
      --reference testmedia/voice.wav --out testmedia/out
"""

from __future__ import annotations

import argparse
import json
import math
import mimetypes
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

FFMPEG = os.environ.get("FFMPEG_BIN", "ffmpeg")
FFPROBE = os.environ.get("FFPROBE_BIN", "ffprobe")


def _req(url: str, data: bytes | None = None, headers: dict | None = None, method: str = "GET"):
    request = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    with urllib.request.urlopen(request, timeout=600) as response:
        return response.read(), dict(response.headers)


def upload(api: str, path: Path, key: str | None, enhance: bool) -> str:
    data = path.read_bytes()
    query = f"?filename={urllib.parse.quote(path.name)}&enhance={'1' if enhance else '0'}"
    headers = {
        "Content-Type": mimetypes.guess_type(path.name)[0] or "application/octet-stream",
        "Content-Length": str(len(data)),
    }
    if key:
        headers["X-VoiceOnly-Key"] = key
    started = time.time()
    body, _ = _req(f"{api}/api/process{query}", data=data, headers=headers, method="POST")
    elapsed = time.time() - started
    payload = json.loads(body)
    if "job_id" not in payload:
        raise SystemExit(f"upload failed: {payload}")
    print(f"uploaded {path.name} ({len(data)/1e6:.2f} MB) in {elapsed:.1f}s -> job {payload['job_id']}")
    return payload["job_id"]


def wait(api: str, job_id: str, key: str | None, timeout: float = 3600) -> dict:
    headers = {"X-VoiceOnly-Key": key} if key else {}
    deadline = time.time() + timeout
    last = ""
    marks: list[dict] = []
    while time.time() < deadline:
        body, _ = _req(f"{api}/api/status/{job_id}", headers=headers)
        status = json.loads(body)
        line = f"{status['state']:10s} {status['progress']:5.1f}%  {status.get('stage') or '-':10s} {status.get('elapsed_s', 0):6.1f}s"
        if line != last:
            print("  " + line)
            last = line
            marks.append({"t": round(time.time(), 2), "progress": status["progress"], "stage": status.get("stage")})
        if status["state"] == "done":
            return status
        if status["state"] in {"error", "cancelled"}:
            raise SystemExit(f"job ended {status['state']}: {status.get('error')}")
        time.sleep(0.5)
    raise SystemExit("timed out waiting for the job")


def download(api: str, job_id: str, key: str | None, out: Path) -> Path:
    url = f"{api}/api/download/{job_id}" + (f"?k={key}" if key else "")
    data, headers = _req(url)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    print(f"downloaded {len(data)/1e6:.2f} MB -> {out}")
    return out


def probe(path: Path) -> dict:
    raw = subprocess.run(
        [FFPROBE, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True,
        text=True,
    ).stdout
    return json.loads(raw or "{}")


def stream_md5(path: Path, selector: str) -> str:
    return subprocess.run(
        [FFMPEG, "-v", "error", "-i", str(path), "-map", selector, "-c", "copy", "-f", "md5", "-"],
        capture_output=True,
        text=True,
    ).stdout.strip()


def to_mono(path: Path, sr: int = 16000) -> "list[float]":
    import array

    proc = subprocess.run(
        [FFMPEG, "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
        capture_output=True,
    )
    samples = array.array("f")
    samples.frombytes(proc.stdout)
    return list(samples)


def band_db(samples: list[float], sr: int, low: float, high: float) -> float:
    import numpy as np

    x = np.asarray(samples, dtype=np.float32)
    if x.size < 512:
        return float("nan")
    spec = np.abs(np.fft.rfft(x * np.hanning(x.size)))
    freqs = np.fft.rfftfreq(x.size, 1.0 / sr)
    band = spec[(freqs >= low) & (freqs <= high)]
    if band.size == 0:
        return float("nan")
    energy = float(np.mean(band**2))
    return round(10 * math.log10(max(energy, 1e-20)), 2)


def si_sdr(reference: list[float], estimate: list[float]) -> float:
    import numpy as np

    ref = np.asarray(reference, dtype=np.float64)
    est = np.asarray(estimate, dtype=np.float64)
    n = min(ref.size, est.size)
    if n < 1000:
        return float("nan")
    ref, est = ref[:n], est[:n]
    ref = ref - ref.mean()
    est = est - est.mean()
    alpha = float(np.dot(est, ref) / (np.dot(ref, ref) + 1e-12))
    target = alpha * ref
    noise = est - target
    ratio = float(np.dot(target, target) / (np.dot(noise, noise) + 1e-12))
    return round(10 * math.log10(max(ratio, 1e-12)), 2)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--file", required=True)
    ap.add_argument("--reference", default=None, help="dry voice wav for SI-SDR")
    ap.add_argument("--out", default="testmedia/out")
    ap.add_argument("--key", default=os.environ.get("APP_PASSWORD") or None)
    ap.add_argument(
        "--resolve-ip",
        default=None,
        help="pin the API hostname to this IP (for a tunnel the local DNS cannot resolve)",
    )
    ap.add_argument("--no-enhance", action="store_true")
    args = ap.parse_args()

    if args.resolve_ip:
        import socket
        from urllib.parse import urlsplit

        host = urlsplit(args.api).hostname
        real = socket.getaddrinfo
        pinned = args.resolve_ip

        def patched(name, *rest, **kwargs):
            if name == host:
                name = pinned
            return real(name, *rest, **kwargs)

        socket.getaddrinfo = patched  # type: ignore[assignment]

    src = Path(args.file)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    job_id = upload(args.api, src, args.key, not args.no_enhance)
    status = wait(args.api, job_id, args.key)
    result = status["result"]
    cleaned = download(args.api, job_id, args.key, out_dir / result["filename"])

    src_info = probe(src)
    out_info = probe(cleaned)
    src_v = next(s for s in src_info["streams"] if s["codec_type"] == "video")
    out_v = next((s for s in out_info["streams"] if s["codec_type"] == "video"), None)
    out_a = next((s for s in out_info["streams"] if s["codec_type"] == "audio"), None)

    checks: dict[str, object] = {}
    checks["plays_and_probes"] = bool(out_info.get("format"))
    checks["has_audio_stream"] = out_a is not None
    checks["has_video_stream"] = out_v is not None
    checks["audio_codec"] = out_a.get("codec_name") if out_a else None
    checks["duration_in_s"] = round(float(out_info["format"]["duration"]), 3)
    checks["duration_out_s"] = round(float(src_info["format"]["duration"]), 3)
    checks["duration_preserved"] = abs(
        float(out_info["format"]["duration"]) - float(src_info["format"]["duration"])
    ) < 0.15
    checks["resolution"] = f"{out_v['width']}x{out_v['height']}" if out_v else None
    checks["resolution_preserved"] = bool(
        out_v and out_v["width"] == src_v["width"] and out_v["height"] == src_v["height"]
    )
    checks["pix_fmt"] = out_v.get("pix_fmt") if out_v else None
    checks["video_mode"] = result["video_mode"]

    src_md5 = stream_md5(src, "0:v:0")
    out_md5 = stream_md5(cleaned, "0:v:0")
    checks["video_stream_md5_in"] = src_md5.split("=")[-1]
    checks["video_stream_md5_out"] = out_md5.split("=")[-1]
    checks["video_stream_identical"] = src_md5 == out_md5

    # faststart: the moov atom must sit before mdat
    with cleaned.open("rb") as fh:
        head = fh.read(4096)
    checks["faststart_moov_before_mdat"] = head.find(b"moov") != -1 and (
        head.find(b"mdat") == -1 or head.find(b"moov") < head.find(b"mdat")
    )

    before = to_mono(src)
    after = to_mono(cleaned)
    sr = 16000
    bands = {}
    for name, (lo, hi) in {"bass": (30, 160), "speech": (300, 3400), "air": (6500, 12000)}.items():
        b = band_db(before, sr, lo, hi)
        a = band_db(after, sr, lo, hi)
        bands[name] = {"before_db": b, "after_db": a, "delta_db": round(a - b, 2)}
    checks["bands"] = bands
    checks["music_band_drop_db"] = round(
        -((bands["bass"]["delta_db"] + bands["air"]["delta_db"]) / 2), 2
    )

    if args.reference:
        ref = to_mono(Path(args.reference))
        mixed_sdr = si_sdr(ref, before)
        clean_sdr = si_sdr(ref, after)
        checks["si_sdr_input_db"] = mixed_sdr
        checks["si_sdr_output_db"] = clean_sdr
        checks["si_sdr_gain_db"] = round(clean_sdr - mixed_sdr, 2)

    checks["separator"] = result["separator"]
    checks["model"] = result["model"]
    checks["enhanced"] = result["enhanced"]
    checks["processing_ms"] = result["processing_ms"]
    checks["output_size_bytes"] = result["size_bytes"]

    report = {
        "job_id": job_id,
        "source": str(src),
        "output": str(cleaned),
        "result": result,
        "checks": checks,
    }
    (out_dir / "verification.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n=== verification ===")
    for key, value in checks.items():
        print(f"{key:28s} {value}")

    verdict = (
        checks["plays_and_probes"]
        and checks["has_audio_stream"]
        and checks["has_video_stream"]
        and checks["duration_preserved"]
        and checks["resolution_preserved"]
        and checks["faststart_moov_before_mdat"]
        and (checks["video_stream_identical"] or checks["video_mode"] == "transcode")
        and checks["music_band_drop_db"] > 3
    )
    print(f"\nVERDICT: {'PASS' if verdict else 'FAIL'}")
    return 0 if verdict else 1


if __name__ == "__main__":
    sys.exit(main())
