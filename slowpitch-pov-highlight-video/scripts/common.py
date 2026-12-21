"""Shared helpers: edit-file loading, beat plan, clip lookup, ffmpeg frame grabs, title drawing.

An edit file (JSON) describes one video. See references/edit_format.md.
"""
import glob, importlib.util, json, math, os, subprocess
# numpy / Pillow are imported inside the functions that need them, so load() also works in a bare
# bare Python (check.py) without the imaging modules.

FPS = 30000 / 1001                     # preview frame rate (the proxies are 29.97 fps)
RATES = {30: '30000/1001', 60: '60000/1001'}      # "fps" in an edit file -> exact rate of the FINAL
FINAL_FPS = 60                         # the originals are 59.94 fps; at 30 fast POV motion looked smeared (2026-12-20)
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


ANTON, POPPINS, POPPINS_M = 'Anton-Regular.ttf', 'Poppins-Regular.ttf', 'Poppins-Medium.ttf'
# colour roles (references/design.md): white type, a pale green tint for secondary lines, the house green for
# the rule (the accent owns that one role), a dark green-black plate for the Shorts hook.
WHITE = (255, 255, 255, 255)
TINT = (222, 245, 214, 255)
ACCENT = (60, 178, 90, 255)
PLATE = (12, 22, 15, 225)
GREEN = TINT                           # old name


NEGATIVE = {'drop', 'dropped', 'miss', 'missed', 'error', 'fumble', 'whiff', 'strikeout', 'foul', 'bad'}
LABEL_S = 1.8                          # play label on screen (s)
# Shorts safe zone (fractions of the frame YouTube's own UI covers on a phone: top 15 %, bottom 22 %, right 15 %;
# keep 5 % on the left). The top band is only covered at the corners (back / search / menu icons) and by the
# status bar, so centred titles may sit there; the bottom band (channel, title, sound) is covered across the
# width. Centred text stays inside the middle SAFE_W of the width, clear of the button column.
SAFE = {'top': 0.15, 'bottom': 0.22, 'left': 0.05, 'right': 0.15}
SAFE_W = 1 - 2 * SAFE['right']
CLASSIC_TOP = 330 / 1920               # classic Shorts: top of the 4:5 picture (header above, empty bar below)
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


def load(path, final=False):
    """Load an edit file and add the beat plan: t (s), beats, frames, start_f for every timeline entry.
    A play's length is measured in OUTPUT seconds (slow motion makes it longer, "fast" shorter).
    Previews are planned at 29.97 fps (the proxies' rate), finals (final=True: render.py assets, final.py) at the
    edit's "fps" (60 by default, or 30). The cuts sit at the same times in both, to within a frame."""
    with open(path, encoding='utf-8') as f:
        e = json.load(f)
    want = e.get('fps', FINAL_FPS)
    if want not in RATES:
        raise SystemExit(f'{path}: "fps" must be 60 or 30, not {want!r}')
    rate = RATES[want if final else 30]; fps = int(rate.split('/')[0]) / 1001
    e['_fps'], e['_rate'] = fps, rate
    for k in ('stabilise', 'stabilize'):                # on the edit = on every play that doesn't say otherwise
        if k in e:
            for it in e['timeline']:
                if not {'stabilise', 'stabilize'} & set(it):
                    it['stabilise'] = e[k]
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
        it['t'] = t; it['_fps'], it['_rate'] = fps, rate
        it['start_f'] = round(t * fps)
        it['frames'] = round((t + it['beats'] * beat) * fps) - it['start_f']
        if 'clip' in it:
            pc = pieces(it, it['frames'] / fps); it['_src_end'] = pc[-1][1] if pc else it['start']
        t += it['beats'] * beat
    e['total_frames'] = round(t * fps)
    e['duration'] = e['total_frames'] / fps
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
            mb = json.load(open(side, encoding='utf-8')).get('bpm')
            if mb and abs(mb - e['bpm']) > 0.01:
                errs.append(f"edit bpm {e['bpm']} does not match the music ({mb} BPM, {os.path.basename(side)})")
        start = m.get('start', 0.0); bar = 240.0 / e['bpm']
        if abs(start / bar - round(start / bar)) > 0.01:
            errs.append(f"music.start {start} is not on a bar line (bar = {bar:.3f} s)")
        if start + e['duration'] > duration(wav) + 0.01:
            errs.append(f"music too short: needs {start + e['duration']:.1f} s from {os.path.basename(wav)}, "
                        f"has {duration(wav):.1f} s (re-run music.py with more --seconds)")
    errs += sfx_errors(e)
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
        if len(proxies(e, clip)) > 1:
            errs.append(f"{where}: clip {clip} matches {len(proxies(e, clip))} files (same number on two days): "
                        f"put the date in clip_glob, or use the full \"YYYYMMDDHHMMSS_{clip}\" as the clip")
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


