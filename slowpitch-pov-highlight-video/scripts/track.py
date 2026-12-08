"""Use a ready-made track (YouTube Audio Library, Pixabay, a track the user supplies) instead of music.py.

  python track.py IN.mp3 OUT.wav [--bpm N] [--from S] [--lufs -14]
                  [--title T --artist A --license L --source URL --credit "text the license requires"]

Finds the tempo and the beat grid (librosa), picks the downbeat (bar start) and cuts the track so that
t = 0 is a downbeat at or after --from (the edit's beat grid starts at 0, like a music.py track),
two-pass loudness-normalises to -14 LUFS (true peak -1.5) and writes OUT.wav (48 kHz, 24-bit) plus
OUT.json: bpm (checked by check.py), bar_s, sections by energy (intro / main / drop / break, whole bars)
and section_starts in seconds, so Shorts can start on a drop and the opening card on a quiet part.
Library tracks are produced at a fixed tempo, so a straight line through the tracked beats gives the
exact grid; the fit error is printed (OK under ~15 ms). If the tempo looks halved or doubled for the
footage, pass --bpm with the value you hear (it seeds the tracker).
Credit: YouTube Audio Library tracks marked "Attribution not required" need no description line (the
user's rule is no music line); a Creative Commons track needs its credit, which youtube.py then adds.
"""
import argparse, json, os, subprocess, sys
import numpy as np

ap = argparse.ArgumentParser(); ap.add_argument('src'); ap.add_argument('out')
ap.add_argument('--bpm', type=float); ap.add_argument('--from', dest='frm', type=float, default=0.0)
ap.add_argument('--lufs', type=float, default=-14)
for k in ('title', 'artist', 'license', 'source', 'credit'):
    ap.add_argument('--' + k, default='')
a = ap.parse_args()
try:
    import librosa
except ImportError:
    sys.exit('librosa is missing: pip install librosa (once, ~100 MB with numba)')

SR = 22050
y, _ = librosa.load(a.src, sr=SR, mono=True)
oenv = librosa.onset.onset_strength(y=y, sr=SR)
def fit(start_bpm, tight):
    _, bt = librosa.beat.beat_track(onset_envelope=oenv, sr=SR, units='time', start_bpm=start_bpm, tightness=tight)
    bt = np.asarray(bt)
    if len(bt) < 16:
        return None
    i = np.arange(len(bt)); m = slice(len(bt) // 10, len(bt) - len(bt) // 10)
    per, off = np.polyfit(i[m], bt[m], 1)          # straight line through the middle 80 % -> exact period
    return np.median(np.abs(bt[m] - (off + per * i[m]))) * 1000, per, off


if a.bpm:
    res = fit(a.bpm, 400)
else:                                              # try the strongest tempo candidates, keep the straightest grid
    tg = np.mean(librosa.feature.tempogram(onset_envelope=oenv, sr=SR), 1)
    bpms = librosa.tempo_frequencies(len(tg), sr=SR)
    ok = np.where((bpms >= 70) & (bpms <= 190))[0]
    cands = [float(bpms[k]) for k in ok[np.argsort(-tg[ok])][:6]] + [120.0]
    res = min((r for r in (fit(c, 300) for c in cands) if r), key=lambda r: r[0], default=None)
if res is None:
    sys.exit('too few beats found: is this a track with a steady beat?')
err, per, off = res
per0 = 60 / a.bpm if a.bpm else per
while 60 / per0 >= 180:                            # octave errors: keep 80-180 BPM unless --bpm says otherwise
    per0 *= 2
while 60 / per0 < 80:
    per0 /= 2
# comb fit: the period (+-2 %) and phase whose grid sits on the strongest high-resolution onsets
hop = 32
fine = librosa.onset.onset_strength(y=y, sr=SR, hop_length=hop, n_fft=512)
fine = fine / (fine.max() + 1e-9)
ftf = librosa.frames_to_time(np.arange(len(fine)), sr=SR, hop_length=hop)
dur = len(y) / SR; best = (-1, per0, 0.0)
for p in per0 * (1 + np.arange(-0.02, 0.02001, 0.0004)):
    offs = np.arange(0, p, 0.002)
    k = np.arange(1, int(dur / p) - 1)
    g = offs[:, None] + p * k[None, :]
    sc = np.interp(g, ftf, fine).sum(1)
    j = int(np.argmax(sc))
    if sc[j] > best[0]:
        best = (sc[j], p, offs[j])
_, per, off = best
for _ in range(2):                                  # polish: 0.5 ms phase, 0.005 % period
    ps = per * (1 + np.arange(-0.0003, 0.00031, 0.00005)); os_ = off + np.arange(-0.004, 0.0041, 0.0005)
    k = np.arange(1, int(dur / per) - 1)
    sc = np.array([[np.interp(o + p * k, ftf, fine).sum() for o in os_] for p in ps])
    pi, oi = np.unravel_index(np.argmax(sc), sc.shape); per, off = ps[pi], os_[oi]
# how straight is the grid: distance from each grid beat to the nearest onset peak within +-60 ms
k = np.arange(1, int(dur / per) - 1); errs = []
for t in off + per * k:
    w = (ftf > t - 0.06) & (ftf < t + 0.06)
    if w.any() and fine[w].max() > 0.15:
        errs.append(abs(ftf[w][np.argmax(fine[w])] - t))
err = float(np.median(errs) * 1000) if errs else 99.0
bpm = round(60 / per, 3)
grid = off + per * np.arange(int(np.ceil(-off / per)), int((len(y) / SR - off) / per))
# downbeat: the beat phase (of 4) with the most low-end attack (kick on 1)
S = np.abs(librosa.stft(y, n_fft=2048, hop_length=512))
low = np.maximum(0, np.diff(np.log1p(S[:12]).sum(0), prepend=0))      # < ~130 Hz flux
ft = librosa.frames_to_time(np.arange(len(low)), sr=SR, hop_length=512)
at = np.interp(grid, ft, low)
phase = int(np.argmax([at[p::4].mean() for p in range(4)]))
downs = grid[phase::4]
t0 = float(downs[downs >= a.frm - 1e-6][0])
bar = 4 * per
# sections by energy, per bar from t0
rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=512)[0]
nb = int((len(y) / SR - t0) / bar)
e = np.array([rms[(ft >= t0 + k * bar) & (ft < t0 + (k + 1) * bar)].mean() for k in range(nb)])
e = np.convolve(e, np.ones(2) / 2, 'same')
lo_, hi_ = np.percentile(e, [30, 70])
lvl = np.where(e >= hi_, 2, np.where(e <= lo_, 0, 1))
secs = []
for k, v in enumerate(lvl):
    if secs and secs[-1][0] == v:
        secs[-1][1] += 1
    else:
        secs.append([int(v), 1])
