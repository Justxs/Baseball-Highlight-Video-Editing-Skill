"""YouTube publishing extras: title options, description with chapters, tags and thumbnails, per edit file.

  python3 youtube.py EDIT.json [EDIT2.json ...]
      -> out/<name>_youtube.md + out/<name>_thumb.jpg (+ _thumb2.jpg, _thumb3.jpg with "thumbs")
         + out/<name>_youtube.json (the same metadata for upload.py: title, description, tags, thumbnails)

Optional "youtube" block in the edit file (everything has a default):
  "youtube": {"titles": ["POV: 3 Games in One Day | Sigulda Slowpitch Tournament 2026", "...", "..."],
              "description": "one line that sells the moment", "tags": ["..."],
              "thumbs": [{"clip": "0014", "time": 18.2, "title": "DIVING CATCH", "sub": "SIGULDA 2026",
                          "x": 0.4, "exact": false}, {...}, {...}]}
Also "category" (YouTube category id, default "17" = Sports), "language" (default "en"), "playlist" (name or
id for upload.py) and "altered_content" (YouTube's altered / synthetic content disclosure, default false: real
footage, music written by code). To upload with another title option, set "title" in _youtube.json or pass
upload.py --title N.
"titles": 3 options, the first is the default (lead with the moment, keep place / year / Kaunas Slowpitch
for search; "title" = one fixed title). "thumbs": up to 3 close-up options for YouTube's Test & Compare
("thumb" = one). Thumbnail words: 2-3, the script warns above that. No music line in the description
(the user's rule, 2026-12-08).

Chapters (landscape only) come from the cards: each card starts a chapter named after its "chapter" key or
its title. A cold open before the first card belongs to the first chapter (it starts at 0:00). YouTube
shows chapters only when the first is at 0:00, there are at least 3, and each is at least 10 s long; the
script says when that is not met and leaves them out. The thumbnail is 1920x1080 for landscape and
1080x1920 for Shorts (a cover image to pick in the Shorts upload), graded like the video, with the
card-style title. Titles stay positive and neutral.
Thumbnail frame (the user rejected blurry ones, 2026-12-08): it is taken from the 4K ORIGINAL
(originals_dir; the 720p proxy only when the original is missing), and the sharpest frame within +-0.6 s
of thumb.time is used (motion blur is common in POV footage) unless "exact": true. Shorts crop a 9:16
window out of the 16:9 frame: "x" is its centre as a fraction of the width (default 0.5), so the ball /
glove can be kept in view. Default frame: the middle of the longest play. The user wants CLOSE-UPS (glove,
bat on the plate, ball in the glove, a face), never a wide field: pick the frame for that. Each thumbnail's
sharpness (variance of the Laplacian at 640x360) is printed; under SHARP_MIN it warns (a 720p proxy
frame always scores low: judge on the 4K original). Look at the result.
"""
import glob, json, os, re, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw
from common import load, proxy, clip_name, ink, put, rule, scrim, band, stack, _wrap, TINT
from grade import chain


def ts(sec):
    s = int(sec); return f'{s // 60}:{s % 60:02d}' if s < 3600 else f'{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}'


SHARP_MIN = 500.0     # thumbnails the user accepted (2026-12-08) scored 960-3600; replaced ones 20-380


def chapters(e):
    cards = [it for it in e['timeline'] if 'card' in it]
    ch = [(it['t'], it['card'].get('chapter') or it['card'].get('title', '').title()) for it in cards]
    if not ch:
        return [], 'no cards, so no chapters'
    if ch[0][0] < 10:              # a cold open belongs to the first chapter
        ch[0] = (0.0, ch[0][1])
    else:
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


def sharpness(raw_gray, W, H):
    fr = np.frombuffer(raw_gray, np.uint8).reshape(-1, H, W).astype(np.float32)
    lap = 4 * fr[:, 1:-1, 1:-1] - fr[:, :-2, 1:-1] - fr[:, 2:, 1:-1] - fr[:, 1:-1, :-2] - fr[:, 1:-1, 2:]
    return lap.reshape(len(fr), -1).var(1)


