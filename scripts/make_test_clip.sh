#!/usr/bin/env bash
# Builds a synthetic 15s "Reel": a spoken Arabic sentence over a music bed.
# 720x1280 @ 30fps, H.264 yuv420p + AAC, exactly the shape of an Instagram Story.
#
# Outputs into $OUT (default ./testmedia):
#   clip.mp4    the input the app receives
#   voice.wav   the dry speech, kept as ground truth for SI-SDR scoring
#   music.wav   the music bed alone, for band-energy scoring
set -euo pipefail

OUT="${1:-./testmedia}"
mkdir -p "$OUT"
DUR=15

python3 - "$OUT" <<'PY'
import sys, pathlib
out = pathlib.Path(sys.argv[1])
try:
    from gtts import gTTS
except ImportError:
    sys.exit("gTTS is not installed: pip install gTTS")
text = "في مدينتي، تحت المطر، يكتب الشعراء أسماءهم على جدران الصمت."
gTTS(text=text, lang="ar").save(str(out / "speech.mp3"))
print("speech.mp3 written")
PY

# --- dry voice, padded to the clip length -------------------------------
ffmpeg -v error -y -i "$OUT/speech.mp3" \
  -af "apad=whole_dur=${DUR},atrim=0:${DUR},volume=1.0" \
  -ar 44100 -ac 2 -c:a pcm_s16le "$OUT/voice.wav"

# --- music bed: 82 Hz bass with a 2 Hz pulse, a three-note pad, soft hats
ffmpeg -v error -y \
  -f lavfi -i "aevalsrc='0.42*sin(2*PI*82.41*t)*(0.55+0.45*sin(2*PI*2*t)):s=44100:d=${DUR}" \
  -f lavfi -i "aevalsrc='0.16*sin(2*PI*220*t)+0.13*sin(2*PI*277.18*t)+0.12*sin(2*PI*329.63*t)':s=44100:d=${DUR}" \
  -f lavfi -i "anoisesrc=color=pink:amplitude=0.06:d=${DUR}:r=44100" \
  -filter_complex "[2:a]highpass=f=6500,tremolo=f=4:d=0.7[hats];[0:a][1:a][hats]amix=inputs=3:normalize=0:duration=longest,volume=0.85" \
  -ar 44100 -ac 2 -c:a pcm_s16le "$OUT/music.wav"

# --- mix voice + music into the clip audio ------------------------------
ffmpeg -v error -y -i "$OUT/voice.wav" -i "$OUT/music.wav" \
  -filter_complex "[0:a][1:a]amix=inputs=2:normalize=0:duration=shortest[a]" \
  -map "[a]" -ar 44100 -ac 2 -c:a pcm_s16le "$OUT/mix.wav"

# --- vertical video with a slow gradient, then mux ----------------------
ffmpeg -v error -y \
  -f lavfi -i "gradients=s=720x1280:c0=0x0d1b2a:c1=0x123c33:c2=0x0a0f14:x0=0:y0=0:x1=720:y1=1280:d=${DUR}:r=30:speed=0.02" \
  -i "$OUT/mix.wav" \
  -map 0:v -map 1:a -c:v libx264 -preset veryfast -crf 20 -pix_fmt yuv420p -r 30 \
  -c:a aac -b:a 192k -ar 44100 -shortest -movflags +faststart "$OUT/clip.mp4"

echo "--- built ---"
ffprobe -v error -show_entries stream=codec_name,width,height,pix_fmt,r_frame_rate,channels,sample_rate \
  -show_entries format=duration,size -of default=nw=1 "$OUT/clip.mp4"
