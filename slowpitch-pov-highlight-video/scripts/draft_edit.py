"""Draft an edit file from hits.py output, so play-finding starts from candidates instead of from zero.

  python3 draft_edit.py hits.json --name Kaunas_Slowpitch_Training_Dec07 --format landscape \
      --footage /mnt/user-data/uploads/DCIM/DJI_001 [--bpm 120] [--music music.wav] [--db 16] \
      [--pre 1.5] [--post 3.5] [--merge 6] > edit_draft.json  2> strips.sh

Every loud transient (bat crack, ball in glove) becomes a candidate. Transients closer than --merge s
belong to one play (contact -> catch -> throw), so the play runs from the first one - PRE to the last
one + POST. Each play carries "_hits" (the transients) and "_check": "TODO". strips.sh (stderr) holds
one `sheets.py strip` command per play, a second wider than the play on both sides.
hits.json may first go through listen.py (earshot's listening models): each play then also carries "_heard"
(what its hits sound like: bat / glove / cheer / voice / noise, with earshot's z) and "_cheer" when the team
cheered after it, and strips.sh gets a comment line with the same before each strip. Hints only: look at
every strip all the same.
Each play gets "outcome": "TODO": set it (hit / catch / throw / out / run) once the strip shows the play
WORKED, or move the play to the edit's "rejected" list with the reason (check.py refuses failed outcomes).

This is a DRAFT. Look at every strip, fix start/end (whole plays: through the catch AND the throw),
delete non-plays and "_" keys, then run check.py. Never send a preview built from an unchecked draft.
"""
import argparse, json, os, re, shlex, sys
from collections import Counter

ap = argparse.ArgumentParser(); ap.add_argument('hits')
ap.add_argument('--name', required=True); ap.add_argument('--format', default='landscape', choices=['landscape', 'short'])
ap.add_argument('--footage', default='/mnt/user-data/uploads/DCIM/DJI_001'); ap.add_argument('--bpm', type=float, default=120)
ap.add_argument('--music', default='music.wav'); ap.add_argument('--light', default='outdoor', choices=['outdoor', 'indoor'])
ap.add_argument('--db', type=float, default=0, help='ignore candidates quieter than this many dB over the median')
ap.add_argument('--pre', type=float, help='s before the first hit (default 1.5; Shorts 0.6: open on the peak)')
ap.add_argument('--post', type=float, default=3.5)
ap.add_argument('--merge', type=float, default=6.0)
a = ap.parse_args()
if a.pre is None:
    a.pre = 0.6 if a.format == 'short' else 1.5
SHEETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sheets.py').replace('\\', '/')
PY = shlex.quote(sys.executable.replace('\\', '/') or 'python')      # `python3` is a Store stub on the PC
NAME = re.compile(r'DJI_((\d{8})\d{6})_(\d{4})_D\.LRF$', re.I)



def heard_of(g):
    """'12.4 bat z3.1, 14.0 glove z2.6' from listen.py's tags (empty without them)"""
    return ', '.join(f"{h['t']:g} {h['sound']}" + (f" z{h['z'][h['sound']]:g}" if 'z' in h else '') for h in g if 'sound' in h)


with open(a.hits, encoding='utf-8') as f:
    hits = json.load(f)
timeline = []; strips = []
named = [m for m in map(NAME.match, hits) if m]
dates = {m.group(2) for m in named}; numbers = Counter(m.group(3) for m in named)      # a session can span days
for fname in sorted(hits):
    m = NAME.match(fname)
    if not m:
        print(f'# skipped {fname}: not a DJI_<datetime>_<NNNN>_D.LRF name', file=sys.stderr); continue
    clip = m.group(3) if numbers[m.group(3)] == 1 else f'{m.group(1)}_{m.group(3)}'      # same number on two days
    hs = [h for h in hits[fname] if h['db_over'] >= a.db or h.get('from') == 'cheer']
    groups = []
    for h in hs:
        if groups and h['t'] - groups[-1][-1]['t'] <= a.merge:
            groups[-1].append(h)
        else:
            groups.append([h])
    for g in groups:
        s = max(0.0, round(g[0]['t'] - a.pre, 2)); e = round(g[-1]['t'] + a.post, 2)
        play = {'clip': clip, 'start': s, 'end': e, 'outcome': 'TODO', '_hits': [h['t'] for h in g], '_check': 'TODO'}
        heard = heard_of(g)
        if heard:                                    # listen.py's tags: hints for the review, never a reason to cut
            play['_heard'] = heard
        cheer = max((h.get('cheer', 0) for h in g), default=0)
        if cheer:
            play['_cheer'] = cheer                   # the team cheered: a candidate for slowmo / label / teaser
        timeline.append(play)
        strips.append((f'# {clip} @{s:.1f}: {heard}' + (f', CHEER z{cheer:g}' if cheer else '') + '\n' if heard else '') +
                      f'{PY} {shlex.quote(SHEETS)} strip strip_{clip}_{s:.0f}.jpg '
                      + shlex.quote(f'{a.footage}/{fname}:{max(0, s - 1):.2f}:{e + 1:.2f}') + ' --step 0.25')

edit = {'name': a.name, 'rejected': [], 'title': a.name.replace('_', ' '), 'format': a.format, 'light': a.light, 'bpm': a.bpm,
        'sfx': True, 'footage_dir': a.footage, 'clip_glob': f'DJI_{next(iter(dates)) if len(dates) == 1 else ""}*_{{clip}}_D.LRF', 'music': {'wav': a.music, 'start': 0.0},
        'timeline': timeline}
if a.format == 'short':
    edit['titles'] = {'title': 'TITLE', 'sub': 'SUBTITLE', 'footer': 'KAUNAS SLOWPITCH', 'footer_sub': 'PLACE · DD . MM . YYYY',
                      'hook': '2-3 WORD HOOK'}
print(json.dumps(edit, indent=1))
print('\n'.join(strips), file=sys.stderr)
print(f'# {len(timeline)} candidate plays from {len(hits)} clips: check every strip before using them', file=sys.stderr)
