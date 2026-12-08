"""Shared helpers: edit-file loading, beat plan, clip lookup, ffmpeg frame grabs, title drawing.

An edit file (JSON) describes one video. See references/edit_format.md.
"""
import glob, json, math, os, subprocess
# numpy / Pillow are imported inside the functions that need them, so load() also works in a bare
# bare Python (check.py) without the imaging modules.

FPS = 30000 / 1001                     # timeline frame rate (29.97)
HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIRS = [os.path.join(HERE, '..', 'assets', 'fonts'), os.path.expanduser('~/.fonts'),
             os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Microsoft', 'Windows', 'Fonts'), 'C:/Windows/Fonts',
             '/usr/share/fonts/truetype/google-fonts/ofl/anton', '/usr/share/fonts/truetype/google-fonts/ofl/dmsans']
SHORT_MAX_S = 60.0                     # user preference: Shorts up to a minute (YouTube allows 180 s)


def find_font(name):
    for d in FONT_DIRS:
        p = os.path.join(d, name)
        if os.path.exists(p):
            return p
    raise SystemExit(f'font {name} not found: run scripts/preflight.sh first')


ANTON, DMS, POPPINS = 'Anton-Regular.ttf', 'DMSans[opsz,wght].ttf', 'Poppins-Regular.ttf'
GREEN = (120, 230, 140, 255)


NEGATIVE = {'drop', 'dropped', 'miss', 'missed', 'error', 'fumble', 'whiff', 'strikeout', 'foul', 'bad'}
LABEL_S = 1.8                          # play label on screen (s)
HOOK_S = 2.0                           # Shorts text hook on screen (s)


def speed_ranges(it):
    """Sorted (src_t0, src_t1, factor) ranges of a play: "slowmo": [t0, t1(, f=0.5)], "fast": [[t0, t1(, f=2)], ...].
    factor < 1 = slow motion (the 59.94 fps originals make 0.5x smooth), > 1 = sped up."""
    r = []
    if it.get('slowmo'):
        s = it['slowmo']; r.append((float(s[0]), float(s[1]), float(s[2]) if len(s) > 2 else 0.5))
    for s in it.get('fast', []):
        r.append((float(s[0]), float(s[1]), float(s[2]) if len(s) > 2 else 2.0))
    return sorted(r)


def out_len(it, a, b):
    """Seconds of output that source span [a, b] of a play takes, with its speed ranges."""
    t = b - a
    for r0, r1, f in speed_ranges(it):
        ov = max(0.0, min(b, r1) - max(a, r0)); t += ov / f - ov
    return t


def pieces(it, length):
    """(src_t0, src_t1, factor) pieces from it['start'] that fill `length` seconds of output; the last one is
    open-ended in spirit (its src_t1 is where the output ends)."""
    out, t, left = [], it['start'], length
    for r0, r1, f in speed_ranges(it) + [(1e9, 1e9, 1.0)]:
        if r1 <= t:
            continue
        if r0 > t:                                     # real-speed stretch before this range
            d = min(r0 - t, left); out.append((t, t + d, 1.0)); t += d; left -= d
            if left <= 1e-6:
                break
        d = min((r1 - t) / f, left); out.append((t, t + d * f, f)); t += d * f; left -= d
        if left <= 1e-6:
            break
    return [p for p in out if p[1] - p[0] > 1e-4]


def load(path):
    """Load an edit file and add the beat plan: t (s), beats, frames, start_f for every timeline entry.
    A play's length is measured in OUTPUT seconds (slow motion makes it longer, "fast" shorter)."""
    e = json.load(open(path))
    e.setdefault('bpm', 120); e.setdefault('format', 'landscape'); e.setdefault('light', 'outdoor')
    e['_dir'] = os.path.dirname(os.path.abspath(path))
    beat = 60.0 / e['bpm']; t = 0.0
    for it in e['timeline']:
        if 'clip' in it:
            it['_content'] = out_len(it, it['start'], it['end'])
        if 'beats' not in it:
            # round UP: a play may run a little past `end`, never stop before it (no cuts before the throw).
            # Teaser moments (cold open) may be as short as 2 beats.
            it['beats'] = max(2 if it.get('teaser') else 6, math.ceil(it['_content'] / beat - 0.02))
        it['t'] = t
        it['start_f'] = round(t * FPS)
        it['frames'] = round((t + it['beats'] * beat) * FPS) - it['start_f']
        if 'clip' in it:
            pc = pieces(it, it['frames'] / FPS); it['_src_end'] = pc[-1][1] if pc else it['start']
        t += it['beats'] * beat
    e['total_frames'] = round(t * FPS)
    e['duration'] = e['total_frames'] / FPS
    return e


