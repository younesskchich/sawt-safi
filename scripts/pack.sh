#!/bin/bash
set -e
cd /workspace/voiceonly
find . -name '__pycache__' -type d -exec rm -rf {} + 2>/dev/null || true
cd /workspace
rm -f /downloads/voiceonly.zip
zip -qr /downloads/voiceonly.zip voiceonly \
  -x 'voiceonly/frontend/node_modules/*' \
  -x 'voiceonly/frontend/dist/*' \
  -x 'voiceonly/testmedia/*.wav' \
  -x 'voiceonly/testmedia/speech.mp3' \
  -x 'voiceonly/testmedia/out*/*.mp4'
ls -la /downloads/voiceonly.zip
unzip -l /downloads/voiceonly.zip | tail -3
