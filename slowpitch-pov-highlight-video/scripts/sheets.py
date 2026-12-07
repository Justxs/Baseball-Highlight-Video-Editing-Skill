"""Review images for finding plays in the LRF proxies.

  python3 sheets.py contact SRC.LRF OUT.jpg [--step 3]
      One thumbnail every STEP seconds, 10 per row, labelled with time and the loudest audio
      peak in that window (yellow = loud transient, usually bat contact or a ball in a glove).

  python3 sheets.py strip OUT.jpg SRC.LRF:t0:t1 [SRC2.LRF:t0:t1 ...] [--step 0.25] [--zoom x,y,w,h]
      Filmstrips at STEP-second spacing to pin down pitch / contact / catch / throw.
      --zoom crops a fraction of the frame (e.g. 0.22,0.3,0.55,0.3) to see far fielders.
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


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('mode'); ap.add_argument('args', nargs='+')
    ap.add_argument('--step', type=float); ap.add_argument('--zoom')
    a = ap.parse_args()
    if a.mode == 'contact':
        contact(a.args[0], a.args[1], a.step or 3.0)
    else:
        strip(a.args[0], a.args[1:], a.step or 0.25, [float(v) for v in a.zoom.split(',')] if a.zoom else None)
