"""Review images for finding plays in the LRF proxies.

  python3 sheets.py contact SRC.LRF OUT.jpg [--step 3]
      One thumbnail every STEP seconds, 10 per row, labelled with time and the loudest audio
      peak in that window (yellow = loud transient, usually bat contact or a ball in a glove).

  python3 sheets.py strip OUT.jpg SRC.LRF:t0:t1 [SRC2.LRF:t0:t1 ...] [--step 0.25] [--zoom x,y,w,h]
      Filmstrips at STEP-second spacing to pin down pitch / contact / catch / throw.
      --zoom crops a fraction of the frame (e.g. 0.22,0.3,0.55,0.3) to see far fielders.
      Judge catch vs drop on the 4K ORIGINAL (pass the .MP4 instead of the .LRF) with --step 0.1 and a
      --zoom on the glove: in 720p two clean catches looked like drops (Aug 17).

  python3 sheets.py plays EDIT.json OUT.jpg [--step 0.5]
      Every play of an edit as one row of frames over its whole source span (speed ranges marked), to
      spot dead stretches (only grass, dirt or sky while running or walking) before a preview. Trim them,
      or speed them up with "fast". A Short must be all real action.

  python3 sheets.py rejects EDIT.json OUT.jpg
      One row per entry of the edit's "rejected" list ({"clip", "t", "why"}: t = the moment that failed),
      frames from t-0.6 to t+2.2 s with the reason. Send it with the preview, so the user can rescue a
      play that was wrongly cut as a miss or a drop.
"""
import argparse, os, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont

for _p in ('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 'C:/Windows/Fonts/arialbd.ttf'):
    if os.path.exists(_p):
        F = ImageFont.truetype(_p, 12); break
else:
    F = ImageFont.load_default()


def frames(src, vf, t0=None, dur=None):
    a = []
    if t0 is not None:
        a += ['-ss', f'{t0:.3f}', '-t', f'{dur:.3f}']
    r = subprocess.run(['ffmpeg', '-v', 'error', *a, '-i', src, '-vf', vf, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                       capture_output=True).stdout
    return r


def contact(src, out, step):
    W, H = 192, 108
    fr = np.frombuffer(frames(src, f'fps=1/{step},scale={W}:{H}'), np.uint8).reshape(-1, H, W, 3)
    au = np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', src, '-ac', '1', '-ar', '16000', '-f', 's16le', '-'],
                                      capture_output=True).stdout, np.int16).astype(float) / 32768
    C = 10; rows = (len(fr) + C - 1) // C
    img = Image.new('RGB', (C * W, max(1, rows) * (H + 16)), 'black'); d = ImageDraw.Draw(img)
    for i, x in enumerate(fr):
        r, c = divmod(i, C); img.paste(Image.fromarray(x), (c * W, r * (H + 16)))
        t = i * step; seg = au[int(t * 16000):int((t + step) * 16000)]
        pk = 20 * np.log10(np.abs(seg).max() + 1e-6) if len(seg) else -99
        d.text((c * W + 3, r * (H + 16) + H + 1), f'{t:.0f}s pk{pk:.0f}', fill=(255, 255, 0) if pk > -6 else 'white', font=F)
    img.save(out, quality=80)
    print(out, len(fr), 'thumbs')