def sfx_errors(e):
    """The "sfx" key (transition stingers, sfx.py): true or {"level", "designs", "skip"}, and earshot installed."""
    s = e.get('sfx')
    if not s:
        return []
    import importlib.util
    roles = ('hit', 'hit_soft', 'whoosh', 'riser'); errs = []
    if importlib.util.find_spec('earshot') is None:
        errs.append('"sfx" needs earshot: pip install "earshot @ git+https://github.com/Leonxlnx/earshot@v1.0.0" (preflight.sh does it)')
    if s is not True:
        if not isinstance(s, dict):
            return errs + ['"sfx" must be true or {"level": dB, "designs": {role: id}, "skip": [roles]}']
        bad = [k for k in s if k not in ('level', 'designs', 'skip')]
        if bad:
            errs.append(f'sfx: unknown key(s) {", ".join(bad)} (level, designs, skip)')
        if not isinstance(s.get('level', 0), (int, float)) or not -20 <= s.get('level', 0) <= 10:
            errs.append('sfx.level is dB from -20 to 10')
        bad = [r for r in list(s.get('designs', {})) + list(s.get('skip', [])) if r not in roles]
        if bad:
            errs.append(f'sfx: unknown role(s) {", ".join(map(str, bad))} ({", ".join(roles)})')
    return errs


def play_errors(e, it, where):
    """Checks of the engagement keys on one play (outcome, teaser, speed, zoom, label, cx)."""
    errs = []; beat = 60.0 / e['bpm']
    oc = str(it.get('outcome', '')).lower()
    if oc in NEGATIVE:
        errs.append(f"{where}: outcome {oc!r}: move it to \"rejected\" with the reason, or set the outcome to \"kept\" if it "
                    f"is one of the few entertaining misses the user wants in")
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
        if r1 > it['end'] + 1e-6:
            errs.append(f"{where}: speed range {r0}-{r1} runs past `end` ({it['end']})")
        last = r1
    z = it.get('zoom')
    if z:
        if 'over' in z and (z['over'] <= 0 or z.get('at', 0) < 0):
            errs.append(f"{where}: zoom.over must be > 0 s and zoom.at >= 0 s")
        if ('over' in z or 'at' in z) and 'to' not in z:
            errs.append(f"{where}: zoom.at / zoom.over need zoom.to (the zoom to move to)")
        for k in ('z', 'to'):
            if k in z and not 1.0 <= z[k] <= 2.0:
                errs.append(f"{where}: zoom.{k} must be 1.0..2.0 (more is too soft even from 4K)")
        for k in ('x', 'y'):
            if not 0 <= z.get(k, 0.5) <= 1:
                errs.append(f"{where}: zoom.{k} is a fraction of the frame, 0..1")
    if not 0 <= it.get('cx', 0.5) <= 1:
        errs.append(f"{where}: cx (Short crop centre) is a fraction of the width, 0..1")
    o = stab_opts(it)
    if o:
        if not (importlib.util.find_spec('cv2') and importlib.util.find_spec('scipy')):
            errs.append(f"{where}: \"stabilise\" needs OpenCV: python -m pip install opencv-python-headless scipy")
        if not 2 <= o['max_zoom'] <= 25:
            errs.append(f"{where}: stabilise max_zoom 2..25 percent")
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
    kept = [it for it in e['timeline'] if it.get('outcome') == 'kept']
    if len(kept) > max(1, 0.15 * len(e['timeline'])):
        w.append(f'{len(kept)} plays are "kept" misses: keep them to a few, the good plays carry the video')
    for i, it in enumerate(tl):
        if 'clip' in it and not it.get('teaser') and 'outcome' not in it:
            w.append(f'timeline[{i}]: no outcome (hit / catch / throw / out / run): confirm it was a successful play')
        z = it.get('zoom') or {}; peak = max(z.get('z', 1.0), z.get('to', 1.0)) / (1 - it.get('crop', 0.0))
        if peak > 1.4:
            w.append(f'timeline[{i}]: {peak:.2f}x zoom: check the preview, the user found tight framing "too much closed in"')
        if len(str(it.get('label', '')).split()) > 3:
            w.append(f'timeline[{i}]: label over 3 words')
    return w


