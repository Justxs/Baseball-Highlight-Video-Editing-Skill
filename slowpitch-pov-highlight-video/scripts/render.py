"""Previews from the LRF proxies, and the layers the GPU final (final.py) needs.

  python render.py preview EDIT.json            -> out/<name>_preview.mp4 (send this for approval)
  python render.py assets  EDIT.json OUTDIR     -> Card_NN_<slug>.mp4 (3840x2160, animated, read from the 4K
                                                   originals; landscape only) + <name>_Music.wav (-14 LUFS,
                                                   with the same stingers as the preview when "sfx" is on)

Needs colorstats.json (grade.py stats) next to the edit file.
"""
import json, os, re, subprocess, sys, tempfile
from common import (load, validate, proxy, clip_name, FPS, short_overlay, text_overlay, pieces, out_len, HOOK_S, LABEL_S,
                    loudnorm, stab_opts, stab_transform, scale_trf, STAB_DETECT_W, CLASSIC_TOP)
from grade import chain


def run(cmd):
    subprocess.run(cmd, check=True)


def x264(out, crf, preset='veryfast'):
    return ['-c:v', 'libx264', '-preset', preset, '-crf', str(crf), '-pix_fmt', 'yuv420p', '-color_primaries', 'bt709',
            '-color_trc', 'bt709', '-colorspace', 'bt709', '-an', out]


def music(e, out, codec):
    """Music excerpt for the whole timeline: from music.start, 1.5 s fade-out (a looping Short: a 0.08 s
    declick only, so the replay continues the groove), two-pass -14 LUFS."""
    m = e['music']; src = os.path.join(e['_dir'], m['wav']); d = e['duration']
    fo = 0.08 if (e['format'] == 'short' and e.get('loop', True)) else 1.5   # a looping Short cuts on the bar
    fade = f"afade=t=out:st={d - fo}:d={fo}"
    with tempfile.TemporaryDirectory() as td:
        n_sfx = 0
        if e.get('sfx'):          # transition stingers (sfx.py) laid on the excerpt before it is normalised
            import sfx
            mixed = os.path.join(td, 'mix.wav'); n_sfx = sfx.mix(e, src, m.get('start', 0), d, mixed)
            r = loudnorm(mixed, out, ['-ar', '48000', *codec], af=fade)
        else:
            pre = f"atrim={m.get('start', 0)}:{m.get('start', 0) + d},asetpts=PTS-STARTPTS,{fade}"
            r = loudnorm(src, out, ['-ar', '48000', *codec], af=pre)
    print(f"music {os.path.basename(out)}: {r['I']:.1f} LUFS, true peak {r['TP']:.1f} dBTP ({r['mode']})"
          + (f", {n_sfx} stingers" if n_sfx else ''))


def short_filter(g, W, H, src='[0:v]', pre='fps=30000/1001,', layout='classic', cx=0.5):
    """Vertical Short layout (filter_complex; [1:v] = the title overlay PNG) -> [o].
    classic: blurred, dimmed full-height background + the 4:5 centre of the frame, 1350/1920 of the height, its
             top at CLASSIC_TOP (the titles sit above it, the bar below stays clear for YouTube's own text).
    full:    a 9:16 window of the frame at full height, centred at cx (fraction of the width), no bars."""
    if layout == 'full':
        return (f"{src}{pre}{g},crop=ih*9/16:ih:max(0\\,min(iw-ih*9/16\\,iw*{cx:.4f}-ih*9/32)):0,"
                f"scale={W}:{H}:flags=lanczos[v];[v][1:v]overlay=0:0[o]")
    fgh = round(H * 1350 / 1920); top = round(H * CLASSIC_TOP)
    return (f"{src}{pre}{g},format=rgb24,split[a][b];"
            f"[a]scale=-2:{H}:flags=bicubic,crop={W}:{H},gblur=sigma={W / 36:.0f},eq=brightness=-0.12:saturation=0.8[bg];"
            f"[b]crop=ih*0.8:ih:max(0\\,min(iw-ih*0.8\\,iw*{cx:.4f}-ih*0.4)):0,scale={W}:{fgh}:flags=lanczos[fg];"
            f"[bg][fg]overlay=0:{top}[v];[v][1:v]overlay=0:0[o]")


