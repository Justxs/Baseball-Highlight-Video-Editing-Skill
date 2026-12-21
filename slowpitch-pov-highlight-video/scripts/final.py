"""Render the FINAL video with ffmpeg on the GPU, straight from the 4K originals.

  python final.py EDIT.json OUT.mp4 [--originals DIR] [--assets DIR] [--jobs 2]

Same timeline, beat plan, grade and cards as the approved preview (render.py preview), at full resolution:
  plays  -> NVDEC decode of the 10-bit HEVC original, speed pieces (slow motion keeps all 59.94 fps frames),
            59.94 fps (or 29.97 with "fps": 30 in the edit), the clip's grade chain (grade.py), crop / zoom,
            labels; Shorts get the same vertical layout, text hook and titles as the preview (render.play_graph)
  cards  -> the animated Card_NN_*.mp4 layers from `render.py assets` (landscape only)
  music  -> <name>_Music.wav from `render.py assets` (-14 LUFS, stingers from sfx.py mixed in), AAC 320 kbps
  video  -> HEVC Main10 NVENC, VBR 95/140 Mbps (4K 3840x2160) or 70/110 Mbps (Shorts 1440x2560);
            at 30 fps 70/100 and 50/80
Segments are encoded in parallel (--jobs) and joined with the concat demuxer (stream copy), so every cut
lands on its frame. Plays marked "stabilise" are redrawn on the CPU along the path the preview used (steady.py, 10 bit)
and piped into the same encode, so they render slower than the rest. The finished file is checked by qc.py (codec,
size, fps, frames, A/V length, -14 LUFS / true peak); a loudness miss is fixed by re-normalising the audio,
video stream-copied.
"""
import argparse, atexit, concurrent.futures as cf, os, re, shutil, subprocess, sys, tempfile, time
import steady
from common import RATES, load, validate, clip_name, short_overlay, original as find_original

ap = argparse.ArgumentParser(); ap.add_argument('edit'); ap.add_argument('out')
ap.add_argument('--originals', help='folder of the 4K _D.MP4 originals (default: edit originals_dir)')
ap.add_argument('--assets', help='folder with Card_NN_*.mp4 and <name>_Music.wav (default: <edit dir>/assets)')
ap.add_argument('--jobs', type=int, default=2)
a = ap.parse_args()
e = load(a.edit, final=True)
errs = validate(e)
if errs:
    sys.exit('edit file problems:\n  ' + '\n  '.join(errs))
from grade import chain
short = e['format'] == 'short'
W, H = (1440, 2560) if short else (3840, 2160)
if a.originals:
    e['originals_dir'] = a.originals
assets = a.assets or os.path.join(e['_dir'], 'assets')
hi = e['_rate'] == RATES[60]
BR = {(True, True): ('70M', '110M', '160M'), (True, False): ('50M', '80M', '110M'),            # (short, 60 fps)
      (False, True): ('95M', '140M', '200M'), (False, False): ('70M', '100M', '140M')}[(short, hi)]
ENC = ['-c:v', 'hevc_nvenc', '-preset', 'p5', '-profile:v', 'main10', '-rc', 'vbr', '-b:v', BR[0], '-maxrate', BR[1],
       '-bufsize', BR[2], '-g', '120' if hi else '60', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-an']


def slug(s):
    return re.sub(r'[^A-Za-z0-9]+', '_', s).strip('_')


def original(clip):
    try:
        return os.path.abspath(find_original(e, clip))
    except FileNotFoundError as ex:
        sys.exit(str(ex))


def rate_of(src):
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=r_frame_rate',
                        '-of', 'csv=p=0', src], capture_output=True, text=True, check=True).stdout.strip().strip(',')
    return r


def fps_of(src):
    n, d = rate_of(src).split('/')
    return int(n) / int(d)


out_dir = os.path.dirname(os.path.abspath(a.out))
need = 2 * e['duration'] * int(BR[0][:-1]) * 1e6 / 8          # the segments and the joined file exist side by side
free = shutil.disk_usage(out_dir).free
if free < need * 1.1:
    sys.exit(f'not enough space in {out_dir}: about {need * 1.1 / 2**30:.1f} GB needed while rendering, {free / 2**30:.1f} GB free')
slow = sorted({it['clip'] for it in e['timeline'] if 'clip' in it and fps_of(original(it['clip'])) < e['_fps'] - 1})
if slow:
    print(f"WARN  filmed below {e['_fps']:.2f} fps, so frames repeat: {', '.join(slow)}")
td = tempfile.mkdtemp(prefix='final_', dir=out_dir)
atexit.register(shutil.rmtree, td, ignore_errors=True)       # also after a failed or stopped render: C: is small
for i, it in enumerate(e['timeline']):
    os.makedirs(os.path.join(td, f'txt{i:03d}'), exist_ok=True)
ov = None
if short:
    ov = os.path.join(td, 'titles.png'); short_overlay(e, W, H, ov)
steady.ensure(e)                                             # normally done by the preview already
jobs = []; feeds = {}; k = 0
for i, it in enumerate(e['timeline']):
    if 'card' in it:
        k += 1
        src = os.path.join(assets, f"Card_{k:02d}_{slug(it['card'].get('title', 'card'))}.mp4")
        if not os.path.exists(src):
            sys.exit(f'missing card layer {src}: run render.py assets first')
        if rate_of(src) != e['_rate']:
            sys.exit(f'{src} is {rate_of(src)} fps, the final {e["_rate"]}: run render.py assets again')
        cmd = ['-i', os.path.abspath(src), '-vf', 'format=p010le']
    else:
        from render import play_graph, overlay_inputs, size
        src = original(it['clip']); nin = 2 if short else 1; wh = size(src)
        path = steady.path_of(e, it)
        fc, _ = play_graph(e, it, chain(e, clip_name(e, it['clip'])), W, H, nin, wh, steady.TAGS if path else None)
        cmd = [*(['-i', ov] if short else []),
               *overlay_inputs(e, it, W, H, os.path.join(td, f'txt{i:03d}')),
               '-filter_complex', fc + ';[f]format=p010le[p]', '-map', '[p]']
        if path:
            feeds[i] = (path, src, it['start'])                # its first input comes from steady.py
        else:
            cmd = ['-hwaccel', 'cuda', '-ss', f"{it['start']:.3f}", '-i', src, *cmd]
    jobs.append((i, it['frames'], cmd))

t0 = time.time()


def run(job):
    i, n, cmd = job
    out = os.path.join(td, f'{i:03d}.mp4'); cmd = [*cmd, '-frames:v', str(n), *ENC, out]
    if i in feeds:
        steady.run(*feeds[i], cmd, deep=True)
    else:
        subprocess.run(['ffmpeg', '-v', 'error', '-y', *cmd], check=True)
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
with open(lst, 'w', encoding='utf-8') as f:
    f.writelines(f"file '{p}'\n" for p in parts)
wav = os.path.join(assets, f"{e['name']}_Music.wav")
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', lst, '-i', wav, '-map', '0:v', '-map', '1:a',
                '-c:v', 'copy', '-tag:v', 'hvc1', '-c:a', 'aac', '-b:a', '320k', '-ar', '48000', '-movflags', '+faststart', a.out],
               check=True)
print(a.out, f"{e['total_frames']} frames, {e['duration']:.2f} s, {time.time() - t0:.0f} s total")
import qc                                    # output check: specs, frames, loudness (re-normalises the audio if off)
sys.exit(0 if qc.check(a.out, e, kind='final', fix=True) else 1)
