"""YouTube publishing extras: title, description with chapters, tags and a thumbnail, per edit file.

  python3 youtube.py EDIT.json [EDIT2.json ...]     -> out/<name>_youtube.md + out/<name>_thumb.jpg

Optional "youtube" block in the edit file (everything has a default):
  "youtube": {"title": "...", "description": "one or two lines on top", "tags": ["..."],
              "thumb": {"clip": "0014", "time": 18.2, "title": "WARSAW 2026", "sub": "AFTERMOVIE",
                        "x": 0.4, "exact": false}}

Chapters (landscape only) come from the cards: each card starts a chapter named after its title. YouTube
shows chapters only when the first is at 0:00, there are at least 3, and each is at least 10 s long; the
script says when that is not met and leaves them out. The thumbnail is 1920x1080 for landscape and
1080x1920 for Shorts (a cover image to pick in the Shorts upload), graded like the video, with the
card-style title. Titles stay positive and neutral.
Thumbnail frame (the user rejected blurry ones, 2026-12-08): it is taken from the 4K ORIGINAL
(originals_dir; the 720p proxy only when the original is missing), and the sharpest frame within +-0.6 s
of thumb.time is used (motion blur is common in POV footage) unless "exact": true. Shorts crop a 9:16
window out of the 16:9 frame: "x" is its centre as a fraction of the width (default 0.5), so the ball /
glove can be kept in view. Default frame: the middle of the longest play. Look at the result.
"""
import glob, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw
from common import load, proxy, clip_name, font, ctext, GREEN
from grade import chain


def ts(sec):
    s = int(sec); return f'{s // 60}:{s % 60:02d}' if s < 3600 else f'{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}'


def chapters(e):
    cards = [it for it in e['timeline'] if 'card' in it]
    ch = [(it['t'], it['card'].get('title', '').title()) for it in cards]
    if not ch:
        return [], 'no cards, so no chapters'
    if ch[0][0] > 0.01:
        ch.insert(0, (0.0, 'Intro'))
    ends = [t for t, _ in ch[1:]] + [e['duration']]
    if len(ch) < 3:
        return [], f'only {len(ch)} chapter(s); YouTube needs 3+'
    short = [n for (t, n), en in zip(ch, ends) if en - t < 10]
    if short:
        return [], f'chapters under 10 s: {", ".join(short)} (YouTube needs 10 s+); merge or skip'
    return ch, None


def source(e, clip):
    """(path, clip name) of the 4K original if present, else of the proxy."""
    od = e.get('originals_dir') or e['footage_dir']
    try:
        name = clip_name(e, clip)
        hits = [os.path.join(od, name + '.MP4')]
    except FileNotFoundError:                     # proxies already cleaned up
        hits = sorted(glob.glob(os.path.join(od, e.get('clip_glob', 'DJI_*_{clip}_D.LRF').format(clip=clip)
                                             .rsplit('.', 1)[0] + '.MP4')))
        name = os.path.basename(hits[0]).rsplit('.', 1)[0] if hits else None
    if hits and os.path.exists(hits[0]):
        return hits[0], name
    return proxy(e, clip), clip_name(e, clip)


def sharpest(src, t, win=0.6):
    """Time of the sharpest frame (variance of the Laplacian) within t +- win, sampled at 10 fps."""
    W, H = 640, 360; t0 = max(0.0, t - win)
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{t0:.3f}', '-t', f'{2 * win:.3f}', '-i', src,
                          '-vf', f'fps=10,scale={W}:{H}', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], capture_output=True).stdout
    n = len(raw) // (W * H)
    if n == 0:
        return t
    fr = np.frombuffer(raw[:n * W * H], np.uint8).reshape(n, H, W).astype(np.float32)
    lap = 4 * fr[:, 1:-1, 1:-1] - fr[:, :-2, 1:-1] - fr[:, 2:, 1:-1] - fr[:, 1:-1, :-2] - fr[:, 1:-1, 2:]
    return t0 + int(np.argmax(lap.reshape(n, -1).var(1))) / 10