def validate(e):
    """Problems that would otherwise only show up after a render (or not at all). Returns a list of strings."""
    errs = []; beat = 60.0 / e['bpm']
    if e['format'] not in ('short', 'landscape'):
        errs.append(f"format must be 'short' or 'landscape', not {e['format']!r}")
    cap = e.get('max_seconds', SHORT_MAX_S if e['format'] == 'short' else None)
    if cap and e['duration'] > cap:
        errs.append(f"{e['duration']:.1f} s is over the {cap:.0f} s cap (max_seconds); drop or trim plays")
    m = e.get('music', {}); wav = os.path.join(e['_dir'], m.get('wav', ''))
    if not m.get('wav') or not os.path.exists(wav):
        errs.append(f"music file missing: {wav}")
    else:
        side = os.path.splitext(wav)[0] + '.json'
        if os.path.exists(side):
            mb = json.load(open(side)).get('bpm')
            if mb and abs(mb - e['bpm']) > 0.01:
                errs.append(f"edit bpm {e['bpm']} does not match the music ({mb} BPM, {os.path.basename(side)})")
        start = m.get('start', 0.0); bar = 240.0 / e['bpm']
        if abs(start / bar - round(start / bar)) > 0.01:
            errs.append(f"music.start {start} is not on a bar line (bar = {bar:.3f} s)")
        if start + e['duration'] > duration(wav) + 0.01:
            errs.append(f"music too short: needs {start + e['duration']:.1f} s from {os.path.basename(wav)}, "
                        f"has {duration(wav):.1f} s (re-run music.py with more --seconds)")
    for i, it in enumerate(e['timeline']):
        where = f"timeline[{i}]"
        if 'card' in it:
            if e['format'] == 'short':
                errs.append(f"{where}: cards are for landscape videos only")
            c = it['card']; clip = c.get('bg_clip')
        else:
            clip = it.get('clip')
            if it['end'] <= it['start']:
                errs.append(f"{where}: end <= start")
        try:
            src = proxy(e, clip)
        except FileNotFoundError as x:
            errs.append(f"{where}: clip {clip} not found ({x})"); continue
        if 'card' in it:
            continue
        need = it['_src_end']
        have = duration(src)
        if need > have - 0.05:
            errs.append(f"{where}: clip {clip} needs source up to {need:.2f} s "
                        f"but is only {have:.2f} s long; move start earlier or set fewer beats")
        if not 0 <= it.get('crop', 0) < 0.5:
            errs.append(f"{where}: crop must be in [0, 0.5)")
        errs += play_errors(e, it, where)
    return errs


def play_errors(e, it, where):
    """Checks of the engagement keys on one play (outcome, teaser, speed, zoom, label, cx)."""
    errs = []; beat = 60.0 / e['bpm']
    oc = str(it.get('outcome', '')).lower()
    if oc in NEGATIVE:
        errs.append(f"{where}: outcome {oc!r}: only successful plays go in (move it to \"rejected\" with the reason)")
    if oc == 'todo' or it.get('_check') == 'TODO':
        errs.append(f"{where}: still a TODO draft entry: confirm the play on a strip, set outcome, remove _hits/_check")
    if not it.get('teaser') and it['beats'] * beat < it['_content'] - 0.05:
        errs.append(f"{where}: {it['beats']} beats stop {it['_content'] - it['beats'] * beat:.2f} s before `end` "
                    f"(cuts the play); more beats, or mark it \"teaser\": true if it is a cold-open moment")
    last = it['start']
    for r0, r1, f in speed_ranges(it):
        if not (0.25 <= f <= 4):
            errs.append(f"{where}: speed factor {f} outside 0.25..4")
        if r1 <= r0 or r0 < last - 1e-6:
            errs.append(f"{where}: speed range {r0}-{r1} is empty, overlaps another or starts before `start`")
        last = r1
    z = it.get('zoom')
    if z:
        for k in ('z', 'to'):
            if k in z and not 1.0 <= z[k] <= 2.0:
                errs.append(f"{where}: zoom.{k} must be 1.0..2.0 (more is too soft even from 4K)")
        for k in ('x', 'y'):
            if not 0 <= z.get(k, 0.5) <= 1:
                errs.append(f"{where}: zoom.{k} is a fraction of the frame, 0..1")
    if not 0 <= it.get('cx', 0.5) <= 1:
        errs.append(f"{where}: cx (Short crop centre) is a fraction of the width, 0..1")
    return errs


