#!/bin/bash
# Screenshots of a running instance at phone and desktop widths, in both languages.
#   BASE=https://host KEY=passphrase RESOLVE_IP=1.2.3.4 bash scripts/shots.sh
set -u
BASE="${BASE:-http://127.0.0.1:8000}"
KEY="${KEY:-}"
RESOLVE_IP="${RESOLVE_IP:-}"
OUT="${OUT:-/downloads/shots}"
mkdir -p "$OUT"
suffix=""
if [ -n "$KEY" ]; then suffix="&k=$KEY"; fi
rules=""
if [ -n "$RESOLVE_IP" ]; then
  host=$(echo "$BASE" | sed -e 's|https://||' -e 's|/.*||')
  rules="--host-resolver-rules=MAP $host $RESOLVE_IP"
fi

shoot() {
  lang=$1
  w=$2
  h=$3
  google-chrome --headless=new --disable-gpu --no-sandbox --hide-scrollbars \
    --force-device-scale-factor=1 --window-size="$w","$h" --virtual-time-budget=7000 \
    $rules --screenshot="$OUT/$lang-$w.png" "$BASE/?lang=$lang$suffix" >/dev/null 2>&1
  echo "$lang-$w $(stat -c%s "$OUT/$lang-$w.png" 2>/dev/null) bytes"
}
shoot ar 390 900
shoot en 390 900
shoot ar 1440 1000
shoot en 1440 1000
md5sum "$OUT"/*.png