def thumbnail(e, out):
    short = e['format'] == 'short'; W, H = (1080, 1920) if short else (1920, 1080)
    y = e.get('youtube', {}); th = y.get('thumb', {})
    if 'clip' in th:
        clip, t = th['clip'], th['time']
    else:
        plays = [it for it in e['timeline'] if 'clip' in it]
        best = max(plays, key=lambda it: it['end'] - it['start'])
        clip, t = best['clip'], (best['start'] + best['end']) / 2
    src, name = source(e, clip)
    if not th.get('exact'):
        t = sharpest(src, t)
    if short:
        sw = round(H * 16 / 9); x = int(min(max(th.get('x', 0.5) * sw - W / 2, 0), sw - W))
        geo = f',scale={sw}:{H}:flags=lanczos,crop={W}:{H}:{x}:0'
    else:
        geo = f',scale={W}:{H}:flags=lanczos'
    vf = chain(e, name) + geo
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{t:.3f}', '-i', src, '-frames:v', '1', '-vf', vf,
                          '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True).stdout
    print(f'thumbnail: {os.path.basename(src)} @ {t:.2f}s')
    im = Image.frombytes('RGB', (W, H), raw).convert('RGBA')
    shade = Image.new('RGBA', (W, H)); sd = ImageDraw.Draw(shade)
    for yy in range(H // 2, H):                       # darken the lower half so the title reads on any frame
        sd.line([(0, yy), (W, yy)], fill=(0, 0, 0, int(170 * (yy - H / 2) / (H / 2))))
    im = Image.alpha_composite(im, shade); d = ImageDraw.Draw(im); K = W / 1280
    T = e.get('titles', {})
    title = th.get('title') or next((it['card']['title'] for it in e['timeline'] if 'card' in it), None) or T.get('title', 'KAUNAS SLOWPITCH')
    sub = th.get('sub') or T.get('sub') or ('KAUNAS SLOWPITCH' if title != 'KAUNAS SLOWPITCH' else '')
    if short:
        K = W / 1080
    big = round((190 if short else 120) * K) if len(title) <= 12 else round((150 if short else 100) * K)
    y0 = H * (0.70 if short else 0.60)
    ctext(d, W, y0, title.upper(), font('anton', big), (255, 255, 255, 255), 3 * K)
    if sub:
        ctext(d, W, y0 + big * 1.35, sub.upper(), font('dms', round((48 if short else 40) * K)), GREEN, 5 * K)
    im.convert('RGB').save(out, quality=93)


def main(path):
    e = load(path); y = e.get('youtube', {}); short = e['format'] == 'short'
    od = os.path.join(e['_dir'], 'out'); os.makedirs(od, exist_ok=True)
    title = y.get('title') or e.get('title') or e['name'].replace('_', ' ')
    if short and '#shorts' not in title.lower():
        title = f'{title} #shorts'
    if len(title) > 100:
        print('WARNING: title over YouTube\'s 100 characters')
    lines = [y.get('description', f"{e.get('title', e['name'].replace('_', ' '))}: Kaunas Slowpitch POV, filmed on a DJI action camera."), '']
    ch, why = (([], 'Shorts have no chapters') if short else chapters(e))
    if ch:
        lines += ['Chapters:'] + [f'{ts(t)} {n}' for t, n in ch] + ['']
    lines += ['Music: original track made for this video (royalty-free).', '',
              '#slowpitch #softball #KaunasSlowpitch' + (' #shorts' if short else '')]
    tags = y.get('tags', ['slowpitch', 'softball', 'Kaunas Slowpitch', 'slowpitch softball', 'POV', 'Lithuania', 'action camera'])
    thumb = os.path.join(od, f"{e['name']}_thumb.jpg"); thumbnail(e, thumb)
    md = os.path.join(od, f"{e['name']}_youtube.md")
    with open(md, 'w') as f:
        f.write(f'# {title}\n\n## Description\n\n' + '\n'.join(lines) + f"\n\n## Tags\n\n{', '.join(tags)}\n\n"
                f"## Thumbnail\n\n{os.path.basename(thumb)}\n")
    print(md, thumb, ('chapters: ' + str(len(ch))) if ch else f'no chapters ({why})')


if __name__ == '__main__':
    for p in sys.argv[1:]:
        main(p)