def warnings(e):
    """Engagement advice that does not block a render (check.py prints it as WARN)."""
    w = []; beat = 60.0 / e['bpm']; tl = e['timeline']; short = e['format'] == 'short'
    plays = [it for it in tl if 'clip' in it]
    if not short:
        if not tl or 'clip' not in tl[0]:
            w.append('no cold open: start with 2-3 "teaser" moments (2-4 beats each) before the opening card')
        cards = [i for i, it in enumerate(tl) if 'card' in it]
        for a, b in zip(cards, cards[1:]):
            if b == a + 1:
                w.append(f'cards {a} and {b} back to back: merge them (e.g. the opening card with GAME 1 as line 2)')
        if tl and 'card' in tl[-1] and tl[-1]['beats'] * beat < 10:
            w.append(f"closing card {tl[-1]['beats'] * beat:.1f} s: make it >= 10 s (beats {math.ceil(10 / beat)}) for the end screen")
        n_slow = sum(1 for it in plays if it.get('slowmo'))
        if len(plays) >= 8 and n_slow < 3:
            w.append(f'{n_slow} slow-motion moment(s): mark the 3-5 best catches/contacts with "slowmo"')
    else:
        if not e.get('titles', {}).get('hook'):
            w.append('no titles.hook: add a 2-3 word text hook for the first 2 s')
        bar = 4 * beat
        if e.get('loop', True) and abs(e['duration'] / bar - round(e['duration'] / bar)) > 0.02:
            w.append(f"{e['duration']:.2f} s is not a whole number of bars ({bar:.3f} s): the loop back to the start lands off the bar")
    for i, it in enumerate(tl):
        if 'clip' in it and not it.get('teaser') and 'outcome' not in it:
            w.append(f'timeline[{i}]: no outcome (hit / catch / throw / out / run): confirm it was a successful play')
        if len(str(it.get('label', '')).split()) > 3:
            w.append(f'timeline[{i}]: label over 3 words')
    return w


def proxy(e, clip):
    """Path of the LRF proxy for a 4-digit clip number."""
    pat = os.path.join(e['footage_dir'], e.get('clip_glob', 'DJI_*_{clip}_D.LRF').format(clip=clip))
    hits = sorted(glob.glob(pat))
    if not hits:
        raise FileNotFoundError(pat)
    return hits[0]


def clip_name(e, clip):
    """Camera clip name without extension, e.g. DJI_20261010170550_0001_D."""
    return os.path.basename(proxy(e, clip)).rsplit('.', 1)[0]


def grab(src, t, w=640, h=360, vf=None):
    """One RGB frame (float 0..1) at time t."""
    f = (vf + ',' if vf else '') + f'scale={w}:{h}'
    r = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{t:.3f}', '-i', src, '-frames:v', '1', '-vf', f,
                        '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True).stdout
    if len(r) < w * h * 3:
        return None
    import numpy as np
    return np.frombuffer(r, np.uint8).reshape(h, w, 3) / 255.0


def duration(src):
    return float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', src],
                                capture_output=True, text=True).stdout)


def font(kind, size, weight=800):
    from PIL import ImageFont
    try:
        if kind == 'anton':
            return ImageFont.truetype(find_font(ANTON), size)
        if kind == 'poppins':
            return ImageFont.truetype(find_font(POPPINS), size)
        f = ImageFont.truetype(find_font(DMS), size); f.set_variation_by_axes([14, weight]); return f
    except SystemExit:
        # stand-ins so a preview still renders without the fonts (Windows); cards.py condenses Impact
        # towards Anton. Install the real fonts (preflight.sh) before the final.
        for alt in (('impact.ttf',) if kind == 'anton' else ('Poppins-SemiBold.ttf', 'segoeuib.ttf', 'arial.ttf', 'DejaVuSans.ttf')):
            for d in FONT_DIRS:
                if os.path.exists(os.path.join(d, alt)):
                    return ImageFont.truetype(os.path.join(d, alt), size)
        raise


