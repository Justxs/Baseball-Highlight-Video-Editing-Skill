"""YouTube publishing extras: title, description with chapters, tags and a thumbnail, per edit file.

  python3 youtube.py EDIT.json [EDIT2.json ...]     -> out/<name>_youtube.md + out/<name>_thumb.jpg

Optional "youtube" block in the edit file (everything has a default):
  "youtube": {"title": "...", "description": "one or two lines on top", "tags": ["..."],
              "thumb": {"clip": "0014", "time": 18.2, "title": "WARSAW 2026", "sub": "AFTERMOVIE"}}

Chapters (landscape only) come from the cards: each card starts a chapter named after its title. YouTube
shows chapters only when the first is at 0:00, there are at least 3, and each is at least 10 s long; the
script says when that is not met and leaves them out. The thumbnail is 1280x720 for landscape and
1080x1920 for Shorts (a cover image to pick in the Shorts upload), graded like the video, with the
card-style title. Default frame: the middle of the longest play. Titles stay positive and neutral.
"""
import os, subprocess, sys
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


def thumbnail(e, out):
    short = e['format'] == 'short'; W, H = (1080, 1920) if short else (1280, 720)
    y = e.get('youtube', {}); th = y.get('thumb', {})
    if 'clip' in th:
        clip, t = th['clip'], th['time']
    else:
        plays = [it for it in e['timeline'] if 'clip' in it]
        best = max(plays, key=lambda it: it['end'] - it['start'])
        clip, t = best['clip'], (best['start'] + best['end']) / 2
    vf = chain(e, clip_name(e, clip)) + (f',scale=-2:{H},crop={W}:{H}' if short else f',scale={W}:{H}')
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{t:.3f}', '-i', proxy(e, clip), '-frames:v', '1', '-vf', vf,
                          '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True).stdout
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
    big = round((190 if short else 120) * K) if len(title) <= 14 else round((130 if short else 84) * K)
    y0 = H * (0.70 if short else 0.60)
    ctext(d, W, y0, title.upper(), font('anton', big), (255, 255, 255, 255), 3 * K)
    if sub:
        ctext(d, W, y0 + big * 1.35, sub.upper(), font('dms', round((48 if short else 40) * K)), GREEN, 5 * K)
    im.convert('RGB').save(out, quality=92)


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
