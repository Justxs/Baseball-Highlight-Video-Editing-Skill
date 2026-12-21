"""Listen to hits.py's candidates with earshot's listening models: bat crack, ball in glove, cheer, voices or noise.

  python listen.py hits.json CLIP1.LRF [CLIP2.LRF ...] [--no-cheers] > heard.json

hits.py finds every loud click; many are not plays (a ball dropped on the floor, a bag zipped, wind, someone
talking next to the camera). This adds to every candidate what it sounds like, and finds cheers, so the strips
can be read best-first and the best plays (the ones the team cheered) stand out:
  "sound": "bat" | "glove" | "cheer" | "voice" | "noise"   the description that fits the 1 s around the hit best
  "z": {"bat": 3.4, "glove": 1.2, ...}                     earshot's calibrated z per description (>= 3 strong,
                                                           2.5 plausible, 2 weak)
  "action": true                                           a bat or glove sound at z >= 2
  "cheer": 2.9                                             the strongest cheer starting within 6 s after the hit
A cheer with no candidate in the 6 s before it becomes a candidate of its own ("from": "cheer", 2 s before the
cheer starts): a play the click detector missed (a quiet catch the team shouted about).
The output is hits.json with these keys added, so draft_edit.py reads it as it is (it copies them into the
draft as "_heard" and marks plays with a cheer). Nothing is dropped: these are hints for the review, never a
reason to leave a play out unseen (preference 1).

Needs earshot with the listen extra: pip install "earshot[listen] @ git+https://github.com/Leonxlnx/earshot@v1.0.0"
(torch: install the CPU build first, pip install torch --index-url https://download.pytorch.org/whl/cpu).
The two listening models (CLAP + an AudioSet tagger, about 1.1 GB to download, 2.2 GB on disk) download on the
first call: ask the user first, then `earshot doctor --fetch`. Loading them takes ~20-40 s per run; then a clip
takes a few seconds. Runs on the CPU (no GPU needed).
"""
import argparse, json, os, subprocess, sys, tempfile

QUERIES = {          # what each candidate is compared with (plain words work best with CLAP)
    'bat': 'a baseball bat hitting a ball, a sharp crack',
    'glove': 'a ball caught in a leather baseball glove, a short pop',
    'cheer': 'people cheering and shouting',
    'voice': 'people talking',
    'noise': 'wind noise and handling noise on a camera microphone',
}
ACTION = ('bat', 'glove')
ACTION_Z = 2.0       # earshot's "weak" verdict and above
CHEER_Q = 'a group of people cheering and shouting'
CHEER_Z = 2.5        # "plausible" and above
CHEER_AFTER = 6.0    # a cheer this soon after a hit belongs to its play
WIN = (-0.2, 0.8)    # seconds around a hit that are listened to


def wav_of(src, td):
    """the clip's audio as 48 kHz mono WAV (earshot reads it directly; .LRF is not a name it knows)"""
    out = os.path.join(td, os.path.splitext(os.path.basename(src))[0] + '.wav')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-vn', '-ac', '1', '-ar', '48000', out], check=True)
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('hits'); ap.add_argument('srcs', nargs='+')
    ap.add_argument('--no-cheers', action='store_true', help='only tag the candidates, do not search for cheers')
    a = ap.parse_args()
    try:
        from earshot import api, vocab
        v = vocab.get()
    except ImportError as x:
        sys.exit(f'listen.py needs earshot with the listen extra: {x}\n'
                 'pip install "earshot[listen] @ git+https://github.com/Leonxlnx/earshot@v1.0.0"')
    hits = json.load(open(a.hits, encoding='utf-8')); names = list(QUERIES); Q = v.embed_text([QUERIES[k] for k in names])
    by_name = {os.path.basename(s): s for s in a.srcs}
    with tempfile.TemporaryDirectory() as td:
        for fname in sorted(hits):
            src = by_name.get(fname)
            if src is None:
                print(f'# {fname}: not among the clips given, left as it is', file=sys.stderr); continue
            wav = wav_of(src, td); hs = hits[fname]
            dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', wav],
                                       capture_output=True, text=True).stdout or 0)
            if hs:
                rngs = [(max(0.0, h['t'] + WIN[0]), min(dur, h['t'] + WIN[1])) for h in hs]
                Z = v.calibrate(vocab.embed_files([wav] * len(hs), ranges=rngs), Q)['z_q']
                for h, z in zip(hs, Z):
                    zz = {k: round(float(x), 2) for k, x in zip(names, z)}
                    best = max(zz, key=zz.get)
                    h.update(sound=best, z=zz, action=best in ACTION and zz[best] >= ACTION_Z)
            n_new = 0
            if not a.no_cheers and dur > 1.5:
                r = api.find(wav, CHEER_Q, top=12)
                cheers = [c for c in r['segments'] if c['z'] >= CHEER_Z]
                for c in cheers:
                    near = [h for h in hs if 0 <= c['start'] - h['t'] <= CHEER_AFTER]
                    for h in near:
                        h['cheer'] = max(h.get('cheer', 0), round(float(c['z']), 2))
                    if not near:
                        hs.append({'t': round(max(0.0, c['start'] - 2.0), 2), 'db_over': 0.0, 'from': 'cheer',
                                   'sound': 'cheer', 'cheer': round(float(c['z']), 2), 'action': False}); n_new += 1
                hs.sort(key=lambda h: h['t'])
            n_act = sum(1 for h in hs if h.get('action')); n_ch = sum(1 for h in hs if h.get('cheer'))
            print(f'# {fname}: {len(hs)} candidates, {n_act} bat/glove, {n_ch} with a cheer'
                  + (f', {n_new} from cheers alone' if n_new else ''), file=sys.stderr)
    print(json.dumps(hits, indent=1))


if __name__ == '__main__':
    main()
