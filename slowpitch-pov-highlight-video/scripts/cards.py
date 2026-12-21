"""Title cards in the user's house style (from the Nov 25 2026 training video), animated, 3840x2160 or preview size.

Look: big white Anton title (soft white->light-grey gradient, drop shadow), optional pale-green Anton second
line, a short green rule, a small letter-spaced Poppins Medium third line (date / "KAUNAS SLOWPITCH OUTDOOR TRAINING").
Titles fit inside ~72 % of the width, the third line inside ~68 %.

Background: either live, moving, graded footage (bg_clip from bg_time), darkened and vignetted (opening card:
unblurred), or with "still": true a photo (one frame) that pushes in slowly. The closing card is lightly
blurred (sigma = width/260: the photo stays readable).
Motion: text lines rise in one after another, the rule grows from the centre. A card followed by a play fades
its text out and dissolves (12 frames) into the footage just before the play, so motion continues through the
cut. The closing card dissolves in (20 frames for a still) from the frames just after the last play and fades
to black.

Card keys (edit file): title, sub, line3, bg_clip, bg_time, still, blur, dark.
  render_card(e, index, W, H, out, final)   -> mp4 of exactly timeline[index]['frames'] frames
  card_still(e, card, W, H, path)           -> one PNG of the finished card (no animation), for checks
"""
import io, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import steady
from common import FPS, framing, stab_opts, original, proxy, clip_name, _mask, _sized, find_font, font, ANTON
from grade import chain


BLUR = 1 / 260      # closing-card blur sigma as a fraction of the width: light, the photo stays readable


def ease(x):          # smooth in-out, 0..1
    x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)


def ease_out(x):
    x = min(1.0, max(0.0, x)); return 1 - (1 - x) ** 3


def frame_at(e, clip, t, W, H, final):
    src = original(e, clip) if final else proxy(e, clip)
    vf = f"{chain(e, clip_name(e, clip))},scale={W}:{H}:flags=lanczos"
    r = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{t:.3f}', '-i', src, '-vf', vf, '-frames:v', '1',
                        '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True).stdout
    return Image.frombytes('RGB', (W, H), r)


