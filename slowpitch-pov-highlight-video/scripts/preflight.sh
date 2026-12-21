#!/usr/bin/env bash
# Run once per cloud shell before anything else:  bash scripts/preflight.sh
# Checks ffmpeg/ffprobe and the Python modules, installs what is missing (numpy, scipy, Pillow, OpenCV, earshot), and fetches the OFL fonts
# (Anton, Poppins Regular + Medium) into assets/fonts/ if they are not there yet. Also runs in Git Bash on the PC
# (Windows: ffmpeg from `winget install Gyan.FFmpeg`, python = `python`, set PYTHONUTF8=1).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"; FD="$HERE/../assets/fonts"; ok=1
PY=python3; command -v python3 >/dev/null && python3 -c '' 2>/dev/null || PY=python
for b in ffmpeg ffprobe $PY; do command -v $b >/dev/null || { echo "MISSING: $b"; ok=0; }; done
${PY:-python3} -c "import numpy, scipy, PIL" 2>/dev/null || { echo "installing numpy scipy pillow"; ${PY:-python3} -m pip install -q numpy scipy pillow || ok=0; }
${PY:-python3} -c "import cv2" 2>/dev/null || { echo "installing opencv (steady.py)"; ${PY:-python3} -m pip install -q opencv-python-headless \
  || echo "NOTE: OpenCV did not install: plays marked \"stabilise\" will be refused"; }
# earshot (transition stingers, sfx.py): base install only, no model and no network when it runs (~350 MB with numba).
# The listening models for listen.py (1.1 GB) are NOT fetched here: ask the user, then `earshot doctor --fetch`.
${PY:-python3} -c "import earshot" 2>/dev/null || { echo "installing earshot (sound effects)"; \
  ${PY:-python3} -m pip install -q "earshot @ git+https://github.com/Leonxlnx/earshot@v1.0.0" \
  || echo "NOTE: earshot did not install: edit files with \"sfx\" will be refused (remove the key, or install it)"; }
mkdir -p "$FD"
GF=https://raw.githubusercontent.com/google/fonts/main/ofl
fetch() { [ -s "$FD/$1" ] || curl -fsSL -o "$FD/$1" "$GF/$2" || curl -fsSL -o "$FD/$1" "https://github.com/google/fonts/raw/main/ofl/$2" \
          || { rm -f "$FD/$1"; echo "could not download $1 (upload the font to assets/fonts/)"; ok=0; }; }
fetch 'Anton-Regular.ttf' 'anton/Anton-Regular.ttf'
fetch 'Poppins-Medium.ttf' 'poppins/Poppins-Medium.ttf'
fetch 'Poppins-Regular.ttf' 'poppins/Poppins-Regular.ttf'
${PY:-python3} -c "
from PIL import ImageFont; import sys; sys.path.insert(0,'$HERE'); from common import font
font('anton', 40); font('poppins', 40); font('poppins-medium', 40); print('fonts OK')" || ok=0
[ $ok = 1 ] && echo "PREFLIGHT OK" || { echo "PREFLIGHT FAILED"; exit 1; }
