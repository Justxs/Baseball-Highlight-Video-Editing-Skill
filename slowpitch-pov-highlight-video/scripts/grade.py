"""Per-clip colour correction.

  python3 grade.py stats EDIT.json [EDIT2.json ...]   -> colorstats.json next to the first edit file
  python3 grade.py show  EDIT.json                    -> prints each clip's ffmpeg filter chain
  python3 grade.py fit   EDIT.json [EDIT2.json ...]   -> lumetri_fit.json (RGB curves for FilmCraft Lumetri)

Grade = white balance from a neutral reference (outdoor: overcast clouds in the top half;
indoor: low-saturation bright pixels anywhere), midtone gamma toward a common foreground level (0.30),
then one shared look (contrast 1.04, saturation 1.14 outdoor / 1.12 indoor, gentle S-curve).
"""
import json, math, os, sys
import numpy as np
from common import load, proxy, clip_name, grab

_cache = {}
SAT = {'outdoor': 1.14, 'indoor': 1.12}


def clamp(x, a, b):
    return max(a, min(b, x))


def measure(src, times, light):
    fg, wb = [], []
    for t in times:
        a = grab(src, t, 320, 180)
        if a is None:
            continue
        Y = a @ [0.2126, 0.7152, 0.0722]
        fg.append(Y[72:].mean())                                 # lower 60 % = field/players
        region = a[:90] if light == 'outdoor' else a
        px = region.reshape(-1, 3); mx, mn = px.max(1), px.min(1)
        m = (mx > 0.6) & ((mx - mn) < 0.15) if light == 'outdoor' else (mx > 0.35) & ((mx - mn) < 0.08)
        if m.sum() > 200:
            wb.append(px[m].mean(0))
    wbm = np.mean(wb, 0) if wb else np.array([1.0, 1.0, 1.0])    # no neutral found -> no WB shift
    return dict(fg=round(float(np.mean(fg)), 3), wb=[round(float(x), 3) for x in wbm], n_wb=len(wb))


def sample_times(e):
    by = {}
    for it in e['timeline']:
        if 'card' in it:     # card backgrounds are graded too, so measure their clip even if no play uses it
            c = it['card']; tb = c.get('bg_time', 1.0)
            by.setdefault(c['bg_clip'], set()).update({max(0.0, tb - 1), tb, tb + 1})
        elif 'clip' in it:
            s, en = it['start'], it['end']
            by.setdefault(it['clip'], set()).update({s + 0.5, (s + en) / 2, en - 0.5})
    return by


def stats_path(e):
    return os.path.join(e['_dir'], 'colorstats.json')


def chain(e, name, saturation=True):
    p = stats_path(e)
    if p not in _cache:
        _cache[p] = json.load(open(p))
    s = _cache[p][name]; R, G, B = s['wb']
    rr = clamp(G / R * 0.995, 0.93, 1.08); bb = clamp(G / B * 1.015, 0.90, 1.06)
    g = clamp(math.log(s['fg']) / math.log(0.30), 0.95, 1.5)
    sat = SAT[e['light']] if saturation else 1.0
    return (f"colorchannelmixer=rr={rr:.4f}:gg=1:bb={bb:.4f},"
            f"eq=gamma={g:.3f}:contrast=1.04:saturation={sat},"
            "curves=all='0/0 0.06/0.045 0.5/0.5 0.94/0.955 1/1'")


def cmd_stats(edits):
    out = {}
    for e in edits:
        for c, ts in sample_times(e).items():
            n = clip_name(e, c)
            if n not in out:
                out[n] = measure(proxy(e, c), sorted(ts), e['light'])
                print(c, out[n])
    json.dump(out, open(stats_path(edits[0]), 'w'), indent=1)


def cmd_fit(edits):
    """Fit per-channel curves so FilmCraft's Lumetri (curves + saturation) reproduces the ffmpeg grade."""
    XS = [0.0, 0.04, 0.1, 0.2, 0.32, 0.45, 0.6, 0.75, 0.88, 1.0]
    res = {}
    for e in edits:
        for c, ts in sample_times(e).items():
            n = clip_name(e, c); src = proxy(e, c)
            if n in res:
                continue
            ts = [t for t in sorted(ts) if grab(src, t, 32, 18) is not None]   # skip times past the end
            A = np.stack([grab(src, t) for t in ts])
            B = np.stack([grab(src, t, vf=chain(e, n, saturation=False)) for t in ts])
            Cf = np.stack([grab(src, t, vf=chain(e, n)) for t in ts])
            curves = []
            for ch in range(3):
                a, b = A[..., ch].ravel(), B[..., ch].ravel(); pts = []
                for x in XS:
                    m = np.abs(a - x) < 0.025
                    if m.sum() > 50:
                        pts.append((x, float(np.median(b[m]))))
                if not pts or pts[0][0] > 0:
                    pts = [(0.0, 0.0)] + pts
                if pts[-1][0] < 1.0:
                    pts.append((1.0, 1.0))
                ys = np.maximum.accumulate([y for _, y in pts])
                curves.append([(round(x, 3), round(float(min(1, y)), 4)) for (x, _), y in zip(pts, ys)])
            Ap = A.copy()
            for ch in range(3):
                xs, ys = zip(*curves[ch]); Ap[..., ch] = np.interp(A[..., ch], xs, ys)
            Y = (Ap @ [0.2126, 0.7152, 0.0722])[..., None]
            Ap = np.clip(Y + (Ap - Y) * SAT[e['light']], 0, 1)
            err = float(np.abs(Ap - Cf).mean() * 255)
            res[n] = dict(curves=curves, saturation=round(SAT[e['light']] * 100, 2), err=round(err, 2))
            print(c, 'fit error %.2f/255' % err, '(OK)' if err < 3 else '(CHECK: above 3)')
    json.dump(res, open(os.path.join(edits[0]['_dir'], 'lumetri_fit.json'), 'w'), indent=0)


if __name__ == '__main__':
    cmd, files = sys.argv[1], sys.argv[2:]
    edits = [load(f) for f in files]
    if cmd == 'stats':
        cmd_stats(edits)
    elif cmd == 'fit':
        cmd_fit(edits)
    elif cmd == 'show':
        for e in edits:
            for c in sample_times(e):
                print(c, chain(e, clip_name(e, c)))
