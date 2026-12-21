"""Transition stingers (whooshes, hits, risers), made fresh for every video with earshot and mixed under the music.

  python sfx.py EDIT.json [--fresh] [--audition OUT.wav]      # plan + takes (render.py does this by itself)

Turned on per edit file with "sfx": true (draft_edit.py writes it), or a dict:
  {"level": 0,                         # dB added to every stinger (-3 = quieter, +2 = louder)
   "designs": {"whoosh": "whoosh/fast"},   # pin a role to an earshot design instead of a random pick
   "skip": ["riser"]}                  # roles to leave out: hit, hit_soft, whoosh, riser
Where they go (cue times come from the beat plan, so they land exactly on the cuts):
  landscape  a card after a play (the opening card after the cold open, a section card): a riser that swells
             into the title and a hit as its first line rises; a card that opens the video: the hit only.
             Card -> play: a whoosh on the dissolve. Closing card: a whoosh on the dissolve in, a soft hit as the
             title rises. Cold open: a whoosh on each cut between teasers. No sound on ordinary play-to-play cuts.
  short      a hit on the first frame (under the hook; it also marks the loop), a whoosh on every cut.
Fresh each time: every video gets its own design per role (a random pick from the pool below) and a new take
(seed) for every cue, so no two videos share the same stock sounds. The takes are kept in sfx/<name>/
next to the edit file with sfx.json (designs, seeds), so the preview and the final use the same sounds and a
re-render after an edit reuses them; --fresh rolls new designs and takes.
Each take's loudest moment is lined up on its cue. Levels are relative to the music's own loudness (REL below:
a hit sits just under the music, whooshes and risers well under) and follow the music around each cue (a quiet
intro gets a quieter whoosh than a drop); then render.py normalises the whole mix to -14 LUFS / -1 dBTP as before.
Needs earshot (no model, no network: pip install "earshot @ git+https://github.com/Leonxlnx/earshot@v1.0.0",
preflight.sh does it).
"""
import argparse, json, os, random, subprocess, sys
import numpy as np
from common import load, FPS, measure_loudness

SR = 48000
POOLS = {        # earshot designs per role: film / motion-design sounds that sit well under music
    'hit': ['slam/title', 'cut_hit/kick', 'cut_hit/punch', 'cut_hit/sub', 'impact/suck', 'boom/short'],
    'hit_soft': ['boom/deep', 'cut_hit/sub', 'hit/drop', 'cut_hit/air'],
    'whoosh': ['whoosh/fast', 'whoosh/soft', 'whoosh/sweep', 'whoosh_fast/crisp', 'whoosh_big/thump_airy', 'whoosh/blade'],
    'riser': ['rise/air', 'rise/reverse', 'rise/breath', 'riser/build', 'riser/rush', 'pro_riser/air_gate'],
}
REL = {'hit': -3.0, 'hit_soft': -6.0, 'whoosh': -6.0, 'riser': -7.0}   # dB against the music's integrated loudness
LOCAL_S = 1.5                         # the music within +-1.5 s of a cue sets how loud it is around the cue ...
FOLLOW = (-6.0, 3.0)                  # ... and moves the stinger by that much against the whole excerpt, within these dB
TAKE_LUFS = -14.0                     # every take is rendered at this momentary-max loudness (peak <= -1 dBFS)
CARD_DISSOLVE = {'still': 20, 'footage': 12}      # frames, as cards.py


def opts(e):
    s = e.get('sfx')
    if not s:
        return None
    s = {} if s is True else dict(s)
    s.setdefault('level', 0.0); s.setdefault('designs', {}); s.setdefault('skip', [])
    return s


def cues(e):
    """[(time s, role)] for the timeline: where each stinger's loudest moment lands."""
    from cards import text_start
    tl = e['timeline']; out = []; beat = 60.0 / e['bpm']
    if e['format'] == 'short':
        plays = [it for it in tl if 'clip' in it]
        if plays:
            out.append((0.0, 'hit'))
        out += [(it['t'], 'whoosh') for it in plays[1:]]
        return out
    for i, it in enumerate(tl):
        prv = tl[i - 1] if i else None
        if 'card' in it:
            c = it['card']; dis = CARD_DISSOLVE['still' if c.get('still') else 'footage'] / FPS
            outro = i == len(tl) - 1                               # the closing card
            ts = it['t'] + text_start(tl, i)                       # the title's first line starts to rise
            if outro and prv is not None:
                out += [(it['t'] + dis / 2, 'whoosh'), (ts, 'hit_soft')]
            elif outro:
                out.append((ts, 'hit_soft'))
            else:
                if prv is not None and 'clip' in prv:
                    out.append((ts, 'riser'))                      # swells across the cut into the title
                out.append((ts, 'hit'))
                if i + 1 < len(tl) and 'clip' in tl[i + 1]:
                    out.append((it['t'] + it['beats'] * beat - dis / 2, 'whoosh'))   # the dissolve into the play
        elif prv is not None and prv.get('teaser') and it.get('teaser'):
            out.append((it['t'], 'whoosh'))
    return sorted(out)


def _rms_db(x):
    return 20 * np.log10(np.sqrt(np.mean(np.square(x, dtype=np.float64))) + 1e-9) if len(x) else -90.0