def _files(e, clip, folder, ext):
    """Files of a clip in a folder. clip = the 4-digit number, or "YYYYMMDDHHMMSS_NNNN" for exactly one file."""
    glb = f'DJI_{clip}_D.LRF' if len(clip) > 4 else e.get('clip_glob', 'DJI_*_{clip}_D.LRF').format(clip=clip)
    return sorted(glob.glob(os.path.join(folder, os.path.splitext(glb)[0] + (ext or os.path.splitext(glb)[1]))))


def proxies(e, clip):
    """Every proxy that matches a clip (more than one = the clip number is ambiguous; validate() refuses it)."""
    return _files(e, clip, e['footage_dir'], None)


def original(e, clip):
    """4K camera original of a clip (edit key originals_dir; default: the proxies' folder)."""
    d = e.get('originals_dir') or e['footage_dir']; hits = _files(e, clip, d, '.MP4')
    if not hits:
        raise FileNotFoundError(f'no 4K original of clip {clip} in {d}')
    return hits[0]


def proxy(e, clip):
    """Path of the LRF proxy for a clip (4-digit number, or "YYYYMMDDHHMMSS_NNNN")."""
    hits = proxies(e, clip)
    if not hits:
        raise FileNotFoundError(f"no proxy of clip {clip} in {e['footage_dir']}")
    return hits[0]


def zoom_at(it, t):
    """Zoom factor of a play t seconds into its segment (the same curve as render.play_graph)."""
    z = it.get('zoom')
    if not z:
        return 1.0
    z0 = z.get('z', 1.0); z1 = z.get('to', z0)
    if 'over' in z:
        p = min(1.0, max(0.0, (t - z.get('at', 0)) / z['over'])); p = p * p * (3 - 2 * p)
    else:
        p = min(1.0, max(0.0, t / max(1e-6, (it['frames'] - 1) / it['_fps'])))
    return z0 + (z1 - z0) * p


def framing(it, t):
    """ffmpeg crop filters that frame a still moment of a landscape play as it looks t seconds into its segment
    ("crop" and "zoom"). cards.py uses it so a dissolve meets the play
    with the same framing."""
    f = []; c = it.get('crop', 0.0); k = zoom_at(it, t); z = it.get('zoom') or {}
    if c:
        f.append(f'crop=iw*{1 - c}:ih*{1 - c}:iw*{c}:ih*{c / 2}')
    if k > 1.001:
        f.append(f"crop=iw/{k:.4f}:ih/{k:.4f}:max(0\\,min(iw-ow\\,iw*{z.get('x', 0.5):.4f}-ow/2)):"
                 f"max(0\\,min(ih-oh\\,ih*{z.get('y', 0.5):.4f}-oh/2))")
    return ','.join(f)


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


