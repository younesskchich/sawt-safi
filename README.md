<div align="center">

# صوت صافي · VoiceOnly

**Strip the music from an Instagram video, keep only the voice.**

Take a downloaded Reel or Story with poetry or spoken words over music, and get the same video back with its original picture, a clean voice with no music, ready to post to your Story.

[![Latest release](https://img.shields.io/github/v/release/younesskchich/sawt-safi?label=release&color=14b8a6)](https://github.com/younesskchich/sawt-safi/releases/latest)
[![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](#run-it-yourself)
[![React + Vite](https://img.shields.io/badge/React%20%2B%20Vite-18-61DAFB?logo=react&logoColor=white)](#run-it-yourself)
[![ffmpeg](https://img.shields.io/badge/needs-ffmpeg-007808?logo=ffmpeg&logoColor=white)](#run-it-yourself)
[![Demucs](https://img.shields.io/badge/Demucs-htdemucs-14b8a6)](#how-it-works)

</div>

## Screenshots

| Interface in Arabic | Interface in English | Before processing | After processing |
| --- | --- | --- | --- |
| ![Arabic UI](docs/screenshots/ar-390.png) | ![English UI](docs/screenshots/en-390.png) | ![Before processing](docs/screenshots/before-390.png) | ![After processing](docs/screenshots/after-390.png) |
| The upload page, Arabic RTL | The same page in English | Video picked, with the voice-clarity option | The result: a before/after comparison and the MP4 download |

On a wide screen (1440):

| Arabic | English |
| --- | --- |
| ![Arabic at 1440](docs/screenshots/ar-1440.png) | ![English at 1440](docs/screenshots/en-1440.png) |

## How it works

1. You upload the video (a Reel or Story downloaded from Instagram). Limits: 100 MB and 180 seconds.
2. `ffprobe` checks that it is really a video, that it has an audio track, and how long it is.
3. `ffmpeg` extracts the audio alone, as a 44.1 kHz stereo WAV.
4. **Demucs** with `htdemucs` and `--two-stems=vocals` removes the music and keeps only the human voice.
5. `ffmpeg` puts the clean voice back under the **same** original video with `-c:v copy`: the picture is never re-encoded, and the result is an MP4 with `+faststart` that plays straight away in an Instagram Story.

## Run it yourself

You need **Python 3.11**, **Node 20+**, and **ffmpeg** on `PATH`.

```bash
# 1) backend (FastAPI)
python -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
pip install --extra-index-url https://download.pytorch.org/whl/cpu \
    -r backend/requirements-separation.txt      # torch + torchaudio + demucs, about 1 GB
cp .env.example .env                            # set APP_PASSWORD here

# 2) frontend (React + Vite)
cd frontend && npm install && npm run build && cd ..

# 3) run both on one port
cd backend && TEMP_DIR=../data/jobs python -m uvicorn app.main:app --port 8000
```

Open `http://localhost:8000/?k=<APP_PASSWORD>`. Without `APP_PASSWORD` the app stays open, which is only fine on a machine nobody else can reach.

Or with Docker, one command:

```bash
cp .env.example .env      # set APP_PASSWORD
docker compose up -d --build
```

## Deploy it free: a Hugging Face Space with ZeroGPU

The `space/` folder holds the five files, and that is what actually runs:

1. A free Hugging Face account, and stay on the free tier.
2. **New Space** → SDK: **Gradio** → Hardware: **ZeroGPU (free)** → Visibility: **Private** (this is a personal tool, not a product).
3. Upload the five files from `space/`: `app.py`, `demucs_runner.py`, `requirements.txt`, `packages.txt`, `README.md`.
4. The Space builds itself in 2–4 minutes; then open it and upload a video.

Or from the terminal:

```bash
pip install -U huggingface_hub
hf auth login                       # your token, with write access
hf upload <your-username>/voiceonly space/ . --repo-type=space
```

The full details (cost, speed on ZeroGPU, and the limits) are in [`space/README.md`](space/README.md). There is no ready-to-use link here: the Space is private, and everyone deploys their own.

## Measured, not estimated

All of this comes from `docs/evidence/`, on a synthetic 15-second clip (720×1280, H.264 + AAC), on **CPU**, on 1 vCPU and 2 GB:

| Step | Time |
| --- | --- |
| ffprobe + validation + audio extraction | 0.4 s |
| Demucs htdemucs (`--two-stems=vocals`, shifts=1) | 17.5 s |
| Voice polish (optional) | 0.4 s |
| Remux (`-c:v copy`) | 0.5 s |
| **Total per video** | **18.5 s** |

- About **1.15 seconds of processing per second of audio** on one core.
- Peak memory for the Demucs process: **1.46 GB**, which is why `WORKERS=1` is the default.
- MD5 of the video stream: **identical before and after**, so `-c:v copy` is confirmed, not claimed.

## What it doesn't do

- It is not multi-user: one shared passphrase (`APP_PASSWORD`) instead of accounts. No sign-up, no user database.
- The limits are enforced in code: **100 MB** and **180 seconds** per video (`MAX_UPLOAD_MB`, `MAX_DURATION_SECONDS`).
- **One heavy job at a time**: `WORKERS=1` and `MAX_QUEUE=3`, because each htdemucs run wants about 1.5 GB.
- Files are **deleted automatically**: after 15 minutes (`JOB_TTL_SECONDS=900`), or after the download plus 2 minutes.
- It does not remove music perfectly: this is stem separation, not magic. If the voice and the music overlap heavily, some residue stays.
- The picture is only changed when the source is not H.264/HEVC 8-bit 4:2:0 with even dimensions (VP9, AV1, 10-bit, odd sizes): those are re-encoded to H.264 `yuv420p` because Instagram rejects them, and the API reports whether it did `copy` or `transcode`.
- No mobile app and no browser extension: one web UI.
- No direct import from Instagram: you download the video and upload it.

## Privacy

- Everything runs on your machine: Demucs and ffmpeg locally, and there is no server of ours.
- Files are deleted after each job (15 minutes, or after the download plus 2 minutes).
- No analytics, no tracking, no tracking cookies. The only cookie is the one for the passphrase, and it lasts 30 days.
- One clear exception: if you set `SEPARATOR=replicate` or `huggingface`, the extracted audio is sent to that service and you need its token. That path is implemented in `backend/app/separators/remote_sep.py` but was not exercised here.
- There is no job history: state lives in memory, and files sit in a temp directory that gets swept.

<details>
<summary><b>Technical notes (English)</b></summary>

# صوت صافي · VoiceOnly

Strip the background music from a downloaded Instagram Reel or Story and keep only
the human voice, with the picture left bit-identical. Built as a personal,
single-user tool: one link, one passphrase, no accounts.

Two working front ends share one pipeline:

| | what it is | how you open it |
| --- | --- | --- |
| **Gradio Space** | the recommended deploy: `space/` uploads to Hugging Face, runs Demucs on free ZeroGPU | a Space URL, e.g. `https://huggingface.co/spaces/<you>/voiceonly` |
| **Full-stack app** | `frontend/` (React + Vite) and `backend/` (FastAPI): the polished UI, a job queue, real progress, side-by-side comparison players | `docker compose up`, then `http://localhost:8000/?k=<passphrase>` |

Both call the same three steps: extract the audio, isolate the voice, put the voice
back under the original video stream.

## How it works

```
upload ─► ffprobe (validate: real video? has audio? length?)
       ─► ffmpeg  -map 0:a:0 -ac 2 -ar 44100 -c:a pcm_s16le     (audio only)
       ─► demucs --two-stems=vocals -n htdemucs                  (voice only)
       ─► ffmpeg  highpass/EQ/compressor/loudnorm                (optional polish)
       ─► ffmpeg  -map 0:v:0 -c:v copy -c:a aac -b:a 192k
                  -movflags +faststart -pix_fmt yuv420p          (rebuild)
```

The video stream is copied, never re-encoded, whenever the source is H.264/HEVC at
8-bit 4:2:0 with even dimensions. VP9, AV1, 10-bit and odd-sized sources are
re-encoded to H.264 `yuv420p`, because Instagram rejects them; the API reports
which happened (`video_mode: copy | transcode`).

## Measured on the machine that built this

Synthetic 15 s clip (720×1280, H.264, AAC), 1 vCPU, 2 GB RAM, CPU only:

| step | time |
| --- | --- |
| ffprobe + validate + extract audio | 0.4 s |
| Demucs htdemucs, `--two-stems=vocals`, shifts=1 | 17.5 s |
| optional polish | 0.4 s |
| remux (`-c:v copy`) | 0.5 s |
| **total per job** | **18.5 s** |

- Throughput: **~1.15 s of wall clock per second of audio** on one core.
- Peak RSS for the Demucs process: **1.46 GB**.
- A 30 s Reel: ~35 s on 1 core, ~20 s on 2 vCPU, a few seconds on any GPU.
- A 60 s Reel: ~70 s on 1 core.

Quality on the same clip (see `docs/evidence/`):

| check | result |
| --- | --- |
| video stream MD5, input vs output | **identical** (`-c:v copy` confirmed) |
| resolution / duration | 720×1280, 15.00 s preserved |
| `moov` before `mdat` (faststart) | yes |
| music band, 30–160 Hz | **−21.0 dB** |
| music band, 6.5–12 kHz | −0.2 dB |
| SI-SDR against the dry voice | **−10.15 dB → +11.53 dB (+21.7 dB)** |
| with "Enhance Voice Clarity" on | SI-SDR +3.27 dB (EQ and compression trade fidelity for phone speakers), bass −15.5 dB |

Reproduce it yourself:

```bash
bash scripts/make_test_clip.sh ./testmedia          # needs gTTS: pip install gTTS
python3 scripts/verify_e2e.py --file testmedia/clip.mp4 \
    --reference testmedia/voice.wav --out testmedia/out
```

## Run it locally

Requirements: Python 3.11, Node 20+, ffmpeg on `PATH`.

```bash
# 1. backend
python -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
pip install --extra-index-url https://download.pytorch.org/whl/cpu \
    -r backend/requirements-separation.txt      # torch + torchaudio + demucs, ~1 GB
cp .env.example .env                            # set APP_PASSWORD here

# 2. frontend
cd frontend && npm install && npm run build && cd ..

# 3. run (serves the built UI and the API on one port)
cd backend && TEMP_DIR=../data/jobs python -m uvicorn app.main:app --port 8000
```

Open `http://localhost:8000/?k=<APP_PASSWORD>`. Without `APP_PASSWORD` the app is
open, which is fine only on a machine nobody else can reach.

For UI work: `cd frontend && npm run dev` (Vite on :5173, proxies `/api` to :8000).

## Deploy free: Hugging Face Space with ZeroGPU

This is the cheapest route that actually runs the model, and it needs no card.

1. Create a Hugging Face account (free) and stay on the free tier.
2. **New Space** → name it `voiceonly` → **SDK: Gradio** → **Hardware: ZeroGPU
   (free)** → **Visibility: Private** (recommended: it is your tool, not a product).
3. Upload the five files in `space/`: `app.py`, `demucs_runner.py`,
   `requirements.txt`, `packages.txt`, `README.md`.
4. The Space builds itself (2–4 minutes: apt installs ffmpeg, pip installs Demucs,
   torch is already in the ZeroGPU image). Open it and upload a video.

Or from the command line:

```bash
pip install -U huggingface_hub
hf auth login                       # your token, write access
hf upload <your-username>/voiceonly space/ . --repo-type=space
```

What you get and what it costs:

- **Cost: 0.** ZeroGPU is free on personal accounts (up to 2 Gradio Spaces), and
  CPU Basic hardware has no hourly charge.
- **Speed on ZeroGPU:** a 30 s Reel is roughly 4–10 s of GPU time. The decorated
  function asks for 180 s of GPU; unused time is not billed to you because there is
  no bill.
- **Limits you will hit:** the Space sleeps after ~48 h idle and takes ~30 s to
  wake; there is a daily ZeroGPU-second quota (when it runs out, `app.py` falls back
  to CPU automatically instead of failing); 100 MB / 180 s per video; one job at a
  time with a queue of 4.
- **Privacy:** a private Space is visible only to you and whoever you invite. Keep
  it private rather than relying on a passphrase.

## Deploy on a VPS instead (upgrade path)

The same repo, unchanged, on any 2 vCPU / 4 GB box:

```bash
git clone <your repo> && cd voiceonly
cp .env.example .env      # set APP_PASSWORD
docker compose up -d --build
```

- **Cost:** Hetzner CX22 (2 vCPU, 4 GB, 40 GB) is about **€3.79/month**, which is
  the cheapest tier that comfortably holds htdemucs (1.5 GB) plus ffmpeg. A 2 GB
  box works with `WORKERS=1` but has no headroom.
- Add Caddy or nginx in front for TLS, and expose only ports 80/443.
- `docker-compose.yml` caps the container at 2 GB and 2 CPUs on purpose: a second
  concurrent htdemucs run is what kills small servers. Raise `WORKERS` only after
  raising the memory limit.

The Gradio Space and the VPS run the same code paths; `space/app.py` is a thin
front end over the same four ffmpeg/demucs steps.

## Hosted separation API (no server at all)

Set `SEPARATOR=replicate` (with `REPLICATE_API_TOKEN` and `REPLICATE_MODEL_VERSION`)
or `SEPARATOR=huggingface` (with `HF_TOKEN`), and the backend sends the extracted
audio to that API instead of running Demucs locally. This path is implemented in
`backend/app/separators/remote_sep.py` but **was not exercised** here, because it
needs a token. Budget: Replicate bills the GPU by the second, and an Nvidia T4 is
$0.000225/s ($0.81/hr) on their published price list, so a 30 s Reel that takes
~5 s of GPU time costs a fraction of a cent. ffmpeg still runs locally, so you
still need a small machine to host the app.

## API

| method | path | what it does |
| --- | --- | --- |
| `POST` | `/api/process?filename=&enhance=` | raw body upload (streamed, capped), returns `{job_id}` |
| `GET` | `/api/status/{job_id}` | state, progress 0–100, stage, `stages_done`, ETA, result |
| `GET` | `/api/media/{job_id}/original` | the upload, for the "before" player (range requests supported) |
| `GET` | `/api/media/{job_id}/clean` | the result, for the "after" player |
| `GET` | `/api/download/{job_id}` | the MP4 as an attachment; starts the short cleanup clock |
| `DELETE` | `/api/job/{job_id}` | cancel a queued or running job and delete its files |
| `GET` | `/api/config` | limits, separator in use, whether a passphrase is required |
| `GET` | `/api/health` | binaries present, separator, queue depth |

Error codes are stable and translated in the UI: `no_audio`, `unsupported_format`,
`too_large`, `duration_too_long`, `queue_full`, `separation_failed`, `timeout`,
`cancelled`, `unauthorized`, `expired`, `internal`.

## Configuration

Every variable is listed with its default in `.env.example`. The ones that matter:
`APP_PASSWORD`, `SEPARATOR`, `DEMUCS_MODEL`, `DEMUCS_SHIFTS`, `MAX_UPLOAD_MB`,
`MAX_DURATION_SECONDS`, `JOB_TTL_SECONDS`, `WORKERS`, `TEMP_DIR`.

## What is in the box

```
backend/            FastAPI service
  app/main.py         routes, passphrase gate, static UI
  app/pipeline.py     probe → extract → separate → polish → remux → report
  app/jobs.py         job store, worker pool (1 heavy job at a time), TTL sweeper
  app/media.py        ffmpeg/ffprobe helpers, validation, band measurement
  app/separators/     demucs | spleeter | replicate | huggingface | dsp
frontend/           React + Vite UI (Arabic RTL default, English toggle)
space/              the Hugging Face Space (Gradio SDK, ZeroGPU)
scripts/            make_test_clip.sh, verify_e2e.py, shots.sh
Dockerfile          one image: ffmpeg + torch + demucs + API + built UI
docker-compose.yml  same, with sane limits for a small box
```

### Notes on the parts that are easy to get wrong

- **`demucs_runner.py`** exists because torchaudio ≥ 2.9 saves through torchcodec,
  which needs shared FFmpeg libraries; containers with a static ffmpeg do not have
  them, so stock Demucs crashes at the very last step after the separation already
  worked. The shim swaps in a scipy WAV writer and then runs Demucs' own CLI, so the
  model, the progress bars and `--two-stems` are untouched.
- **Progress is an estimate during separation.** Demucs' tqdm output arrives in
  bursts, so the backend animates the bar from a measured realtime factor
  (`DEMUCS_RTF`, 1.2 on CPU) and snaps to 100% when the process exits. Stages
  before and after it are exact.
- **The DSP fallback** (`SEPARATOR=dsp`) needs no model at all: a spectral gate that
  subtracts the stationary music floor. It is a real fallback for a 512 MB box, not
  a replacement for Demucs; expect noticeably worse separation on dense mixes.
- **Cleanup:** finished jobs are deleted `JOB_TTL_SECONDS` (default 15 min) after
  they finish, or `DOWNLOAD_GRACE_SECONDS` (default 2 min) after the download
  button is used. Orphaned folders from a restart are swept on boot.

</details>