def sprite(mask, top_rgb, bot_rgb, shadow):
    """RGBA image of gradient-filled text plus its soft drop shadow; returns (image, dx, dy) offsets of the ink."""
    r = max(2, round(mask.height * 0.06)); pad = r * 4
    im = Image.new('RGBA', (mask.width + 2 * pad, mask.height + 2 * pad), (0, 0, 0, 0))
    if shadow:
        sm = Image.new('L', im.size, 0); sm.paste(mask, (pad + r // 2, pad + r))
        sm = sm.filter(ImageFilter.GaussianBlur(r)).point(lambda v: int(v * shadow))
        im.paste((0, 0, 0, 255), (0, 0, im.width, im.height), sm)
    g = Image.new('RGBA', mask.size)
    for row in range(mask.height):
        k = row / max(1, mask.height - 1)
        g.paste(tuple(round(a + (b - a) * k) for a, b in zip(top_rgb, bot_rgb)) + (255,), (0, row, mask.width, row + 1))
    im.paste(g, (pad, pad), mask)
    return im, pad


def layout(card, W, H):
    """Text sprites and positions."""
    t1 = card.get('title', '').upper(); t2 = card.get('sub', '').upper(); t3 = card.get('line3', '').upper()
    try:
        find_font(ANTON); squeeze = 1.0
    except SystemExit:
        squeeze = 0.84

    def line(t, cap, track):
        m = _mask(t, _sized('anton', H * cap), H * track)
        m = m.resize((round(m.width * squeeze), m.height))
        if m.width > W * 0.72:
            k = W * 0.72 / m.width; m = m.resize((round(m.width * k), round(m.height * k)))
        return m
    m1 = line(t1, 0.150, 0.004); m2 = line(t2, 0.080, 0.002) if t2 else None
    f3 = _sized('poppins-medium', H * 0.026)      # Medium: light text on dark footage needs one weight step up
    m3 = _mask(t3, f3, H * 0.0095) if t3 else None
    if m3 is not None and m3.width > W * 0.68:                 # long third line: keep it inside ~2/3 of the width
        k = W * 0.68 / m3.width; m3 = m3.resize((round(m3.width * k), round(m3.height * k)), Image.LANCZOS)
    g12, g2r, gr3 = H * 0.030, H * 0.045, H * 0.040; rule_h = max(2, round(H * 0.0045)); rule_w = W * 0.19
    total = m1.height + (g12 + m2.height if m2 else 0) + g2r + rule_h + (gr3 + m3.height if m3 else 0)
    y = H * 0.47 - total / 2 + H * 0.02; items = []
    s, pad = sprite(m1, (255, 255, 255), (224, 224, 228), 0.55); items.append(('t', s, W / 2 - m1.width / 2 - pad, y - pad)); y += m1.height
    if m2:
        y += g12; s, pad = sprite(m2, (222, 245, 214), (214, 240, 205), 0.5)
        items.append(('t', s, W / 2 - m2.width / 2 - pad, y - pad)); y += m2.height
    y += g2r; items.append(('rule', rule_w, rule_h, y)); y += rule_h
    if m3:
        y += gr3; s, pad = sprite(m3, (232, 245, 228), (232, 245, 228), 0.45); items.append(('t', s, W / 2 - m3.width / 2 - pad, y - pad))
    return items


def zoom(img, z, W, H):
    if abs(z - 1) < 1e-4:
        return img
    w, h = W / z, H / z
    return img.resize((W, H), Image.BICUBIC, box=((W - w) / 2, (H - h) / 2, (W + w) / 2, (H + h) / 2))


class Stream:
    """Graded frames of a clip from time t, decoded on demand (keeps 4K memory use flat). frame = crop filters that
    give a neighbouring play's framing, path = its stabilisation (steady.py). A t before the clip's first frame repeats that frame until time 0."""
    def __init__(self, e, clip, t, W, H, final, n, frame='', path=None):
        self.lead = max(0, round(-t * e['_fps']))
        src = original(e, clip) if final else proxy(e, clip)
        vf = f"fps={e['_rate']},{chain(e, clip_name(e, clip))}{',' + frame if frame else ''},scale={W}:{H}:flags=lanczos"
        self.W, self.H, self.last = W, H, None; t = max(0.0, t)
        out = ['-frames:v', str(n), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
        if path:
            self.p, _ = steady.start(path, src, t, ['-vf', f'{steady.TAGS},{vf}', *out], deep=final, stdout=subprocess.PIPE)
            self.p.stdout = io.BufferedReader(self.p.stdout, 1 << 20)      # an unbuffered pipe returns short reads
        else:
            self.p = subprocess.Popen(['ffmpeg', '-v', 'error', '-ss', f'{t:.3f}', '-i', src, '-vf', vf, *out],
                                      stdout=subprocess.PIPE)

    def next(self):
        if self.lead and self.last is not None:
            self.lead -= 1; return self.last
        b = self.p.stdout.read(self.W * self.H * 3)
        if len(b) == self.W * self.H * 3:
            self.last = Image.frombytes('RGB', (self.W, self.H), b)
        return self.last                       # past the end of the clip: hold the last frame

    def close(self):
        self.p.stdout.close(); self.p.wait()


def look(img, blur, dark, vig):
    """Card background treatment: optional light blur, darkening, vignette."""
    if blur > 0:
        W, H = img.size; s = W * blur; f = max(1.0, s / 3)
        sm = img.resize((round(W / f), round(H / f)), Image.BILINEAR).filter(ImageFilter.GaussianBlur(s / f))
        img = sm.resize((W, H), Image.BICUBIC)
    a = np.asarray(img, dtype=np.float32) * (1 - dark) * (1 - vig)[..., None]
    return Image.fromarray(a.clip(0, 255).astype(np.uint8))


def text_start(tl, idx):
    """seconds into card tl[idx] at which its first text line starts to rise (sfx.py puts the hit there)"""
    outro = not (idx + 1 < len(tl) and 'clip' in tl[idx + 1])
    return 0.6 if outro else (0.5 if idx == 0 else 0.25)


def render_card(e, idx, W, H, out, final=False):
    tl = e['timeline']; it = tl[idx]; n = it['frames']; c = it['card']
    nxt = tl[idx + 1] if idx + 1 < len(tl) and 'clip' in tl[idx + 1] else None
    prv = tl[idx - 1] if idx > 0 and 'clip' in tl[idx - 1] else None
    outro = nxt is None; first = idx == 0
    blur = c.get('blur', BLUR if outro else 0.0); dark = c.get('dark', 0.42 if outro else 0.36)
    fps = e['_fps']; DIS = round((20 if c.get('still') else 12) * fps / FPS)      # dissolve length in frames
    still = frame_at(e, c['bg_clip'], c.get('bg_time', 1.0), W, H, final) if c.get('still') else None
    bg_t = c.get('bg_time', 1.0); so = stab_opts(it)
    bg = None if still is not None else Stream(e, c['bg_clip'], bg_t, W, H, final, n, path=so and
                                               steady.find(e, c['bg_clip'], bg_t, bg_t + n / fps, 1 + so['max_zoom'] / 100))
    if still is not None:                                       # a photo: treat once, then a slow push-in per frame
        still = look(still, blur, dark, np.zeros((H, W), np.float32))
    # the dissolves show the frames next to the cut, framed and stabilised like the play, so nothing
    # jumps at the cut. A play ends at _src_end in its clip: speed changes make that differ from start + length.
    inc = (Stream(e, nxt['clip'], nxt['start'] - DIS / fps, W, H, final, DIS, framing(nxt, 0), steady.path_of(e, nxt))
           if nxt else None)
    outg = (Stream(e, prv['clip'], prv['_src_end'], W, H, final, DIS, framing(prv, prv['frames'] / fps), steady.path_of(e, prv))
            if (prv and outro) else None)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    vig = 0.35 * np.clip((((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2) / 2, 0, 1) ** 1.2
    items = layout(c, W, H)
    T = (n - 1) / fps
    t0 = text_start(tl, idx)                                    # first text line starts
    starts = [t0, t0 + 0.2, t0 + 0.37, t0 + 0.55]
    enc = ['-c:v', 'libx264', '-preset', 'medium' if final else 'veryfast', '-crf', '12' if final else '20',
           '-pix_fmt', 'yuv420p', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709']
    ff = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}',
                           '-framerate', e['_rate'], '-i', '-', '-frames:v', str(n), *enc, '-an', out], stdin=subprocess.PIPE)
    for i in range(n):
        t = i / fps
        if still is not None:
            z = 1 + 0.05 * ease(i / max(1, n - 1))
            fr = look(zoom(still, z, W, H), 0, 0, vig)
        else:
            fr = look(bg.next(), blur, dark, vig)
        if outro:
            text_out = 1.0; fade = 1 - ease((t - (T - 0.8)) / 0.8)
            if outg is not None and i < DIS:                  # dissolve in from the previous play
                fr = Image.blend(outg.next(), fr, ease((i + 1) / (DIS + 1)))
        else:
            text_out = 1 - ease((t - (T - 0.95)) / 0.4); fade = ease(t / 0.5) if first else 1.0
            if inc is not None and i >= n - DIS:              # dissolve out into the next play's footage
                fr = Image.blend(fr, inc.next(), ease((i - (n - DIS) + 1) / DIS))
        fr = fr.convert('RGBA'); k = 0
        for itm in items:
            a = ease_out((t - starts[k]) / 0.6) * text_out; k += 1
            if a <= 0.002:
                continue
            if itm[0] == 'rule':
                _, rw, rh, ry = itm; w = rw * ease_out((t - starts[k - 1]) / 0.7)
                if w > 2:
                    col = tuple(round(cc * a + b * (1 - a)) for cc, b in zip((60, 178, 90), fr.getpixel((W // 2, int(ry)))[:3]))
                    ImageDraw.Draw(fr).rectangle((round(W / 2 - w / 2), round(ry), round(W / 2 + w / 2), round(ry) + rh), fill=col + (255,))
                continue
            _, sp, x, y = itm
            dy = (1 - ease_out((t - starts[k - 1]) / 0.7)) * H * 0.025 - (1 - text_out) * H * 0.012
            if a < 0.998:
                sp = sp.copy(); sp.putalpha(sp.getchannel('A').point(lambda v: int(v * a)))
            fr.alpha_composite(sp, (round(x), round(y + dy)))
        arr = np.asarray(fr.convert('RGB'), dtype=np.float32) * fade
        ff.stdin.write(arr.clip(0, 255).astype(np.uint8).tobytes())
    ff.stdin.close(); ff.wait()
    for st in (bg, inc, outg):
        if st is not None:
            st.close()
    if ff.returncode:
        raise SystemExit(f'ffmpeg failed for card {idx}')


def card_still(e, card, W, H, path):
    """The finished card as one image (text fully in), for a quick look before rendering."""
    blur = card.get('blur', BLUR if card.get('still') else 0.0); dark = card.get('dark', 0.36)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    vig = 0.35 * np.clip((((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2) / 2, 0, 1) ** 1.2
    fr = look(frame_at(e, card['bg_clip'], card.get('bg_time', 1.0), W, H, False), blur, dark, vig).convert('RGBA')
    for itm in layout(card, W, H):
        if itm[0] == 'rule':
            _, rw, rh, ry = itm
            ImageDraw.Draw(fr).rectangle((round(W / 2 - rw / 2), round(ry), round(W / 2 + rw / 2), round(ry) + rh), fill=(60, 178, 90, 255))
        else:
            fr.alpha_composite(itm[1], (round(itm[2]), round(itm[3])))
    fr.convert('RGB').save(path)