def sharpest(src, t, win=0.6):
    """Time of the sharpest frame (variance of the Laplacian) within t +- win, sampled at 10 fps."""
    W, H = 640, 360; t0 = max(0.0, t - win)
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{t0:.3f}', '-t', f'{2 * win:.3f}', '-i', src,
                          '-vf', f'fps=10,scale={W}:{H}', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], capture_output=True).stdout
    n = len(raw) // (W * H)
    if n == 0:
        return t
    return t0 + int(np.argmax(sharpness(raw[:n * W * H], W, H))) / 10


def thumbnail(e, out, th):
    short = e['format'] == 'short'; W, H = (1080, 1920) if short else (1920, 1080)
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
    tz = th.get('zoom', 1.0)          # close-up crop of the 4K frame around (x, y)
    if tz > 1:
        zx, zy = th.get('x', 0.5), th.get('y', 0.5)
        if short:
            geo = (f',crop=ih/{tz}*9/16:ih/{tz}:max(0\\,min(iw-ow\\,iw*{zx}-ow/2)):max(0\\,min(ih-oh\\,ih*{zy}-oh/2)),scale={W}:{H}:flags=lanczos')
        else:
            geo = (f',crop=iw/{tz}:ih/{tz}:max(0\\,min(iw-ow\\,iw*{zx}-ow/2)):max(0\\,min(ih-oh\\,ih*{zy}-oh/2)),scale={W}:{H}:flags=lanczos')
    vf = chain(e, name) + geo
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{t:.3f}', '-i', src, '-frames:v', '1', '-vf', vf,
                          '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True).stdout
    im = Image.frombytes('RGB', (W, H), raw).convert('RGBA')
    sc = float(sharpness(np.asarray(im.convert('L').resize((640, 360))).tobytes(), 640, 360)[0])
    print(f"thumbnail {os.path.basename(out)}: {os.path.basename(src)} @ {t:.2f}s, sharpness {sc:.0f}"
          + ('  WARNING: soft, pick a stiller moment' if sc < SHARP_MIN else ''))
    T = e.get('titles', {})
    title = th.get('title') or next((it['card']['title'] for it in e['timeline'] if 'card' in it), None) or T.get('title', 'KAUNAS SLOWPITCH')
    sub = th.get('sub') or T.get('sub') or ('KAUNAS SLOWPITCH' if title != 'KAUNAS SLOWPITCH' else '')
    if len(title.split()) > 3:
        print(f'WARNING: thumbnail title "{title}" has {len(title.split())} words; 2-3 read at phone size')
    lines = _wrap(title.upper(), 10 if short else 12)
    if short:                     # centred, lower middle (clear of the Shorts shelf's crop and the bottom UI)
        cap = H * (0.068 if len(lines) == 1 else 0.058); x, align = W / 2, 'c'
    else:                         # big type on the calmer side, so the glove / ball stays visible
        side = th.get('side') or calm_side(im)
        cap = H * (0.17 if len(lines) == 1 else 0.135)
        x, align = {'left': (W * 0.05, 'l'), 'right': (W * 0.95, 'r'), 'center': (W / 2, 'c')}[side]
    sps = [ink(l, 'anton', cap, 0.01, shadow=0.6) for l in lines]
    s3 = ink(sub.upper(), 'poppins-medium', cap * 0.22, 0.14, TINT) if sub else None
    lead, rg = cap * 0.22, cap * 0.30
    block = sum(sp[3] for sp in sps) + lead * (len(sps) - 1) + 2 * rg + cap * 0.06 + (s3[3] if s3 else 0)
    y0 = (H * 0.74 if short else H * 0.90) - block
    if short or align == 'c':
        im = band(im, y0 - cap * 0.8, y0 - cap * 2.2, 0.62, down=False)
    else:
        bw = max(sp[2] for sp in sps)
        im = scrim(im, x + (bw * 0.45 if align == 'l' else -bw * 0.45), y0 + block * 0.6, bw * 0.95 + W * 0.08, block * 1.4 + H * 0.1, 0.58)
    y = stack(im, [(sp, 0 if i == 0 else lead) for i, sp in enumerate(sps)], x, y0, align)
    rule(im, x, y + rg, (W * (0.16 if short else 0.08)), cap * 0.06, align)
    if s3:
        put(im, s3, x, y + 2 * rg + cap * 0.06, align)
    im.convert('RGB').save(out, quality=93)