def _peak(x):
    """time (s) of the loudest 5 ms of a take: what lines up on the cue"""
    m = np.abs(x).max(axis=1) if x.ndim > 1 else np.abs(x)
    w = SR // 200; n = len(m) // w
    return float(np.argmax(m[:n * w].reshape(n, w).max(axis=1)) * w / SR) if n else 0.0


def decode(src, af='', sr=SR):
    a = ['-af', af] if af else []
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', src, *a, '-ac', '2', '-ar', str(sr), '-f', 'f32le', '-'],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


def write(x, path):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', '-', '-c:a', 'pcm_f32le', path],
                   input=np.ascontiguousarray(x, np.float32).tobytes(), check=True)


def takes(e, fresh=False, quiet=False):
    """Make (or reuse) a take for every cue. Returns [{t, role, file, peak, seed, design}]."""
    o = opts(e)
    if o is None:
        return []
    try:
        from earshot import api
    except ImportError:
        raise SystemExit('"sfx" needs earshot: pip install "earshot @ git+https://github.com/Leonxlnx/earshot@v1.0.0" '
                         '(preflight.sh installs it), or remove "sfx" from the edit file')
    d = os.path.join(e['_dir'], 'sfx', e['name']); os.makedirs(d, exist_ok=True)
    meta_p = os.path.join(d, 'sfx.json')
    meta = {} if fresh or not os.path.exists(meta_p) else json.load(open(meta_p, encoding='utf-8'))
    rng = random.Random()                         # fresh per video: no fixed seed
    designs = meta.setdefault('designs', {}); tk = meta.setdefault('takes', {})
    beat = 60.0 / e['bpm']; out = []; count = {}
    for t, role in cues(e):
        if role in o['skip']:
            continue
        want = o['designs'].get(role)
        if want and designs.get(role) != want:              # a pinned design: drop the role's old takes
            designs[role] = want
            for old in [k for k in tk if k.startswith(role + '_')]:
                del tk[old]
        designs.setdefault(role, rng.choice(POOLS[role]))
        k = count.get(role, 0); count[role] = k + 1; key = f'{role}_{k:02d}'
        info = tk.get(key)
        if not info or not os.path.exists(os.path.join(d, info['file'])):
            seed = rng.randrange(1, 2 ** 31 - 1); f = f'{key}.wav'
            dur = min(2.0, max(0.9, 2 * beat)) if role == 'riser' else None      # riser: about two beats
            r = api.make(sound=designs[role], out=os.path.join(d, f), seed=seed, lufs=TAKE_LUFS, dur=dur)
            got = r['files'][0]
            if os.path.abspath(got) != os.path.abspath(os.path.join(d, f)):
                os.replace(got, os.path.join(d, f))
            info = tk[key] = {'file': f, 'seed': seed, 'design': designs[role],
                              'peak': round(_peak(decode(os.path.join(d, f))), 4)}
        out.append({'t': t, 'role': role, **info, 'path': os.path.join(d, info['file'])})
    json.dump(meta, open(meta_p, 'w', encoding='utf-8'), indent=1)
    if not quiet:
        print(f"sfx: {len(out)} stingers ({', '.join(f'{r} {designs[r]}' for r in sorted(count) if r in designs)}) in {d}")
    return out


def mix(e, src, start, dur, out_wav, fresh=False):
    """The music excerpt [start, start + dur) of src with the stingers laid on their cues, written unnormalised as
    float WAV (render.py normalises it). Returns the number of stingers."""
    tk = takes(e, fresh)
    o = opts(e); af = f'atrim={start}:{start + dur},asetpts=PTS-STARTPTS'
    m = decode(src, af)
    n = int(round(dur * SR))
    m = np.pad(m, ((0, max(0, n - len(m))), (0, 0)))[:n]
    lm = measure_loudness(src, af)['I']
    music_db = _rms_db(m)
    for c in tk:
        x = decode(c['path'])
        # follow the music around the cue: a quiet intro gets a quieter whoosh, a drop a slightly louder one
        j = int(c['t'] * SR); local = _rms_db(m[max(0, j - int(LOCAL_S * SR)):j + int(LOCAL_S * SR)])
        follow = min(FOLLOW[1], max(FOLLOW[0], local - music_db))
        g = 10 ** ((lm - TAKE_LUFS + REL[c['role']] + follow + o['level']) / 20)
        i0 = int(round((c['t'] - c['peak']) * SR))                    # loudest moment on the cue
        a = max(0, -i0); b = min(len(x), n - i0)
        if b > a:
            m[i0 + a:i0 + b] += g * x[a:b]
    write(m, out_wav)
    return len(tk)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('edit')
    ap.add_argument('--fresh', action='store_true', help='new designs and takes for this video')
    ap.add_argument('--audition', help='write the music excerpt with the stingers (normalised) to this WAV')
    a = ap.parse_args()
    e = load(a.edit)
    if not opts(e):
        sys.exit('no "sfx" in the edit file: add "sfx": true')
    for c in takes(e, a.fresh):
        print(f"  {c['t']:7.2f}s  {c['role']:8} {c['design']:24} seed {c['seed']}")
    if a.audition:
        from render import music
        music(e, a.audition, ['-c:a', 'pcm_s16le'])
