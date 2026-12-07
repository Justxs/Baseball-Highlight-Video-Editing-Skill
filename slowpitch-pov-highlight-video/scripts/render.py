"""Render previews from the LRF proxies, and the helper layers FilmCraft needs for the final.

  python3 render.py preview EDIT.json            -> out/<name>_preview.mp4 (send this for approval)
  python3 render.py assets  EDIT.json OUTDIR     -> layers for FilmCraft, all exactly timeline-length:
        landscape: Card_NN_<slug>.mp4 (3840x2160) for each card + <name>_Music.wav
        short:     <name>_BG.mp4 (1440x2560 blurred background + titles) + <name>_Music.wav

Needs colorstats.json (grade.py stats) next to the edit file.
"""
import json, os, re, subprocess, sys, tempfile
from common import load, validate, proxy, clip_name, FPS, short_overlay, card_image
from grade import chain


def run(cmd):
    subprocess.run(cmd, check=True)


def x264(out, crf, preset='veryfast'):
    return ['-c:v', 'libx264', '-preset', preset, '-crf', str(crf), '-pix_fmt', 'yuv420p', '-color_primaries', 'bt709',
            '-color_trc', 'bt709', '-colorspace', 'bt709', '-an', out]


def music(e, out, codec):
    """Music excerpt for the whole timeline: from music.start, 1.5 s fade-out, two-pass -14 LUFS."""
    m = e['music']; src = os.path.join(e['_dir'], m['wav']); d = e['duration']
    pre = f"atrim={m.get('start', 0)}:{m.get('start', 0) + d},asetpts=PTS-STARTPTS,afade=t=out:st={d - 1.5}:d=1.5"
    r = subprocess.run(['ffmpeg', '-hide_banner', '-i', src, '-af', pre + ',loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json',
                        '-f', 'null', '-'], capture_output=True, text=True).stderr
    j = json.loads(r[r.rindex('{'):r.rindex('}') + 1])
    af = (pre + f",loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}"
          f":measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true")
    run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-af', af, '-ar', '48000', *codec, out])


def segment(e, it, out, W, H, final=False):
    """One timeline entry, graded and laid out, exactly it['frames'] frames long."""
    n = it['frames']
    with tempfile.TemporaryDirectory() as td:
        if 'card' in it:
            if e['format'] == 'short':
                raise SystemExit('cards are for landscape videos; Shorts open straight on a play')
            png = os.path.join(td, 'card.png'); card_image(e, it['card'], W, H, png)
            run(['ffmpeg', '-v', 'error', '-y', '-loop', '1', '-framerate', '30000/1001', '-i', png, '-frames:v', str(n),
                 *x264(out, 12 if final else 20, 'medium' if final else 'veryfast')])
            return
        src = proxy(e, it['clip']); g = chain(e, clip_name(e, it['clip']))
        if e['format'] == 'short':
            ov = os.path.join(td, 'ov.png'); short_overlay(e, W, H, ov)
            fgh = round(H * 1350 / 1920); top = (H - fgh) // 2
            if final:   # background + titles only; FilmCraft puts the 4K play on top
                fc = (f"[0:v]fps=30000/1001,{g},scale=-2:{H}:flags=bicubic,crop={W}:{H},gblur=sigma={W / 36:.0f},"
                      f"eq=brightness=-0.12:saturation=0.8[bg];[bg][1:v]overlay=0:0,format=yuv420p[o]")
            else:
                fc = (f"[0:v]fps=30000/1001,{g},format=rgb24,split[a][b];"
                      f"[a]scale=-2:{H}:flags=bicubic,crop={W}:{H},gblur=sigma={W / 36:.0f},eq=brightness=-0.12:saturation=0.8[bg];"
                      f"[b]crop=ih*0.8:ih:(iw-ih*0.8)/2:0,scale={W}:{fgh}:flags=lanczos[fg];"
                      f"[bg][fg]overlay=0:{top}[v];[v][1:v]overlay=0:0,format=yuv420p[o]")
            run(['ffmpeg', '-v', 'error', '-y', '-ss', f"{it['start']:.3f}", '-i', src, '-i', ov, '-filter_complex', fc,
                 '-map', '[o]', '-frames:v', str(n), *x264(out, 12 if final else 20, 'slow' if final else 'veryfast')])
        else:
            c = it.get('crop', 0.0)   # drop this fraction of the width from the left, keep 16:9
            vf = f"fps=30000/1001,{g}" + (f",crop=iw*{1 - c}:ih*{1 - c}:iw*{c}:ih*{c / 2}" if c else '') + f",scale={W}:{H}"
            run(['ffmpeg', '-v', 'error', '-y', '-ss', f"{it['start']:.3f}", '-i', src, '-vf', vf, '-frames:v', str(n),
                 *x264(out, 20, 'veryfast')])


def slug(s):
    return re.sub(r'[^A-Za-z0-9]+', '_', s).strip('_')


def preview(e):
    W, H = (1080, 1920) if e['format'] == 'short' else (1280, 720)
    od = os.path.join(e['_dir'], 'out'); os.makedirs(od, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        parts = []
        for i, it in enumerate(e['timeline']):
            p = os.path.join(td, f'{i:03d}.mp4'); segment(e, it, p, W, H); parts.append(p)
        open(os.path.join(td, 'l.txt'), 'w').writelines(f"file '{p}'\n" for p in parts)
        wav = os.path.join(td, 'm.wav'); music(e, wav, ['-c:a', 'pcm_s16le'])
        dst = os.path.join(od, f"{e['name']}_preview.mp4")
        run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', os.path.join(td, 'l.txt'), '-i', wav,
             '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart', dst])
    print(dst, '%.2f s' % e['duration'], e['total_frames'], 'frames')


def assets(e, od):
    os.makedirs(od, exist_ok=True); made = []
    if e['format'] == 'short':
        W, H = 1440, 2560
        with tempfile.TemporaryDirectory() as td:
            parts = []
            for i, it in enumerate(e['timeline']):
                p = os.path.join(td, f'{i:03d}.mp4'); segment(e, it, p, W, H, final=True); parts.append(p)
            open(os.path.join(td, 'l.txt'), 'w').writelines(f"file '{p}'\n" for p in parts)
            dst = os.path.join(od, f"{e['name']}_BG.mp4")
            run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', os.path.join(td, 'l.txt'), '-c', 'copy',
                 '-movflags', '+faststart', dst]); made.append(dst)
    else:
        k = 0
        for it in e['timeline']:
            if 'card' in it:
                k += 1; dst = os.path.join(od, f"Card_{k:02d}_{slug(it['card'].get('title', 'card'))}.mp4")
                segment(e, it, dst, 3840, 2160, final=True); it['card']['file'] = os.path.basename(dst); made.append(dst)
    mw = os.path.join(od, f"{e['name']}_Music.wav"); music(e, mw, ['-c:a', 'pcm_s24le']); made.append(mw)
    for p in made:
        print(p, os.path.getsize(p) // 1000000, 'MB')


if __name__ == '__main__':
    e = load(sys.argv[2])
    errs = validate(e)
    if errs:
        raise SystemExit('edit file problems (fix, or run check.py):\n  ' + '\n  '.join(errs))
    preview(e) if sys.argv[1] == 'preview' else assets(e, sys.argv[3])
