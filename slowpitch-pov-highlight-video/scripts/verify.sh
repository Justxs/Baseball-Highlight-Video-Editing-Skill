#!/usr/bin/env bash
# Check an export on the user's PC:  [REF=preview.mp4] bash verify.sh FILE.mp4 EXPECTED_FRAMES [t1 t2 ...]
# Runs qc.py (codec, size, fps, frame count, A/V length, -14 LUFS, true peak, Short length; one QC line to
# quote in the report) and writes _chk/<file>_sheet.jpg (frames at the given times, 8 per row) next to the
# file. Stage the sheet and compare it with the preview's sheet at the same times. Vertical videos also get
# _chk/<file>_safe.jpg: the same frames with YouTube's Shorts UI shaded red (status bar, the icons in the top
# corners, the right-hand button column, the bottom 22 % with channel / title / sound): text the viewer must
# read does not belong there. Delete _chk/ afterwards.
# With REF=<the approved preview> it also scores each time with SSIM (both scaled to 360 px high):
# >= 0.8 OK (a coarse check for gross errors); lower means a wrong offset, missing grade, wrong crop or a dropped layer: look at that frame.
set -e
F="$1"; EXP="$2"; shift 2
HERE="$(cd "$(dirname "$0")" && pwd)"
D="$(dirname "$F")"; B="$(basename "$F" .mp4)"; mkdir -p "$D/_chk"
PY=python3; command -v python3 >/dev/null && python3 -c '' 2>/dev/null || PY=python
$PY "$HERE/qc.py" "$F" --frames "$EXP" || true
if [ $# -gt 0 ]; then
  i=0; for t in "$@"; do ffmpeg -v error -y -ss "$t" -i "$F" -frames:v 1 -vf "scale=-2:384" "$D/_chk/${B}_$(printf %02d $i).png"; i=$((i+1)); done
  ffmpeg -v error -y -i "$D/_chk/${B}_%02d.png" -vf "tile=8x$(( (i+7)/8 ))" -frames:v 1 "$D/_chk/${B}_sheet.jpg"
  echo "sheet: $D/_chk/${B}_sheet.jpg"
  W=$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0 "$F")
  if [ "${W%,*}" -lt "${W#*,}" ]; then
    Z="drawbox=x=0:y=0:w=iw:h=ih*0.04:color=red@0.35:t=fill,drawbox=x=0:y=ih*0.04:w=iw*0.2:h=ih*0.07:color=red@0.35:t=fill"
    Z="$Z,drawbox=x=iw*0.7:y=ih*0.04:w=iw*0.3:h=ih*0.07:color=red@0.35:t=fill,drawbox=x=0:y=ih*0.78:w=iw:h=ih*0.22:color=red@0.35:t=fill"
    Z="$Z,drawbox=x=iw*0.85:y=ih*0.11:w=iw*0.15:h=ih*0.67:color=red@0.35:t=fill,drawbox=x=0:y=ih*0.11:w=iw*0.05:h=ih*0.67:color=red@0.2:t=fill"
    ffmpeg -v error -y -i "$D/_chk/${B}_%02d.png" -vf "$Z,tile=8x$(( (i+7)/8 ))" -frames:v 1 "$D/_chk/${B}_safe.jpg"
    echo "safe zones: $D/_chk/${B}_safe.jpg"
  fi
  rm -f "$D/_chk/${B}_"[0-9]*.png
  if [ -n "${REF:-}" ]; then
    low=0
    for t in "$@"; do
      v=$(ffmpeg -hide_banner -nostats -ss "$t" -i "$F" -ss "$t" -i "$REF" -frames:v 1 \
          -lavfi "[0:v]scale=-2:360,setsar=1,format=yuv420p[a];[1:v]scale=-2:360,setsar=1,format=yuv420p[b];[a][b]scale2ref[a2][b2];[a2][b2]ssim" \
          -f null - 2>&1 | sed -n 's/.*All:\([0-9.]*\).*/\1/p' | tail -1)
      ok=$(awk -v v="${v:-0}" 'BEGIN{print (v>=0.8)?"OK":"CHECK"}'); [ "$ok" = OK ] || low=$((low+1))
      echo "t=$t SSIM vs preview ${v:-n/a} $ok"
    done
    [ $low = 0 ] && echo "MATCHES PREVIEW" || echo "$low frame(s) differ from the preview: look at them on the sheet"
  fi
fi