merged = []                                            # fold 1-bar blips into the previous section
for v, n in secs:
    if merged and (n < 2 or merged[-1][0] == v):
        merged[-1][1] += n
    else:
        merged.append([v, n])
names = []
for j, (v, n) in enumerate(merged):
    names.append(['intro' if j == 0 and v < 2 else ('break' if v == 0 else 'main'), 'main', 'drop'][v] if v else
                 ('intro' if j == 0 else 'break'))
sections = [[nm, n] for nm, (v, n) in zip(names, merged)]
starts = [[k, round(sum(n for _, n in sections[:j]) * bar, 3)] for j, (k, _) in enumerate(sections)]
# cut at t0, two-pass loudness
af = f"atrim=start={t0:.6f},asetpts=PTS-STARTPTS"
r = subprocess.run(['ffmpeg', '-hide_banner', '-i', a.src, '-af', af + f',loudnorm=I={a.lufs}:TP=-1.5:LRA=11:print_format=json',
                    '-f', 'null', '-'], capture_output=True, text=True).stderr
j = json.loads(r[r.rindex('{'):r.rindex('}') + 1])
af += (f",loudnorm=I={a.lufs}:TP=-1.5:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}"
       f":measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true")
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', a.src, '-af', af, '-ar', '48000', '-c:a', 'pcm_s24le', a.out], check=True)
secs_len = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', a.out],
                                capture_output=True, text=True).stdout)
info = dict(out=a.out, style='library', source_file=os.path.basename(a.src), bpm=bpm, bar_s=round(bar, 6),
            cut_at=round(t0, 4), grid_error_ms=round(float(err), 1), seconds=round(secs_len, 3),
            sections=sections, section_starts=starts,
            credit=dict(title=a.title, artist=a.artist, license=a.license, source=a.source, text=a.credit))
json.dump(info, open(os.path.splitext(a.out)[0] + '.json', 'w'), indent=1)
print(json.dumps({k: info[k] for k in ('bpm', 'cut_at', 'grid_error_ms', 'seconds', 'section_starts')}))
if err > 15:
    print('WARNING: beats do not sit on one straight grid (live drummer or tempo changes?): cuts may drift; '
          'listen to the preview or pick another track')
