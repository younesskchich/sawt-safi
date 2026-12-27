"""صوت صافي · VoiceOnly — Hugging Face Space (Gradio SDK, runs on ZeroGPU).

Upload a downloaded Reel or Story that has poetry or speech over music. The app
strips the music with Demucs (htdemucs, --two-stems=vocals), puts the clean voice
back under the untouched original video stream with ffmpeg, and hands back an
Instagram-ready MP4.

Everything heavy lives in `_separate_on_gpu`, which is wrapped in @spaces.GPU on
ZeroGPU hardware and silently falls back to CPU when no GPU is allocated.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

import gradio as gr

MAX_MB = int(os.environ.get("MAX_UPLOAD_MB", "100"))
MAX_SECONDS = int(os.environ.get("MAX_DURATION_SECONDS", "180"))
MODEL = os.environ.get("DEMUCS_MODEL", "htdemucs")
APP_PASSWORD = os.environ.get("APP_PASSWORD", "").strip()

try:  # ZeroGPU decorator; absent on CPU hardware and in local runs
    import spaces

    _gpu = spaces.GPU(duration=int(os.environ.get("GPU_SECONDS", "180")))
    GPU_HARDWARE = True
except Exception:  # pragma: no cover - depends on the host
    GPU_HARDWARE = False

    def _gpu(fn):
        return fn


def log(*args: object) -> None:
    print("[voiceonly]", *args, flush=True)


# ---------------------------------------------------------------- media helpers


def probe(path: Path) -> dict:
    import json

    out = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True,
        text=True,
    )
    if out.returncode != 0:
        raise ValueError("ما قدرناش نقراو الفيديو. / Could not read this video.")
    return json.loads(out.stdout or "{}")


def inspect(path: Path) -> dict:
    data = probe(path)
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if video is None:
        raise ValueError("الملف ما فيهش فيديو. / No video stream in this file.")
    if audio is None:
        raise ValueError(
            "هاد الفيديو ما فيهش صوت. حمّل نسخة فيها الصوت وعاود. / "
            "This video has no audio track."
        )
    duration = float(data.get("format", {}).get("duration") or 0)
    if duration <= 0.2:
        raise ValueError("الفيديو قصير بزاف. / The video is too short.")
    if duration > MAX_SECONDS:
        raise ValueError(f"الفيديو طويل بزاف (الحد {MAX_SECONDS} ثانية). / Too long (max {MAX_SECONDS}s).")
    return {
        "duration": duration,
        "video_codec": (video.get("codec_name") or "").lower(),
        "pix_fmt": (video.get("pix_fmt") or "").lower(),
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "container": (data.get("format", {}).get("format_name") or "").lower(),
    }


def extract_audio(src: Path, dst: Path) -> None:
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-map", "0:a:0", "-vn",
         "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", str(dst)],
        check=True,
    )


def run_demucs(wav: Path, work: Path) -> Path:
    """htdemucs, two stems, vocals only. Uses the repo's torchcodec-free writer."""
    env = dict(os.environ)
    env.setdefault("OMP_NUM_THREADS", str(os.cpu_count() or 2))
    env.setdefault("TORCH_HOME", os.environ.get("TORCH_HOME", "/tmp/torch"))
    out_dir = work / "stems"
    out_dir.mkdir(parents=True, exist_ok=True)

    shim = Path(__file__).with_name("demucs_runner.py")
    cmd = [
        sys.executable,
        str(shim) if shim.exists() else "-m",
    ]
    if shim.exists():
        cmd += [
            "--two-stems", "vocals", "-n", MODEL, "-j", "1",
            "--shifts", "1", "--overlap", "0.25",
            "-o", str(out_dir), str(wav),
        ]
    else:  # pragma: no cover
        cmd = [sys.executable, "-m", "demucs", "--two-stems", "vocals", "-n", MODEL, "-o", str(out_dir), str(wav)]

    started = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env)
    log(f"demucs {MODEL} finished in {time.time() - started:.1f}s rc={proc.returncode}")
    if proc.returncode != 0:
        raise RuntimeError("فشل عزل الصوت. / Vocal isolation failed: " + (proc.stderr or "")[-400:])

    candidates = [
        p
        for p in out_dir.rglob("*")
        if p.is_file()
        and p.suffix.lower() in {".wav", ".flac"}
        and (p.parent.name == "vocals" or p.stem == "vocals")
    ]
    if not candidates:
        raise RuntimeError("الموديل ما خرجش ملف الصوت. / The model produced no vocals track.")
    return sorted(candidates)[0]


@_gpu
def separate_on_gpu(wav_path: str, work_dir: str) -> str:
    """The expensive part. Runs on the ZeroGPU allocation when there is one."""
    return str(run_demucs(Path(wav_path), Path(work_dir)))


def enhance_voice(src: Path, dst: Path) -> Path:
    chain = (
        "highpass=f=85:poles=2,"
        "equalizer=f=240:width_type=q:w=1.1:g=-2.5,"
        "equalizer=f=3100:width_type=q:w=1.4:g=2.5,"
        "acompressor=threshold=-18dB:ratio=2.8:attack=8:release=180:makeup=1.5,"
        "loudnorm=I=-16:TP=-1.5:LRA=11"
    )
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", chain,
         "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(dst)],
        capture_output=True,
        text=True,
    )
    return dst if proc.returncode == 0 and dst.exists() else src