def calm_side(im):
    """'left' or 'right': the lower half's side with less detail (edge energy), where the title covers nothing."""
    g = np.asarray(im.convert('L').resize((320, 180)), dtype=np.float32)[90:]
    edge = np.abs(np.diff(g, axis=1))[:-1] + np.abs(np.diff(g, axis=0))[:, :-1]
    return 'left' if edge[:, :110].mean() <= edge[:, -110:].mean() else 'right'


def recording_date(e):
    """YYYY-MM-DD the footage was shot, from the clip pattern (DJI_20261010*_...) or the name; None if unknown."""
    for s in (e.get('clip_glob', ''), e.get('name', '')):
        m = re.search(r'(20\d\d)(\d\d)(\d\d)', s) or re.search(r'(20\d\d)-(\d\d)-(\d\d)', s)
        if m:
            return '-'.join(m.groups())
    return None


def main(path):
    e = load(path); y = e.get('youtube', {}); short = e['format'] == 'short'
    od = os.path.join(e['_dir'], 'out'); os.makedirs(od, exist_ok=True)
    opts = y.get('titles') or [y.get('title') or e.get('title') or e['name'].replace('_', ' ')]
    opts = [f'{t} #shorts' if short and '#shorts' not in t.lower() else t for t in opts]
    for t in opts:
        if len(t) > 100:
            print(f'WARNING: title over YouTube\'s 100 characters: {t}')
    title = opts[0]
    lines = [y.get('description', f"{e.get('title', e['name'].replace('_', ' '))}: Kaunas Slowpitch POV, filmed on a DJI action camera."), '']
    ch, why = (([], 'Shorts have no chapters') if short else chapters(e))
    if ch:
        lines += ['Chapters:'] + [f'{ts(t)} {n}' for t, n in ch] + ['']
    side = os.path.splitext(os.path.join(e['_dir'], e['music']['wav']))[0] + '.json'
    credit = json.load(open(side)).get('credit', {}).get('text') if os.path.exists(side) else None
    if credit:                         # only when a track's license requires it (track.py --credit)
        lines += [credit, '']
    lines += ['#slowpitch #softball #KaunasSlowpitch' + (' #shorts' if short else '')]
    tags = y.get('tags', ['slowpitch', 'softball', 'Kaunas Slowpitch', 'slowpitch softball', 'POV', 'Lithuania', 'action camera'])
    specs = y.get('thumbs') or [y.get('thumb', {})]
    thumbs = []
    for k, th in enumerate(specs[:3]):
        p = os.path.join(od, f"{e['name']}_thumb{'' if k == 0 else k + 1}.jpg"); thumbnail(e, p, th); thumbs.append(p)
    todo = (['Related video: link the long video from this session (Shorts upload screen)',
             'Add to the season Shorts playlist'] if short else
            ['End screen: Subscribe + the next video / Shorts playlist over the closing card',
             'Add to the season playlist'])
    if len(thumbs) > 1:
        todo.append(f'Test & Compare: upload all {len(thumbs)} thumbnails')
    md = os.path.join(od, f"{e['name']}_youtube.md")
    with open(md, 'w', encoding='utf-8') as f:
        f.write(f'# {title}\n\n')
        if len(opts) > 1:
            f.write('## Title options\n\n' + '\n'.join(f'{i + 1}. {t}' for i, t in enumerate(opts)) + '\n\n')
        f.write('## Description\n\n' + '\n'.join(lines) + f"\n\n## Tags\n\n{', '.join(tags)}\n\n"
                '## Thumbnail' + ('s' if len(thumbs) > 1 else '') + '\n\n' + '\n'.join(os.path.basename(p) for p in thumbs)
                + '\n\n## When uploading\n\n' + '\n'.join(f'- {x}' for x in todo) + '\n')
    meta = {'title': title, 'title_options': opts, 'description': '\n'.join(lines).strip(), 'tags': tags,
            'thumbnails': [os.path.basename(p) for p in thumbs], 'format': e['format'],
            'category': str(y.get('category', '17')), 'language': y.get('language', 'en'),
            'recording_date': recording_date(e), 'playlist': y.get('playlist'),
            'altered_content': bool(y.get('altered_content', False)), 'studio_todo': todo}
    js = os.path.join(od, f"{e['name']}_youtube.json")
    with open(js, 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(md, js, *thumbs, ('chapters: ' + str(len(ch))) if ch else f'no chapters ({why})')


if __name__ == '__main__':
    for p in sys.argv[1:]:
        main(p)