def ctext(d, W, y, s, f, fill, spacing=0, shadow=True):
    """Centred, letter-spaced text with a soft drop shadow."""
    w = d.textlength(s, font=f) + spacing * (len(s) - 1); x = (W - w) / 2
    k = max(1, f.size // 40)
    for ch in s:
        if shadow:
            d.text((x + 3 * k, y + 4 * k), ch, font=f, fill=(0, 0, 0, 150))
        d.text((x, y), ch, font=f, fill=fill)
        x += d.textlength(ch, font=f) + spacing


def short_overlay(e, W, H, path):
    """Titles for a vertical Short, drawn at any 9:16 size (layout designed at 1080x1920).
    layout "classic" (default, the Warsaw look): header title + sub on top, rule + footer at the bottom.
    layout "full": the picture fills the screen; only a small KAUNAS SLOWPITCH mark + sub at the top centre,
    below YouTube's own top buttons and clear of the right-hand button column and the bottom caption area."""
    from PIL import Image, ImageDraw
    K = W / 1080; T = e.get('titles', {})
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    sub = T.get('sub', '').upper()
    if e.get('layout') == 'full':
        ctext(d, W, 150 * K, T.get('footer', 'KAUNAS SLOWPITCH'), font('anton', round(58 * K)), (255, 255, 255, 235), 3 * K)
        ctext(d, W, 230 * K, sub, font('dms', round(30 * K)), GREEN, 4 * K)
        im.save(path); return
    ctext(d, W, 60 * K, T.get('title', ''), font('anton', round(132 * K)), (255, 255, 255, 255), 4 * K)
    ctext(d, W, 222 * K, sub, font('dms', round(40 * K)), GREEN, (6 if len(sub) < 20 else 2) * K)
    d.rectangle((round(470 * K), round(1680 * K), round(610 * K), round(1686 * K)), fill=GREEN)
    ctext(d, W, 1700 * K, T.get('footer', 'KAUNAS SLOWPITCH'), font('anton', round(64 * K)), (255, 255, 255, 255), 3 * K)
    ctext(d, W, 1790 * K, T.get('footer_sub', ''), font('dms', round(32 * K), 600), (220, 220, 220, 230), 4 * K)
    im.save(path)


def _wrap(s, n):
    words, lines = s.split(), ['']
    for w in words:
        if lines[-1] and len(lines[-1]) + 1 + len(w) > n:
            lines.append(w)
        else:
            lines[-1] = (lines[-1] + ' ' + w).strip()
    return lines


def text_overlay(e, text, kind, W, H, path):
    """Transparent full-frame PNG with a play label ("DIVING CATCH": house-style Anton + green rule) or, for
    kind="hook", the big Shorts text hook of the first seconds. Faded in/out by render.play_graph."""
    from PIL import Image, ImageDraw, ImageFilter
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    s = text.upper(); short = e['format'] == 'short'; full = e.get('layout') == 'full'
    if kind == 'hook':
        K = W / 1080; size = round((112 if full else 96) * K); f = font('anton', size)
        lines = _wrap(s, 16); lh = size * 1.12
        y0 = H * (0.21 if full else 0.165)
        box = Image.new('RGBA', (W, H), (0, 0, 0, 0)); bd = ImageDraw.Draw(box)
        wmax = max(d.textlength(l, font=f) for l in lines) + 3 * K * 16
        bd.rounded_rectangle(((W - wmax) / 2 - 40 * K, y0 - 26 * K, (W + wmax) / 2 + 40 * K, y0 + lh * len(lines) + 30 * K),
                             radius=28 * K, fill=(0, 0, 0, 120))
        im = Image.alpha_composite(im, box.filter(ImageFilter.GaussianBlur(10 * K))); d = ImageDraw.Draw(im)
        for i, l in enumerate(lines):
            ctext(d, W, y0 + i * lh, l, f, (255, 255, 255, 255), 3 * K)
        im.save(path); return
    if short:
        K = W / 1080; size = round(100 * K); f = font('anton', size)
        y = H * (0.64 if full else 0.745) - size
        ctext(d, W, y, s, f, (255, 255, 255, 255), 3 * K)
        rw = 120 * K; ry = y + size * 1.32
        d.rectangle(((W - rw) / 2, ry, (W + rw) / 2, ry + 6 * K), fill=GREEN)
    else:
        K = H / 1080; size = round(112 * K); f = font('anton', size); x = W * 0.055; y = H * 0.74
        sh = Image.new('RGBA', (W, H), (0, 0, 0, 0)); sd = ImageDraw.Draw(sh)
        sd.text((x + 4 * K, y + 5 * K), s, font=f, fill=(0, 0, 0, 170))
        im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(5 * K))); d = ImageDraw.Draw(im)
        d.text((x, y), s, font=f, fill=(255, 255, 255, 255))
        bot = f.getbbox(s)[3]
        d.rectangle((x + 2 * K, y + bot + 16 * K, x + 2 * K + W * 0.06, y + bot + 22 * K), fill=GREEN)
    im.save(path)


def _mask(s, f, spacing):
    """L-mode mask of letter-spaced text, tightly cropped to the ink."""
    from PIL import Image, ImageDraw
    w = int(sum(f.getlength(ch) for ch in s) + spacing * (len(s) - 1)) + 4
    asc, desc = f.getmetrics(); m = Image.new('L', (w, asc + desc + 4), 0); d = ImageDraw.Draw(m); x = 2
    for ch in s:
        d.text((x, 2), ch, font=f, fill=255); x += f.getlength(ch) + spacing
    bb = m.getbbox() or (0, 0, w, asc)
    return m.crop(bb)


def _sized(kind, cap_px):
    """Font whose capital-letter height is cap_px."""
    f = font(kind, 100); bb = f.getbbox('H'); return font(kind, max(8, round(100 * cap_px / (bb[3] - bb[1]))))


def card_image(e, card, W, H, path):
    """Still image of a title card in the house style (see cards.py, which renders the animated cards)."""
    from cards import card_still
    card_still(e, card, W, H, path)
