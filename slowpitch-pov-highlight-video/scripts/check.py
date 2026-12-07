"""Check edit files before rendering (render.py runs the same checks and refuses to start on errors).

  python3 check.py EDIT.json [EDIT2.json ...]

Checks: format, Short length cap (`max_seconds`, default 60 s for Shorts), bpm matches the music's
sidecar JSON (written by music.py), music.start on a bar line and the track long enough, every clip
found, every segment (including the round-up to whole beats) inside its source clip, card clips found.
Prints each video's plan (segments, beats, length) so the timing can be read before a render.
"""
import sys
from common import load, validate

bad = 0
for f in sys.argv[1:]:
    e = load(f); beat = 60.0 / e['bpm']
    print(f"{e['name']}: {e['format']}, {e['bpm']} BPM, {len(e['timeline'])} entries, {e['duration']:.2f} s, {e['total_frames']} frames")
    for i, it in enumerate(e['timeline']):
        if 'card' in it:
            print(f"  {i:2d} card  {it['card'].get('title', '')!r:32} {it['beats']:3d} beats  @{it['t']:6.2f}s")
        else:
            run = it['beats'] * beat - (it['end'] - it['start'])
            print(f"  {i:2d} {it['clip']}  {it['start']:7.2f}-{it['end']:7.2f}  {it['beats']:3d} beats  @{it['t']:6.2f}s  (+{run:.2f}s after end)")
    errs = validate(e)
    for x in errs:
        print('  ERROR', x)
    print('  OK' if not errs else f'  {len(errs)} problem(s)')
    bad += len(errs)
sys.exit(1 if bad else 0)
