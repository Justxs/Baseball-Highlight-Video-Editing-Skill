"""Render the FINAL video with ffmpeg on the GPU, straight from the 4K originals.

  python final.py EDIT.json OUT.mp4 [--originals DIR] [--assets DIR] [--jobs 2]

Same timeline, beat plan, grade and cards as the approved preview (render.py preview), at full resolution:
  plays  -> NVDEC decode of the 10-bit HEVC original, speed pieces (slow motion keeps all 59.94 fps frames),
            29.97 fps, the clip's grade chain (grade.py), crop / zoom, labels; Shorts get the same vertical
            layout, text hook and titles as the preview (render.play_graph builds both)
  cards  -> the animated Card_NN_*.mp4 layers from `render.py assets` (landscape only)
  music  -> <name>_Music.wav from `render.py assets` (-14 LUFS, stingers from sfx.py mixed in), AAC 320 kbps
  video  -> HEVC Main10 NVENC, VBR 70/100 Mbps (4K 3840x2160) or 50/80 Mbps (Shorts 1440x2560)
Segments are encoded in parallel (--jobs) and joined with the concat demuxer (stream copy), so every cut
lands on its frame. Plays marked "stabilise" are measured first (vidstabdetect at proxy width, a few
seconds per play, before the encodes start) and smoothed on the CPU inside the same encode (vid.stab works in
8 bit, so those plays lose the 10-bit headroom; ~13 fps at 4K). The finished file is checked by qc.py (codec,
size, fps, frames, A/V length, -14 LUFS / true peak); a loudness miss is fixed by re-normalising the audio,
video stream-copied.
"""
import argparse, concurrent.futures as cf, os, re, subprocess, sys, tempfile, time
from common import load, validate, clip_name, short_overlay, stab_opts

ap = argparse.ArgumentParser(); ap.add_argument('edit'); ap.add_argument('out')
ap.add_argument('--originals', help='folder of the 4K _D.MP4 originals (default: edit originals_dir)')
ap.add_argument('--assets', help='folder with Card_NN_*.mp4 and <name>_Music.wav (default: <edit dir>/assets)')
ap.add_argument('--jobs', type=int, default=2)
a = ap.parse_args()
e = load(a.edit)
errs = validate(e)
if errs:
    sys.exit('edit file problems:\n  ' + '\n  '.join(errs))
from grade import chain
short = e['format'] == 'short'
W, H = (1440, 2560) if short else (3840, 2160)
orig_dir = a.originals or e.get('originals_dir') or e['footage_dir']
assets = a.assets or os.path.join(e['_dir'], 'assets')
BR = ('50M', '80M', '110M') if short else ('70M', '100M', '140M')
ENC = ['-c:v', 'hevc_nvenc', '-preset', 'p5', '-profile:v', 'main10', '-rc', 'vbr', '-b:v', BR[0], '-maxrate', BR[1],
       '-bufsize', BR[2], '-g', '60', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-an']


def slug(s):
    return re.sub(r'[^A-Za-z0-9]+', '_', s).strip('_')


def original(clip):
    name = clip_name(e, clip) + '.MP4'
    p = os.path.abspath(os.path.join(orig_dir, name))
    if not os.path.exists(p):
        sys.exit(f'missing original {p}')
    return p


td = tempfile.mkdtemp(prefix='final_', dir=os.path.dirname(os.path.abspath(a.out)))
for i, it in enumerate(e['timeline']):
    os.makedirs(os.path.join(td, f'txt{i:03d}'), exist_ok=True)
ov = None
if short:
    ov = os.path.join(td, 'titles.png'); short_overlay(e, W, H, ov)
jobs = []; k = 0
for i, it in enumerate(e['timeline']):
    if 'card' in it:
        k += 1
        src = os.path.join(assets, f"Card_{k:02d}_{slug(it['card'].get('title', 'card'))}.mp4")
        if not os.path.exists(src):
            sys.exit(f'missing card layer {src}: run render.py assets first')
        cmd = ['-i', os.path.abspath(src), '-vf', 'format=p010le']
    else:
        from render import play_graph, overlay_inputs, size, stab_detect
        src = original(it['clip']); nin = 2 if short else 1; wh = size(src)
        ins = ['-hwaccel', 'cuda', '-ss', f"{it['start']:.3f}", '-i', src]
        stab = stab_detect(it, ins, wh, os.path.join(td, f'txt{i:03d}')) if stab_opts(it) else None
        fc, _ = play_graph(e, it, chain(e, clip_name(e, it['clip'])), W, H, nin, wh, stab)
        cmd = [*ins, *(['-i', ov] if short else []),
               *overlay_inputs(e, it, W, H, os.path.join(td, f'txt{i:03d}')),
               '-filter_complex', fc + ';[f]format=p010le[p]', '-map', '[p]']
    jobs.append((i, it['frames'], cmd))

t0 = time.time()


def run(job):
    i, n, cmd = job
    out = os.path.join(td, f'{i:03d}.mp4'); cwd = os.path.join(td, f'txt{i:03d}')   # the play's stab.trf lives here
    subprocess.run(['ffmpeg', '-v', 'error', '-y', *cmd, '-frames:v', str(n), *ENC, out], check=True, cwd=cwd)
    got = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-count_packets', '-show_entries',
                          'stream=nb_read_packets', '-of', 'csv=p=0', out], capture_output=True, text=True).stdout.strip()
    if int(got) != n:
        raise SystemExit(f'segment {i}: {got} frames, expected {n} (source too short?)')
    return out


with cf.ThreadPoolExecutor(a.jobs) as ex:
    parts = []
    for j, p in enumerate(ex.map(run, jobs)):
        parts.append(p); print(f'segment {j + 1}/{len(jobs)} done, {time.time() - t0:.0f} s', flush=True)
lst = os.path.join(td, 'list.txt')
open(lst, 'w').writelines(f"file '{p}'\n" for p in parts)
wav = os.path.join(assets, f"{e['name']}_Music.wav")
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', lst, '-i', wav, '-map', '0:v', '-map', '1:a',
                '-c:v', 'copy', '-tag:v', 'hvc1', '-c:a', 'aac', '-b:a', '320k', '-ar', '48000', '-movflags', '+faststart', a.out],
               check=True)
import shutil
shutil.rmtree(td, ignore_errors=True)
print(a.out, f"{e['total_frames']} frames, {e['duration']:.2f} s, {time.time() - t0:.0f} s total")
import qc                                    # output check: specs, frames, loudness (re-normalises the audio if off)
sys.exit(0 if qc.check(a.out, e, kind='final', fix=True) else 1)