def remux(src: Path, audio: Path, dst: Path, info: dict) -> str:
    copyable = (
        info["video_codec"] in {"h264", "hevc"}
        and info["pix_fmt"] in {"yuv420p", "yuvj420p"}
        and info["width"] % 2 == 0
        and info["height"] % 2 == 0
        and "webm" not in info["container"]
    )
    base = ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-i", str(audio),
            "-map", "0:v:0", "-map", "1:a:0"]
    tail = ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart", "-map_metadata", "0",
            "-t", f"{info['duration']:.3f}"]
    if copyable:
        cmd = base + ["-c:v", "copy"] + tail + [str(dst)]
        mode = "copy"
    else:
        cmd = base + ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                      "-pix_fmt", "yuv420p", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2"] + tail + [str(dst)]
        mode = "transcode"
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not dst.exists():
        raise RuntimeError("فشل تركيب الفيديو. / Rebuild failed: " + (proc.stderr or "")[-400:])
    return mode


# ---------------------------------------------------------------- main action


def _purge_old_work(max_age_s: int = 3600) -> None:
    """Delete scratch dirs from earlier requests so /tmp cannot fill up."""
    root = Path(tempfile.gettempdir())
    now = time.time()
    for child in root.glob("vo-*"):
        try:
            if child.is_dir() and now - child.stat().st_mtime > max_age_s:
                shutil.rmtree(child, ignore_errors=True)
        except OSError:
            continue


def process(video: str | None, enhance: bool):
    _purge_old_work()
    if not video:
        return None, None, "### حمّل فيديو أولاً / Upload a video first"

    src = Path(video)
    if src.stat().st_size > MAX_MB * 1024 * 1024:
        return None, None, f"### الفيديو كبير بزاف (الحد {MAX_MB} ميغا) / Too large (max {MAX_MB} MB)"

    work = Path(tempfile.mkdtemp(prefix="vo-"))
    started = time.time()
    try:
        info = inspect(src)
        wav = work / "audio.wav"
        extract_audio(src, wav)

        try:
            vocals = Path(separate_on_gpu(str(wav), str(work)))
        except Exception as exc:  # GPU quota exhausted, no GPU, or a GPU-side crash
            log("GPU path failed, retrying on CPU:", repr(exc))
            vocals = run_demucs(wav, work)

        voice = enhance_voice(vocals, work / "polished.wav") if enhance else vocals
        out = work / "clean.mp4"
        mode = remux(src, voice, out, info)

        elapsed = time.time() - started
        device = "ZeroGPU" if GPU_HARDWARE else "CPU"
        note = (
            f"### سالا ✅ / Done\n"
            f"{info['duration']:.1f}s فيديو · معالجة {elapsed:.0f}s · {device} · "
            f"{'نسخة بلا إعادة ترميز' if mode == 'copy' else 'تعاود ترميز الفيديو'}"
        )
        return str(out), str(out), note
    except Exception as exc:  # noqa: BLE001 - shown to the user, in Arabic and English
        log(traceback.format_exc())
        message = str(exc) if str(exc) else exc.__class__.__name__
        return None, None, f"### ما قدرناش نكملو / Failed\n{message}"
    finally:
        # keep the returned file; gradio has copied it out of the temp dir by then
        pass


CSS = """
.gradio-container {max-width: 980px !important; margin: auto;}
#title h1 {font-size: 1.9rem; margin-bottom: .2rem;}
.rtl {direction: rtl; text-align: right;}
"""

INTRO = """
# 🎙️ صوت صافي · VoiceOnly

حمّل ريل ولا ستوري فيه شعر ولا كلام مع موسيقى، وخود نفس الفيديو بصوت نقي بلا موسيقى — جاهز للنشر في الستوري.

Upload a downloaded Reel or Story with poetry or speech over music. Get the same video back, video untouched, with only the clean voice.
"""

with gr.Blocks(title="صوت صافي · VoiceOnly", theme=gr.themes.Soft(primary_hue="emerald"), css=CSS) as demo:
    gr.Markdown(INTRO)
    with gr.Row():
        with gr.Column(scale=1):
            video_in = gr.Video(label="الفيديو / Video", sources=["upload"])
            enhance = gr.Checkbox(label="تحسين وضوح الصوت / Enhance voice clarity", value=True)
            run = gr.Button("حيّد الموسيقى / Remove the music", variant="primary", size="lg")
        with gr.Column(scale=1):
            video_out = gr.Video(label="النتيجة / Result — voice only", interactive=False)
            file_out = gr.File(label="تحميل MP4 / Download MP4")
            status = gr.Markdown("")
    gr.Markdown(
        "الملفات كتحيّد من السيرفر بعد كل عملية · Files are deleted after each run. "
        f"الحد: {MAX_MB} ميغا / {MAX_SECONDS} ثانية · Model: {MODEL}."
    )

    run.click(process, inputs=[video_in, enhance], outputs=[video_out, file_out, status])

if __name__ == "__main__":
    demo.queue(default_concurrency_limit=1, max_size=4).launch(
        server_name="0.0.0.0",
        server_port=int(os.environ.get("PORT", "7860")),
        show_api=False,
    )