# ---- loudness (YouTube plays everything at -14 LUFS: louder is turned down, quieter stays quiet) -------------
LUFS = -14.0          # integrated loudness target of every mix
TP = -1.5             # true-peak target of the mix: the AAC encode adds a few tenths, so the file stays under TP_MAX
TP_MAX = -1.0         # true-peak ceiling of a finished file (qc.py)
LUFS_TOL = 1.0        # a finished file within +-1 LU of LUFS is on target (qc.py)


def _loudnorm_json(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace').stderr
    if '{' not in r:
        raise SystemExit('ffmpeg loudnorm failed:\n' + r[-800:])
    return json.loads(r[r.rindex('{'):r.rindex('}') + 1])


def measure_loudness(src, af=''):
    """Integrated loudness (LUFS), true peak (dBTP, 4x oversampled) and LRA of src's first audio stream
    after the filter chain af. {'I': .., 'TP': .., 'LRA': .., 'thresh': ..}; I is -inf for silence."""
    m = _loudnorm_json(['ffmpeg', '-hide_banner', '-nostdin', '-i', src, '-map', '0:a:0', '-vn', '-af',
                        (af + ',' if af else '') + f'loudnorm=I={LUFS}:TP={TP}:LRA=11:print_format=json', '-f', 'null', '-'])
    return {'I': float(m['input_i']), 'TP': float(m['input_tp']), 'LRA': float(m['input_lra']),
            'thresh': float(m['input_thresh'])}


def loudnorm(src, out, out_args, af='', lufs=LUFS, tp=TP, _depth=0):
    """Two-pass EBU R128 loudness normalisation of src's audio (after the filter chain af) to `lufs` LUFS with
    the true peak at or under `tp` dBTP; ffmpeg writes `out` with out_args (codec, maps, ...).
    Pass 1 measures, pass 2 applies ONE fixed gain (loudnorm linear mode: no pumping on the drops).
    ffmpeg only keeps linear mode when that gain leaves the true peak under tp and the measured LRA is under
    the LRA target; otherwise it silently switches to dynamic compression and misses the target (a quiet
    library track with sharp drum hits). So: the LRA target is raised to the track's own LRA, and when the gain
    would push the peaks over tp, a transparent look-ahead limiter (alimiter, delay compensated) first
    shaves just those peaks, re-measured until the gain fits. The written file is measured again, and written
    once more with a lower peak target if resampling or the encoder lifted its true peak over tp.
    Returns {'I', 'TP' (of the written file), 'mode' ('linear' / 'dynamic'), 'limited' (dB of peak shaved)}."""
    pre = af; peak0 = None
    for _ in range(5):
        m = measure_loudness(src, pre)
        if m['I'] == float('-inf'):
            raise SystemExit(f'{src}: the audio is silent, nothing to normalise')
        peak0 = m['TP'] if peak0 is None else peak0
        gain = lufs - m['I']; over = m['TP'] + gain - tp
        if over <= 0:
            break
        # limiter ceiling in the input's own level, so that +gain lands the peaks under tp (0.3 dB spare for the
        # true peak; the limiter runs at 4x the sample rate, so it catches the peaks between samples too).
        # Limiting lowers the loudness a little, so measure again.
        ceil = min(0.0, max(m['TP'] - over - 0.3, -23.5))             # alimiter's range is 0.0625..1 (-24 dB)
        pre = (af + ',' if af else '') + (f'aresample=192000,alimiter=limit={10 ** (ceil / 20):.5f}:attack=5:release=60:'
                                          'level=disabled:latency=1')
    shaved = max(0.0, peak0 - m['TP'])
    lra = min(50.0, max(11.0, m['LRA'] + 1.0))
    chain = ((pre + ',') if pre else '') + (
        f"loudnorm=I={lufs}:TP={tp}:LRA={lra:g}:measured_I={m['I']}:measured_TP={m['TP']}:measured_LRA={m['LRA']}:"
        f"measured_thresh={m['thresh']}:offset=0:linear=true:print_format=json")
    r = _loudnorm_json(['ffmpeg', '-hide_banner', '-nostdin', '-y', '-i', src, '-af', chain, *out_args, out])
    got = measure_loudness(out)          # the written file: resampling / the encoder can lift the peaks again
    res = {'I': got['I'], 'TP': got['TP'], 'mode': r['normalization_type'], 'limited': round(shaved, 1)}
    if got['TP'] > tp + 0.1 and _depth < 2:      # aim lower by the overshoot and write it again
        return loudnorm(src, out, out_args, af, lufs, tp - (got['TP'] - tp) - 0.2, _depth + 1)
    if res['mode'] != 'linear':
        print(f"WARNING loudness: ffmpeg fell back to dynamic normalisation for {os.path.basename(out)} "
              f"({res['I']:.1f} LUFS, {res['TP']:.1f} dBTP)")
    return res


# ---- stabilisation ("stabilise": true on a play, or on the whole edit; steady.py does the work) ---------------

def stab_opts(it):
    """A play's stabilisation settings, or None. "stabilise": true, or {"max_zoom": percent the frame may be enlarged
    to hide the moving edges (default 18; how much is used depends on the shake)}. "stabilize" is accepted too."""
    s = it.get('stabilise', it.get('stabilize'))
    if not s:
        return None
    return {'max_zoom': float(s.get('max_zoom', 18)) if isinstance(s, dict) else 18.0}


def font(kind, size, weight=800):
    """kind: "anton" (display: titles, labels, hook), "poppins" (Regular), "poppins-medium" (secondary lines on
    video: one weight step up for light text on dark). "dms" is an old name for poppins-medium."""
    from PIL import ImageFont
    files = {'anton': (ANTON,), 'poppins': (POPPINS,), 'poppins-medium': (POPPINS_M, POPPINS), 'dms': (POPPINS_M, POPPINS)}[kind]
    for name in files:
        try:
            return ImageFont.truetype(find_font(name), size)
        except SystemExit:
            continue
    # stand-ins so a preview still renders without the fonts (Windows); cards.py condenses Impact
    # towards Anton. Install the real fonts (preflight.sh) before the final.
    for alt in (('impact.ttf',) if kind == 'anton' else ('Poppins-SemiBold.ttf', 'segoeuib.ttf', 'arial.ttf', 'DejaVuSans.ttf')):
        for d in FONT_DIRS:
            if os.path.exists(os.path.join(d, alt)):
                return ImageFont.truetype(os.path.join(d, alt), size)
    raise SystemExit(f'font {files[0]} not found: run scripts/preflight.sh first')


# ---- drawing (design system: references/design.md) ---------------------------------------------------------

def ink(s, kind, cap, track=0.0, fill=WHITE, shadow=0.55):
    """Sprite of one line of text sized by its capital height (px), letter-spaced by track (em), with a soft
    offset drop shadow (never a hard offset copy). Returns (rgba, pad, w, h): (w, h) is the ink box and the
    sprite extends pad px beyond it on every side, so the ink's top-left corner is at (x - pad, y - pad)."""
    from PIL import Image, ImageFilter
    f = _sized(kind, cap); m = _mask(s, f, track * f.size)
    r = max(2, round(cap * 0.08)); pad = r * 4
    im = Image.new('RGBA', (m.width + 2 * pad, m.height + 2 * pad), (0, 0, 0, 0))
    if shadow:
        sm = Image.new('L', im.size, 0); sm.paste(m, (pad + r // 2, pad + r))
        sm = sm.filter(ImageFilter.GaussianBlur(r)).point(lambda v: int(v * shadow))
        im.paste((0, 0, 0, 255), (0, 0, im.width, im.height), sm)
    im.paste(fill, (pad, pad, pad + m.width, pad + m.height), m)
    return im, pad, m.width, m.height


def put(im, sp, x, y, align='l'):
    """Composite an ink() sprite with its ink box at x (left / centre / right edge, align l / c / r) and top y."""
    x = x - sp[2] / 2 if align == 'c' else (x - sp[2] if align == 'r' else x)
    im.alpha_composite(sp[0], (round(x - sp[1]), round(y - sp[1])))


def rule(im, x, y, w, h, align='l', col=ACCENT):
    """The house green rule (the one motif every title, label and thumbnail shares)."""
    from PIL import ImageDraw
    x = x - w / 2 if align == 'c' else (x - w if align == 'r' else x)
    ImageDraw.Draw(im).rectangle((round(x), round(y), round(x + w), round(y) + max(2, round(h)) - 1), fill=col)


def scrim(im, cx, cy, rx, ry, alpha):
    """Soft elliptical shade behind text on raw footage, so white type reads over a bright sky (>= 3:1)."""
    import numpy as np
    from PIL import Image
    W, H = im.size; yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d2 = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
    a = alpha * np.exp(-2.2 * d2) * 255              # gaussian falloff: no visible edge on a flat sky
    sh = Image.new('RGBA', (W, H), (0, 0, 0, 0)); sh.putalpha(Image.fromarray(a.astype(np.uint8)))
    return Image.alpha_composite(im, sh)


def band(im, y0, y1, alpha, down=True):
    """Vertical gradient shade from y0 (alpha) to y1 (clear), for top marks and thumbnail titles."""
    import numpy as np
    from PIL import Image
    W, H = im.size; y = np.arange(H, dtype=np.float32)
    k = np.clip((y - y0) / (y1 - y0), 0, 1); a = alpha * 0.5 * (1 + np.cos(np.pi * k)) * 255   # no visible knee
    a[(y < y0) if down else (y > y0)] = alpha * 255
    sh = Image.new('RGBA', (W, H), (0, 0, 0, 0)); sh.putalpha(Image.fromarray(np.repeat(a[:, None], W, 1).astype(np.uint8)))
    return Image.alpha_composite(im, sh)


def stack(im, lines, x, y, align='c', gap=None):
    """Draw sprites top-down from y; lines = [(sprite, gap_above_px)]. Returns the bottom y."""
    for sp, g in lines:
        y += g; put(im, sp, x, y, align); y += sp[3]
    return y


def short_overlay(e, W, H, path):
    """Titles for a vertical Short, drawn at any 9:16 size (layout designed at 1080x1920).
    layout "classic" (default, the Warsaw look): KAUNAS SLOWPITCH mark, title, sub · footer_sub and the rule, all
    in the top bar above the picture; the bottom bar is left empty for YouTube's own title and channel line. layout "full": the picture fills the screen; a small KAUNAS SLOWPITCH mark + sub at the top
    centre on a soft top shade, below YouTube's own top buttons and clear of the right-hand button column and
    the bottom caption area."""
    from PIL import Image
    K = H / 1920; T = e.get('titles', {}); sub = T.get('sub', '').upper()
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    if e.get('layout') == 'full':
        im = band(im, H * 0.08, H * 0.34, 0.6)
        mark = ink(T.get('footer', 'KAUNAS SLOWPITCH').upper(), 'anton', 50 * K, 0.04, (255, 255, 255, 240))
        lines = [(mark, 0)]
        if sub:
            lines.append((ink(sub, 'poppins-medium', 26 * K, 0.16, TINT), 24 * K))
        stack(im, lines, W / 2, 168 * K)
        im.save(path); return
    # classic: everything to be read sits in the header, above the picture. The bottom bar stays empty: on a
    # phone YouTube's channel name, title and sound line cover it (references/design.md, safe zones).
    def fit(sp, f):                                  # shrink a line that would run under the corner icons
        return sp if sp[2] <= W * SAFE_W else f(W * SAFE_W / sp[2])
    brand = T.get('footer', 'KAUNAS SLOWPITCH').upper()
    lines = [(fit(ink(brand, 'anton', 34 * K, 0.06), lambda k: ink(brand, 'anton', 34 * K * k, 0.06)), 0)]
    title = T.get('title', '').upper()
    lines.append((fit(ink(title, 'anton', 100 * K, 0.03), lambda k: ink(title, 'anton', 100 * K * k, 0.03)), 26 * K))
    line3 = ' · '.join(x for x in (sub, T.get('footer_sub', '').upper()) if x)
    if line3:
        tr = 0.14 if len(line3) < 20 else 0.08
        lines.append((fit(ink(line3, 'poppins-medium', 26 * K, tr, TINT),
                          lambda k: ink(line3, 'poppins-medium', 26 * K * k, tr, TINT)), 28 * K))
    y = stack(im, lines, W / 2, 58 * K)
    rule(im, W / 2, y + 22 * K, 140 * K, 6 * K, 'c')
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
    """Transparent full-frame PNG with a play label ("DIVING CATCH": Anton + the green rule on a soft shade) or,
    for kind="hook", the Shorts text hook of the first seconds (Anton on a solid dark plate, the loudest text in
    the video). Animated by render.play_graph (labels slide in, everything fades out quickly)."""
    from PIL import Image, ImageDraw
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    s = text.upper(); short = e['format'] == 'short'; full = e.get('layout') == 'full'
    if kind == 'hook':
        K = H / 1920; cap = (100 if full else 88) * K
        sps = [ink(l, 'anton', cap, 0.02, shadow=0) for l in _wrap(s, 16)]
        wide = max(sp[2] for sp in sps) + 88 * K
        if wide > W * SAFE_W:                       # the plate stays clear of YouTube's right-hand buttons
            cap *= W * SAFE_W / wide; sps = [ink(l, 'anton', cap, 0.02, shadow=0) for l in _wrap(s, 16)]
        lead = cap * 0.42; rg = cap * 0.40; rh = 7 * K; px, py = 44 * K, 40 * K
        bw = max(sp[2] for sp in sps) + 2 * px
        bh = sum(sp[3] for sp in sps) + lead * (len(sps) - 1) + rg + rh + 2 * py
        y0 = H * e.get('titles', {}).get('hook_y', 0.20)   # inside the picture, under the header; move it off the ball
        ImageDraw.Draw(im).rounded_rectangle(((W - bw) / 2, y0, (W + bw) / 2, y0 + bh), radius=12 * K, fill=PLATE)
        y = stack(im, [(sp, 0 if i == 0 else lead) for i, sp in enumerate(sps)], W / 2, y0 + py)
        rule(im, W / 2, y + rg, 120 * K, rh, 'c')
        im.save(path); return
    if short:
        K = H / 1920; sp = ink(s, 'anton', 86 * K, 0.02); y = H * (0.585 if full else 0.69)
        if sp[2] > W * SAFE_W:                      # a long label shrinks rather than run under the buttons
            sp = ink(s, 'anton', 86 * K * W * SAFE_W / sp[2], 0.02)
        im = scrim(im, W / 2, y + sp[3] * 0.75, W * 0.9, sp[3] * 2.6, 0.45)
        put(im, sp, W / 2, y, 'c'); rule(im, W / 2, y + sp[3] + 26 * K, 120 * K, 6 * K, 'c')
    else:
        K = H / 1080; sp = ink(s, 'anton', 92 * K, 0.02); x = W * 0.055; y = H * 0.72
        im = scrim(im, x + sp[2] * 0.4, y + sp[3] * 0.75, sp[2] * 0.9 + 300 * K, sp[3] * 2.6, 0.55)
        put(im, sp, x, y); rule(im, x + 2 * K, y + sp[3] + 22 * K, W * 0.06, 5 * K)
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
