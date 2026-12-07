#!/usr/bin/env bash
# Run once per cloud shell before anything else:  bash scripts/preflight.sh
# Checks ffmpeg/ffprobe and the Python modules, installs what is missing, and fetches the two OFL fonts
# (Anton, DM Sans) into assets/fonts/ if they are not there yet.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"; FD="$HERE/../assets/fonts"; ok=1
for b in ffmpeg ffprobe python3; do command -v $b >/dev/null || { echo "MISSING: $b"; ok=0; }; done
python3 -c "import numpy, scipy, PIL" 2>/dev/null || { echo "installing numpy scipy pillow"; pip install -q numpy scipy pillow || ok=0; }
mkdir -p "$FD"
GF=https://raw.githubusercontent.com/google/fonts/main/ofl
fetch() { [ -s "$FD/$1" ] || curl -fsSL -o "$FD/$1" "$GF/$2" || curl -fsSL -o "$FD/$1" "https://github.com/google/fonts/raw/main/ofl/$2" \
          || { rm -f "$FD/$1"; echo "could not download $1 (upload the font to assets/fonts/)"; ok=0; }; }
fetch 'Anton-Regular.ttf' 'anton/Anton-Regular.ttf'
fetch 'DMSans[opsz,wght].ttf' 'dmsans/DMSans%5Bopsz%2Cwght%5D.ttf'
python3 -c "
from PIL import ImageFont; import sys; sys.path.insert(0,'$HERE'); from common import font
font('anton', 40); font('dms', 40); print('fonts OK')" || ok=0
[ $ok = 1 ] && echo "PREFLIGHT OK" || { echo "PREFLIGHT FAILED"; exit 1; }
