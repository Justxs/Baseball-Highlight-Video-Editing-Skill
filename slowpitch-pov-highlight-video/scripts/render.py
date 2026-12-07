"""Previews from the LRF proxies, and the layers the GPU final (final.py) needs.

  python render.py preview EDIT.json            -> out/<name>_preview.mp4 (send this for approval)
  python render.py assets  EDIT.json OUTDIR     -> Card_NN_<slug>.mp4 (3840x2160, animated, read from the 4K
                                                   originals; landscape only) + <name>_Music.wav (-14 LUFS)

Needs colorstats.json (grade.py stats) next to the edit file.
"""
import json, os, re, subprocess, sys, tempfile
from common import load, validate, proxy, clip_name, FPS, short_overlay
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


def short_filter(g, W, H):
    """Vertical Short layout (filter_complex, inputs: [0] footage, [1] title overlay PNG): blurred, dimmed
    full-height background + the 4:5 centre of the frame, 1350/1920 of the height, + header/footer titles."""
    fgh = round(H * 1350 / 1920); top = (H - fgh) // 2
    return (f"[0:v]fps=30000/1001,{g},format=rgb24,split[a][b];"
            f"[a]scale=-2:{H}:flags=bicubic,crop={W}:{H},gblur=sigma={W / 36:.0f},eq=brightness=-0.12:saturation=0.8[bg];"
            f"[b]crop=ih*0.8:ih:(iw-ih*0.8)/2:0,scale={W}:{fgh}:flags=lanczos[fg];"
            f"[bg][fg]overlay=0:{top}[v];[v][1:v]overlay=0:0[o]")


def segment(e, it, out, W, H, final=False):
    """One timeline entry, graded and laid out, exactly it['frames'] frames long."""
    n = it['frames']
    with tempfile.TemporaryDirectory() as td:
        if 'card' in it:
            if e['format'] == 'short':
                raise SystemExit('cards are for landscape videos; Shorts open straight on a play')
            from cards import render_card    # animated card over footage / a photo, dissolves to its neighbours
            render_card(e, e['timeline'].index(it), W, H, out, final)
            return
        src = proxy(e, it['clip']); g = chain(e, clip_name(e, it['clip']))
        if e['format'] == 'short':
            ov = os.path.join(td, 'ov.png'); short_overlay(e, W, H, ov)
            fc = short_filter(g, W, H)
            run(['ffmpeg', '-v', 'error', '-y', '-ss', f"{it['start']:.3f}", '-i', src, '-i', ov, '-filter_complex', fc,
                 '-map', '[o]', '-frames:v', str(n), *x264(out, 20, 'veryfast')])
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
    if e['format'] != 'short':        # Shorts have no cards: only the music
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
