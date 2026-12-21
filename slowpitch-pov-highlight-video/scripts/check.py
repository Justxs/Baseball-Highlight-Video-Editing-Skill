"""Check edit files before rendering (render.py runs the same checks and refuses to start on errors).

  python3 check.py EDIT.json [EDIT2.json ...]

Checks: format, Short length cap (`max_seconds`, default 60 s for Shorts), bpm matches the music's
sidecar JSON (written by music.py), music.start on a bar line and the track long enough, every clip
found, every segment (including the round-up to whole beats) inside its source clip, card clips found.
Also: no failed plays (outcome drop / miss / ...), no leftover TODO drafts, explicit beats never stop a play
before `end` (teasers excepted), speed ranges, zoom, cx and stabilise settings in range (and OpenCV when a
play is stabilised).
Prints each video's plan (segments, beats, length, slow motion / speed-up / zoom / label) so the timing can
be read before a render, then WARN lines: engagement advice that does not block the render (no cold open,
back-to-back cards, short closing card, few slow-motion moments, no Shorts hook, a Short that does not
loop on a bar line, plays without an outcome). With "sfx" on, the stinger cues (sfx.py) are listed too.
"""
import sys
from common import FINAL_FPS, load, validate, warnings, speed_ranges, stab_opts

bad = 0
for f in sys.argv[1:]:
    e = load(f); beat = 60.0 / e['bpm']
    print(f"{e['name']}: {e['format']}, {e['bpm']} BPM, {len(e['timeline'])} entries, {e['duration']:.2f} s, preview {e['total_frames']} frames, "
          f"final {load(f, final=True)['total_frames']} at {e.get('fps', FINAL_FPS)} fps")
    for i, it in enumerate(e['timeline']):
        if 'card' in it:
            print(f"  {i:2d} card  {it['card'].get('title', '')!r:32} {it['beats']:3d} beats  @{it['t']:6.2f}s")
        else:
            run = it['beats'] * beat - it['_content']
            extra = ''.join([' TEASER' if it.get('teaser') else '', f" [{it['outcome']}]" if it.get('outcome') else ''] +
                            [f' {f:g}x {a:.2f}-{b:.2f}' for a, b, f in speed_ranges(it)] +
                            [f" zoom {it['zoom'].get('z', 1):g}" + (f"->{it['zoom']['to']:g}" if 'to' in it['zoom'] else '') if it.get('zoom') else '',
                             f" \"{it['label']}\"" if it.get('label') else '',
                             ' STAB' if stab_opts(it) else ''])
            print(f"  {i:2d} {it['clip']}  {it['start']:7.2f}-{it['end']:7.2f}  {it['beats']:3d} beats  @{it['t']:6.2f}s  (+{run:.2f}s after end){extra}")
    if e.get('sfx'):
        from sfx import cues
        cs = cues(e); skip = e['sfx'].get('skip', []) if isinstance(e['sfx'], dict) else []
        print('  sfx: ' + (', '.join(f'{r}@{t:.2f}s' for t, r in cs if r not in skip) or 'no cues'))
    errs = validate(e)
    for x in errs:
        print('  ERROR', x)
    for x in warnings(e):
        print('  WARN ', x)
    if e.get('rejected'):
        print(f"  {len(e['rejected'])} play(s) left out: send `sheets.py rejects` with the preview so a wrong call is caught")
    print('  OK' if not errs else f'  {len(errs)} problem(s)')
    bad += len(errs)
sys.exit(1 if bad else 0)
