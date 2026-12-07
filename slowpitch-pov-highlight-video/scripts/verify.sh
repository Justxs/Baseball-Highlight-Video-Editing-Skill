#!/usr/bin/env bash
# Check an export on the user's PC:  [REF=preview.mp4] bash verify.sh FILE.mp4 EXPECTED_FRAMES [t1 t2 ...]
# Prints codec/size/fps/frames/duration/bitrate, integrated loudness and true peak, and writes
# _chk/<file>_sheet.jpg (frames at the given times, 8 per row) next to the file. Stage the sheet and
# compare it with the preview's sheet at the same times. Delete _chk/ afterwards.
# With REF=<the approved preview> it also scores each time with SSIM (both scaled to 360 px high):
# >= 0.8 OK (a coarse check for gross errors); lower means a wrong offset, missing grade, wrong crop or a dropped layer: look at that frame.
set -e
F="$1"; EXP="$2"; shift 2
D="$(dirname "$F")"; B="$(basename "$F" .mp4)"; mkdir -p "$D/_chk"
ffprobe -v error -show_entries stream=codec_name,profile,width,height,r_frame_rate,nb_frames,bit_rate -show_entries format=duration,bit_rate -of default=nw=1 "$F"
N=$(ffprobe -v error -select_streams v:0 -show_entries stream=nb_frames -of csv=p=0 "$F")
[ "$N" = "$EXP" ] && echo "FRAMES OK ($N)" || echo "FRAMES MISMATCH: got $N, expected $EXP"
ffmpeg -hide_banner -nostats -i "$F" -map 0:a -af ebur128=peak=true -f null - 2>&1 | grep -A16 Summary | grep -E "I:|Peak:"
if [ $# -gt 0 ]; then
  i=0; for t in "$@"; do ffmpeg -v error -y -ss "$t" -i "$F" -frames:v 1 -vf "scale=-2:384" "$D/_chk/${B}_$(printf %02d $i).png"; i=$((i+1)); done
  ffmpeg -v error -y -i "$D/_chk/${B}_%02d.png" -vf "tile=8x$(( (i+7)/8 ))" -frames:v 1 "$D/_chk/${B}_sheet.jpg"
  rm -f "$D/_chk/${B}_"[0-9]*.png; echo "sheet: $D/_chk/${B}_sheet.jpg"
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