def strip(out, specs, step, zoom):
    W, H = (280, 84) if zoom else (200, 112)
    C = 10; rows = []
    for spec in specs:
        src, t0, t1 = spec.rsplit(':', 2); t0, t1 = float(t0), float(t1)
        vf = f'fps={1 / step}'
        if zoom:
            x, y, w, h = zoom
            vf += f',crop=iw*{w}:ih*{h}:iw*{x}:ih*{y}'
        vf += f',scale={W}:{H}'
        fr = np.frombuffer(frames(src, vf, t0, t1 - t0), np.uint8).reshape(-1, H, W, 3)
        rows.append((os.path.basename(src)[-10:-6], t0, fr))
    nr = sum((len(f) + C - 1) // C for _, _, f in rows)
    img = Image.new('RGB', (C * W + 50, nr * (H + 14)), 'black'); d = ImageDraw.Draw(img); rr = 0
    for name, t0, fr in rows:
        d.text((2, rr * (H + 14) + H // 2), name, fill='cyan', font=F)
        for j, x in enumerate(fr):
            r, c = divmod(j, C); y = (rr + r) * (H + 14)
            img.paste(Image.fromarray(x), (50 + c * W, y))
            d.text((52 + c * W, y + H), f'{t0 + j * step:.2f}', fill='yellow' if c == 0 else 'white', font=F)
        rr += (len(fr) + C - 1) // C
    img.save(out, quality=82)
    print(out)


def plays(path, out, step):
    from common import load, proxy, speed_ranges
    e = load(path); W, H = 160, 90; rows = []
    for i, it in enumerate(e['timeline']):
        if 'clip' not in it:
            continue
        s0, s1 = it['start'], it['_src_end']
        fr = np.frombuffer(frames(proxy(e, it['clip']), f'fps={1 / step},scale={W}:{H}', s0, s1 - s0), np.uint8).reshape(-1, H, W, 3)
        rows.append((f"{i} {it['clip']}", s0, fr, speed_ranges(it)))
    C = max(len(f) for _, _, f, _ in rows)
    img = Image.new('RGB', (70 + C * W, len(rows) * (H + 14)), 'black'); d = ImageDraw.Draw(img)
    for r, (name, s0, fr, sp) in enumerate(rows):
        y = r * (H + 14); d.text((2, y + H // 2), name, fill='cyan', font=F)
        for j, x in enumerate(fr):
            t = s0 + j * step; img.paste(Image.fromarray(x), (70 + j * W, y))
            f = next((f for a, b, f in sp if a <= t < b), 1.0)
            if f != 1.0:
                d.rectangle((70 + j * W, y, 70 + (j + 1) * W - 1, y + H - 1), outline=(255, 200, 0) if f < 1 else (0, 160, 255), width=3)
            d.text((72 + j * W, y + H), f'{t:.1f}' + (f' {f:g}x' if f != 1 else ''), fill='white', font=F)
    img.save(out, quality=80); print(out, len(rows), 'plays (yellow box = slow motion, blue = sped up)')


def rejects(path, out):
    from common import load, proxy
    e = load(path); W, H = 200, 112; ts = [-0.6 + 0.4 * k for k in range(8)]
    rej = e.get('rejected', [])
    if not rej:
        print('no "rejected" entries'); return
    img = Image.new('RGB', (len(ts) * W, len(rej) * (H + 30)), 'black'); d = ImageDraw.Draw(img)
    for r, x in enumerate(rej):
        y = r * (H + 30); src = proxy(e, x['clip'])
        d.text((4, y + 2), f"clip {x['clip']} @ {x['t']:.1f}s: {x.get('why', '')}", fill='yellow', font=F)
        for j, dt in enumerate(ts):
            raw = frames(src, f'scale={W}:{H}', max(0, x['t'] + dt), 0.05)[:W * H * 3]
            if len(raw) == W * H * 3:
                img.paste(Image.fromarray(np.frombuffer(raw, np.uint8).reshape(H, W, 3)), (j * W, y + 16))
            d.text((j * W + 3, y + 16 + H - 14), f'{dt:+.1f}', fill='white', font=F)
    img.save(out, quality=82); print(out, len(rej), 'left-out plays')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('mode'); ap.add_argument('args', nargs='+')
    ap.add_argument('--step', type=float); ap.add_argument('--zoom')
    a = ap.parse_args()
    if a.mode == 'plays':
        plays(a.args[0], a.args[1], a.step or 0.5)
    elif a.mode == 'rejects':
        rejects(a.args[0], a.args[1])
    elif a.mode == 'contact':
        contact(a.args[0], a.args[1], a.step or 3.0)
    else:
        strip(a.args[0], a.args[1:], a.step or 0.25, [float(v) for v in a.zoom.split(',')] if a.zoom else None)
