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


def load(path):
    """Load an edit file and add the beat plan: t (s), beats, frames, start_f for every timeline entry."""
    e = json.load(open(path))
    e.setdefault('bpm', 120); e.setdefault('format', 'landscape'); e.setdefault('light', 'outdoor')
    e['_dir'] = os.path.dirname(os.path.abspath(path))
    beat = 60.0 / e['bpm']; t = 0.0
    for it in e['timeline']:
        if 'beats' not in it:
            # round UP: a play may run a little past `end`, never stop before it (no cuts before the throw)
            it['beats'] = max(6, math.ceil((it['end'] - it['start']) / beat - 0.02))
        it['t'] = t
        it['start_f'] = round(t * FPS)
        it['frames'] = round((t + it['beats'] * beat) * FPS) - it['start_f']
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
        need = it['start'] + it['beats'] * beat
        have = duration(src)
        if need > have - 0.05:
            errs.append(f"{where}: clip {clip} needs {it['start']:.2f}+{it['beats'] * beat:.2f} s = {need:.2f} s "
                        f"but is only {have:.2f} s long; move start earlier or set fewer beats")
        if not 0 <= it.get('crop', 0) < 0.5:
            errs.append(f"{where}: crop must be in [0, 0.5)")
    return errs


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
    """Header + footer for a vertical Short, drawn at any 9:16 size (layout designed at 1080x1920)."""
    from PIL import Image, ImageDraw
    K = W / 1080; T = e.get('titles', {})
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    sub = T.get('sub', '').upper()
    ctext(d, W, 60 * K, T.get('title', ''), font('anton', round(132 * K)), (255, 255, 255, 255), 4 * K)
    ctext(d, W, 222 * K, sub, font('dms', round(40 * K)), GREEN, (6 if len(sub) < 20 else 2) * K)
    d.rectangle((round(470 * K), round(1680 * K), round(610 * K), round(1686 * K)), fill=GREEN)
    ctext(d, W, 1700 * K, T.get('footer', 'KAUNAS SLOWPITCH'), font('anton', round(64 * K)), (255, 255, 255, 255), 3 * K)
    ctext(d, W, 1790 * K, T.get('footer_sub', ''), font('dms', round(32 * K), 600), (220, 220, 220, 230), 4 * K)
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
