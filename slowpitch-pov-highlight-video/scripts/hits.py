"""Find candidate action moments from the camera's own audio (bat crack, ball in glove, shouts).

  python3 hits.py SRC1.LRF [SRC2.LRF ...] [--min-gap 2] [--db 14] > hits.json

A bat-on-ball contact is a sharp broadband click: we high-pass the audio at 1.5 kHz, take a 10 ms
envelope and report peaks at least DB dB above the clip's median level, at least MIN_GAP s apart.
These are only candidates: confirm every one visually with `sheets.py strip` before using it.
"""
import argparse, json, os, subprocess
import numpy as np
from scipy.signal import butter, sosfilt

ap = argparse.ArgumentParser(); ap.add_argument('srcs', nargs='+')
ap.add_argument('--min-gap', type=float, default=2.0); ap.add_argument('--db', type=float, default=14.0)
a = ap.parse_args()
SR = 16000; out = {}
for src in a.srcs:
    au = np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', src, '-ac', '1', '-ar', str(SR), '-f', 's16le', '-'],
                                      capture_output=True).stdout, np.int16).astype(float) / 32768
    if len(au) < SR:
        out[os.path.basename(src)] = []; continue
    hp = sosfilt(butter(4, 1500, 'highpass', fs=SR, output='sos'), au)
    win = SR // 100
    env = np.sqrt(np.convolve(hp ** 2, np.ones(win) / win, 'same'))[::win]          # 10 ms resolution
    db = 20 * np.log10(env + 1e-7); base = np.median(db)
    cand = np.where((db > base + a.db) & (db >= np.maximum(np.roll(db, 1), np.roll(db, -1))))[0]
    picks = []
    for i in cand[np.argsort(-db[cand])]:
        t = i / 100
        if all(abs(t - p['t']) >= a.min_gap for p in picks):
            picks.append(dict(t=round(t, 2), db_over=round(float(db[i] - base), 1)))
    out[os.path.basename(src)] = sorted(picks, key=lambda p: p['t'])
print(json.dumps(out, indent=1))