def speed_graph(it):
    """Speed pieces of a play (trim + setpts + concat) from [0:v]. Returns (graph parts, output label)."""
    pc = pieces(it, it['frames'] / FPS); parts = []; cur = '[0:v]'
    if any(abs(f - 1) > 1e-6 for _, _, f in pc):
        k = len(pc); s0 = it['start']
        parts.append('[0:v]split=%d%s' % (k, ''.join(f'[s{i}]' for i in range(k))) if k > 1 else '[0:v]null[s0]')
        for i, (a, b, f) in enumerate(pc):
            end = '' if i == k - 1 else f':end={b - s0:.4f}'
            parts.append(f"[s{i}]trim=start={a - s0:.4f}{end},setpts=(PTS-STARTPTS)/{f:.4f}[q{i}]")
        parts.append(''.join(f'[q{i}]' for i in range(k)) + f'concat=n={k}:v=1:a=0[sp]'); cur = '[sp]'
    return parts, cur


def stab_detect(it, inputs, src_wh, cwd):
    """Pass 1 of stabilising a play: measure the camera's shake on exactly the frames the render will use
    (same seek, speed pieces and 29.97 fps), at proxy width so a 4K play takes seconds, not minutes, write
    <cwd>/stab.trf scaled to the source frame, and work out the zoom full smoothing needs. inputs = the ffmpeg
    input args of the play's source. Returns the transform filter for play_graph(stab=...); ffmpeg must then
    run with cwd as its working folder."""
    o = stab_opts(it); parts, cur = speed_graph(it)
    parts.append(f"{cur}fps=30000/1001,scale={STAB_DETECT_W}:-2,format=yuv420p,"
                 f"vidstabdetect=shakiness={o['shake']}:accuracy=15:stepsize=6:result=stab.trf[d]")
    subprocess.run(['ffmpeg', '-v', 'error', '-y', *inputs, '-filter_complex', ';'.join(parts), '-map', '[d]',
                    '-frames:v', str(it['frames']), '-f', 'null', '-'], check=True, cwd=cwd)
    scale_trf(os.path.join(cwd, 'stab.trf'), src_wh[0] / STAB_DETECT_W)
    # vid.stab works out its edge-hiding zoom when it loads the transforms: one blank frame is enough to read it
    r = subprocess.run(['ffmpeg', '-hide_banner', '-v', 'verbose', '-f', 'lavfi', '-i',
                        f"color=s={src_wh[0]}x{src_wh[1]}:d=0.1", '-vf',
                        f"format=yuv420p,vidstabtransform=input=stab.trf:smoothing={o['smooth']}:optzoom=1",
                        '-frames:v', '1', '-f', 'null', '-'], capture_output=True, text=True, cwd=cwd).stderr
    m = re.search(r'Final zoom: (-?[\d.]+)', r); need = float(m.group(1)) if m else 99.0
    f = stab_transform(it, src_wh, need)
    print(f"stabilise {it['clip']} @{it['start']:.2f}: needs {need:.1f} % zoom" +
          ('' if need <= o['max_zoom'] else f" > max_zoom {o['max_zoom']:g} %: zoom {o['max_zoom']:g} %, shake partly removed"))
    return f


