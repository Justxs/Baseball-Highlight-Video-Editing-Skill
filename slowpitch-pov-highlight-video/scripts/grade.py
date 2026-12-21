"""Per-clip colour correction.

  python3 grade.py stats EDIT.json [EDIT2.json ...] [--fresh]   -> colorstats.json next to each edit file
      Adds to the file: clips measured before keep their values, so a preview that was approved looks the same in
      the final. --fresh measures them again (or change the edit's "light", which does it for that light).
  python3 grade.py show  EDIT.json                    -> prints each clip's ffmpeg filter chain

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


def read_stats(p):
    if not os.path.exists(p):
        return {}
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def chain(e, name, saturation=True):
    p = stats_path(e)
    if p not in _cache:
        _cache[p] = read_stats(p)
    if name not in _cache[p]:
        raise SystemExit(f'no colour measurement for {name}: run  python grade.py stats {e["name"]}\'s edit file  first')
    s = _cache[p][name]; R, G, B = s['wb']
    rr = clamp(G / R * 0.995, 0.93, 1.08); bb = clamp(G / B * 1.015, 0.90, 1.06)
    g = clamp(math.log(s['fg']) / math.log(0.30), 0.95, 1.5)
    sat = SAT[e['light']] if saturation else 1.0
    return (f"colorchannelmixer=rr={rr:.4f}:gg=1:bb={bb:.4f},"
            f"eq=gamma={g:.3f}:contrast=1.04:saturation={sat},"
            "curves=all='0/0 0.06/0.045 0.5/0.5 0.94/0.955 1/1'")


def cmd_stats(edits, fresh=False):
    done = set()
    for e in edits:
        p = stats_path(e); out = read_stats(p)
        for c, ts in sample_times(e).items():
            n = clip_name(e, c); old = out.get(n)
            if (p, n) in done or (old and not fresh and old.get('light', e['light']) == e['light']):
                continue
            out[n] = dict(measure(proxy(e, c), sorted(ts), e['light']), light=e['light']); done.add((p, n))
            print(c, out[n])
        with open(p, 'w', encoding='utf-8') as f:
            json.dump(out, f, indent=1)


if __name__ == '__main__':
    cmd = sys.argv[1]; files = [f for f in sys.argv[2:] if f != '--fresh']
    edits = [load(f) for f in files]
    if cmd == 'stats':
        cmd_stats(edits, '--fresh' in sys.argv)
    elif cmd == 'show':
        for e in edits:
            for c in sample_times(e):
                print(c, chain(e, clip_name(e, c)))
