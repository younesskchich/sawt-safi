---
title: VoiceOnly - صوت صافي
emoji: 🎙️
colorFrom: green
colorTo: gray
sdk: gradio
sdk_version: 5.12.0
app_file: app.py
pinned: false
short_description: حيّد الموسيقى من ريل إنستغرام وخلّي الصوت
---

# صوت صافي · VoiceOnly

Upload a downloaded Instagram Reel or Story that has poetry or spoken words over
music. The app strips the music with Demucs (`htdemucs`, `--two-stems=vocals`),
then puts the clean voice back under the original video stream with ffmpeg
(`-c:v copy -c:a aac -b:a 192k -movflags +faststart`), and returns an MP4 that
plays on Instagram Stories for iOS and Android.

## Files in this Space

| file | what it is |
| --- | --- |
| `app.py` | the whole app: validation, Demucs call inside `@spaces.GPU`, ffmpeg rebuild |
| `demucs_runner.py` | runs the real `demucs.separate` CLI with a WAV writer that does not need torchcodec |
| `requirements.txt` | `demucs` only (torch/torchaudio come with the ZeroGPU image) |
| `packages.txt` | `ffmpeg` from apt |

## Hardware

- **ZeroGPU** (free tier, up to 2 Gradio Spaces per personal account): the Demucs
  call runs inside `@spaces.GPU`. A 30 s Reel takes roughly **4–10 s** there.
- If no GPU is allocated (quota used up, or the Space is on CPU Basic), the same
  code path runs on CPU: **35–60 s** for a 30 s Reel on 2 vCPU.
- The Space sleeps after ~48 h of inactivity; the first request after that takes
  ~30 s to wake it.

## Limits

- 100 MB per video, 180 s per video (both are env vars: `MAX_UPLOAD_MB`, `MAX_DURATION_SECONDS`).
- One job at a time (`default_concurrency_limit=1`), queue of 4.
- ZeroGPU gives a daily GPU-second quota; when it runs out the app silently
  falls back to CPU instead of failing.
- Files live in `/tmp` for the duration of the request only.