def play_graph(e, it, g, W, H, n_inputs, src_wh, stab=None):
    """filter_complex for one play -> [f]. Input [0:v] = the source seeked to it['start']; for a Short [1:v] =
    the title overlay; inputs from n_inputs on = text overlays (label / hook) as listed by text_layers().
    Order: speed pieces (trim + setpts + concat, so 0.5x from the 59.94 fps originals keeps every frame)
    -> 29.97 fps -> stabilisation (stab = stab_detect()'s filter; ffmpeg's cwd = its folder) -> grade
    -> landscape crop -> zoom (static crop, or a push-in with zoompan) -> layout -> text.
    Returns (graph, layers)."""
    short = e['format'] == 'short'; n = it['frames']
    parts, cur = speed_graph(it)
    vf = "fps=30000/1001," + (stab + ',' if stab else '') + g
    c = it.get('crop', 0.0)
    if c and not short:
        vf += f",crop=iw*{1 - c}:ih*{1 - c}:iw*{c}:ih*{c / 2}"
    z = it.get('zoom')
    if z:
        zx, zy, z0 = z.get('x', 0.5), z.get('y', 0.5), z.get('z', 1.0); z1 = z.get('to', z0)
        sw, sh = src_wh
        if c and not short:
            sw, sh = round(sw * (1 - c)), round(sh * (1 - c))
        if abs(z1 - z0) < 1e-3:
            if z0 > 1.001:
                vf += (f",crop=iw/{z0:.4f}:ih/{z0:.4f}:max(0\\,min(iw-ow\\,iw*{zx:.4f}-ow/2)):"
                       f"max(0\\,min(ih-oh\\,ih*{zy:.4f}-oh/2))")
        else:          # slow push-in (or pull-out) over the whole segment
            if 'over' in z:    # eased move from z to "to": starts "at" s into the segment, takes "over" s
                pr = f"min(1\\,max(0\\,(on/{FPS:.5f}-{z.get('at', 0):.3f})/{z['over']:.3f}))"
                zz = f"{z0:.4f}+({z1 - z0:.4f})*{pr}*{pr}*(3-2*{pr})"
            else:
                zz = f"{z0:.4f}+({z1 - z0:.4f})*min(on/{max(1, n - 1)}\\,1)"
            vf += (f",zoompan=z='{zz}':x='max(0\\,min(iw-iw/zoom\\,iw*{zx:.4f}-iw/zoom/2))':"
                   f"y='max(0\\,min(ih-ih/zoom\\,ih*{zy:.4f}-ih/zoom/2))':d=1:s={sw}x{sh}:fps=30000/1001")
    if short:
        g2 = short_filter(vf, W, H, src=cur, pre='', layout=e.get('layout', 'classic'), cx=it.get('cx', e.get('cx', 0.5)))
        parts.append(g2.replace('[o]', '[t0]'))
    else:
        fl = ':flags=lanczos' if src_wh[0] >= 3000 else ''      # final from 4K: lanczos (as before); preview: bicubic
        parts.append(f"{cur}{vf},scale={W}:{H}{fl}[t0]")
    last = '[t0]'; layers = text_layers(e, it)
    for j, (text, kind, t0, dur) in enumerate(layers):
        idx = n_inputs + j
        # one motion for every label: a short ease-out slide (landscape: from the left, Shorts: up) with the
        # fade in; out is a quicker plain fade (exits faster than entrances). The hook just appears.
        fin = 0.12 if kind == 'hook' else 0.35
        parts.append(f"[{idx}:v]format=rgba,fade=t=in:st={t0:.3f}:d={fin}:alpha=1,"
                     f"fade=t=out:st={t0 + dur - 0.2:.3f}:d=0.2:alpha=1[l{j}]")
        ease = f"pow(1-min(1\\,max(0\\,(t-{t0:.3f})/0.4))\\,3)"
        dx, dy = ('0', '0') if kind == 'hook' else ((f"-{W * 0.025:.1f}*{ease}", '0') if not short else ('0', f"{H * 0.012:.1f}*{ease}"))
        parts.append(f"{last}[l{j}]overlay=x='{dx}':y='{dy}':format=auto[t{j + 1}]"); last = f'[t{j + 1}]'
    parts.append(f"{last}null[f]")
    return ';'.join(parts), layers


def text_layers(e, it):
    """(text, kind, start s, seconds) text overlays of a play: the Shorts hook on the first play, and the
    play's "label" (from label_at s into the segment; default: the start of its slow motion, else 0.4 s)."""
    out = []; tl = e['timeline']; T = e.get('titles', {})
    if e['format'] == 'short' and T.get('hook') and it is next((x for x in tl if 'clip' in x), None):
        out.append((T['hook'], 'hook', 0.0, T.get('hook_s', HOOK_S)))
    if it.get('label'):
        if 'label_at' in it:
            at = it['label_at']
        elif it.get('slowmo'):
            at = out_len(it, it['start'], it['slowmo'][0])
        else:
            at = 0.4
        dur = min(LABEL_S, it['frames'] / FPS - at - 0.05)
        if dur > 0.6:
            out.append((it['label'], 'label', at, dur))
    return out


def overlay_inputs(e, it, W, H, td):
    """ffmpeg input args for a play's text layers (PNGs looped at 29.97 fps)."""
    args = []
    for j, (text, kind, _, _) in enumerate(text_layers(e, it)):
        p = os.path.join(td, f'txt{j}.png'); text_overlay(e, text, kind, W, H, p)
        args += ['-loop', '1', '-framerate', '30000/1001', '-i', p]
    return args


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
        src = os.path.abspath(proxy(e, it['clip'])); g = chain(e, clip_name(e, it['clip']))
        ins = ['-ss', f"{it['start']:.3f}", '-i', src]
        stab = stab_detect(it, ins, size(src), td) if stab_opts(it) else None
        if e['format'] == 'short':
            ov = os.path.join(td, 'ov.png'); short_overlay(e, W, H, ov); ins += ['-i', ov]
        fc, _ = play_graph(e, it, g, W, H, 2 if e['format'] == 'short' else 1, size(src), stab)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', *ins, *overlay_inputs(e, it, W, H, td), '-filter_complex', fc,
                        '-map', '[f]', '-frames:v', str(n), *x264(os.path.abspath(out), 20, 'veryfast')], check=True, cwd=td)


def size(src):
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height',
                        '-of', 'csv=p=0', src], capture_output=True, text=True).stdout.split(',')
    return int(r[0]), int(r[1])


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
    import qc
    if not qc.check(dst, e, kind='preview', fix=True, quiet=True):
        raise SystemExit('preview failed the output check (rows above)')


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
