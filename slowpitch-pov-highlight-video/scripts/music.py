"""Original, royalty-free backing track synthesized from scratch (no samples), beat grid at t=0.

  python3 music.py OUT.wav --style STYLE --seconds 196 [--bpm N] [--seed 3] [--variant 0] [--key 0]
                   [--sections intro:2,main:8,build:1,drop:8,outro:2] [--lufs -14]
  python3 music.py --list                      # styles, BPM, number of progressions

Styles: rock (120, stadium rock), funkhouse (124, four-on-the-floor, offbeat stabs), trap (140, half-time,
808 glides), dnb (174, two-step breakbeat, reese bass), poppunk (168, skate beat, power chords), synthwave
(108, gated snare, 16th arp bass), boombap (90, swung hats, Rhodes), edm (128, supersaw drops), reggaeton
(96, dembow, short 808s), phonk (130, cowbell melody, distorted 808). rock/funkhouse/trap with variant 0
and key 0 sound exactly as before. --variant picks an alternative chord progression, --key transposes,
--seed changes the melody motif and drum fills.
Without --sections the arrangement is built automatically to cover --seconds as a song: intro (2-4 bars,
filter opening), verse ("main", 8), build (2, snare roll + riser + a silent beat), drop (8, the chorus
melody on a second progression), breakdown ("break", 4, drums out), build, drop, ... outro 2 bars.
Section names for --sections: intro, main (or verse), build, drop (or chorus), break (or breakdown),
outro. Card positions and the best play can be matched by passing explicit sections.
Each section type gets a seeded 4-bar melody (question and answer, chord tones on the strong beats),
played A then A' (new ending), so choruses come back recognisably but nothing loops for minutes.
Output: 48 kHz stereo 24-bit WAV, two-pass loudness-normalised to --lufs (default -14), true peak -1 dBTP.
A new style every video (the user's rule): the style must not be one of the last RECENT different styles in
references/history.md; --allow-repeat overrides (only when the user asks for a style again).
"""
import argparse, math, os, subprocess, json, sys, tempfile
import numpy as np
from scipy.signal import butter, sosfilt
from scipy.io import wavfile

SR = 48000
NOTE = {n: i for i, n in enumerate(['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'])}
STYLES = {
    # the three originals (rock / funkhouse / trap) keep their own hand-written parts below
    'rock': dict(bpm=120, prog=[('E', 'm'), ('C', ''), ('G', ''), ('D', '')], scale=[0, 3, 5, 7, 10],
                 alt=[[('A', 'm'), ('F', ''), ('C', ''), ('G', '')], [('D', ''), ('A', ''), ('B', 'm'), ('G', '')]],
                 desc='stadium rock: power chords, driving 8ths'),
    'funkhouse': dict(bpm=124, prog=[('A', 'm7'), ('D', 'm7'), ('G', '7'), ('C', 'maj7')], scale=[0, 3, 5, 7, 10],
                      alt=[[('D', 'm7'), ('G', '7'), ('C', 'maj7'), ('A', 'm7')], [('F', 'maj7'), ('E', 'm7'), ('D', 'm7'), ('C', 'maj7')]],
                      desc='four-on-the-floor, offbeat stabs, funky bass'),
    'trap': dict(bpm=140, prog=[('C', 'm'), ('G#', ''), ('D#', ''), ('A#', '')], scale=[0, 3, 5, 7, 10],
                 alt=[[('F', 'm'), ('C#', ''), ('G#', ''), ('D#', '')], [('C', 'm'), ('C', 'm'), ('G#', ''), ('G', '')]],
                 desc='half-time, 808 glides, hi-hat rolls'),
    # generic styles: drum grid (16ths, k2 = kick on odd bars), bass / chord / lead types
    'dnb': dict(bpm=174, prog=[('F', 'm'), ('C#', ''), ('G#', ''), ('D#', '')], scale=[0, 3, 5, 7, 10],
                alt=[[('A', 'm'), ('F', ''), ('G', ''), ('E', 'm')]],
                kit=dict(k=[0, 10], k2=[0, 7, 10], s=[4, 12], h=[0, 2, 4, 6, 8, 10, 12, 14], o=[14]),
                bass='reese', chords='pad', lead='arp', desc='drum & bass: two-step breakbeat, reese bass'),
    'poppunk': dict(bpm=168, prog=[('C', ''), ('G', ''), ('A', 'm'), ('F', '')], scale=[0, 2, 4, 7, 9],
                    alt=[[('G', ''), ('D', ''), ('E', 'm'), ('C', '')]],
                    kit=dict(k=[0, 4, 8, 12], s=[2, 6, 10, 14], h=[0, 2, 4, 6, 8, 10, 12, 14]),
                    bass='pluck8', chords='guitar', lead='arp', desc='pop-punk skate beat, open power chords'),
    'synthwave': dict(bpm=108, prog=[('A', 'm'), ('F', ''), ('C', ''), ('G', '')], scale=[0, 3, 5, 7, 10],
                      alt=[[('D', 'm'), ('A#', ''), ('F', ''), ('C', '')]],
                      kit=dict(k=[0, 8], s=[4, 12], c=[4, 12], h=[2, 6, 10, 14]),
                      bass='arp', chords='pad', lead='arp', desc='80s retro: gated snare, 16th arp bass, lush pads'),
    'boombap': dict(bpm=90, prog=[('D', 'm7'), ('G', '7'), ('C', 'maj7'), ('A', 'm7')], scale=[0, 3, 5, 7, 10],
                    alt=[[('E', 'm7'), ('A', 'm7'), ('D', 'm7'), ('G', '7')]],
                    kit=dict(k=[0, 7, 10], k2=[0, 3, 10], s=[4, 12], h=[0, 2, 4, 6, 8, 10, 12, 14], swing=0.18),
                    bass='sub', chords='rhodes', lead=None, desc='hip-hop boom bap: swung hats, Rhodes chords'),
    'edm': dict(bpm=128, prog=[('F', ''), ('G', ''), ('A', 'm'), ('A', 'm')], scale=[0, 2, 4, 7, 9],
                alt=[[('C', ''), ('G', ''), ('A', 'm'), ('F', '')]],
                kit=dict(k=[0, 4, 8, 12], c=[4, 12], h=[], o=[2, 6, 10, 14]),
                bass='sub', chords='supersaw', lead='arp', desc='big-room EDM: four-on-the-floor, supersaw drops'),
    'reggaeton': dict(bpm=96, prog=[('A', 'm'), ('F', ''), ('C', ''), ('G', '')], scale=[0, 3, 5, 7, 10],
                      alt=[[('C', 'm'), ('G#', ''), ('D#', ''), ('A#', '')]],
                      kit=dict(k=[0, 4, 8, 12], s=[3, 6, 11, 14], h=[0, 2, 4, 6, 8, 10, 12, 14]),
                      bass='808s', chords='pluck', lead='arp', desc='dembow groove, short 808s, plucked chords'),
    'phonk': dict(bpm=130, prog=[('C#', 'm'), ('C#', 'm'), ('A', ''), ('B', '')], scale=[0, 3, 5, 7, 10],
                  alt=[[('F', 'm'), ('C#', ''), ('D#', ''), ('C', '')]],
                  kit=dict(k=[0, 3, 6, 10], s=[8], c=[8], h=[0, 2, 4, 6, 8, 10, 12, 14]),
                  bass='808s', chords='pad', lead='cowbell', desc='drift phonk: cowbell melody, distorted 808'),
}
CHORD = {'': [0, 4, 7], 'm': [0, 3, 7], 'm7': [0, 3, 7, 10], '7': [0, 4, 7, 10], 'maj7': [0, 4, 7, 11]}


def hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def lp(x, f, order=2):
    return sosfilt(butter(order, min(f, SR / 2 - 100), 'lowpass', fs=SR, output='sos'), x)


def hp(x, f, order=2):
    return sosfilt(butter(order, f, 'highpass', fs=SR, output='sos'), x)


def env(n, a=0.002, d=0.2, s=0.0, r=0.05, hold=None):
    t = np.arange(n) / SR
    e = np.minimum(1, t / max(a, 1e-4)) * (s + (1 - s) * np.exp(-t / max(d, 1e-4)))
    if hold is not None:
        rel = t > hold
        e[rel] *= np.exp(-(t[rel] - hold) / max(r, 1e-4))
    return e


def saw(f, n, phase=0.0):
    p = (phase + np.arange(n) * f / SR) % 1.0
    return 2 * p - 1


class Track:
    def __init__(self, seconds):
        self.n = int(seconds * SR) + SR * 3
        self.bus = {k: np.zeros(self.n) for k in ('drums', 'bass', 'chords', 'lead', 'fx')}

    def add(self, bus, t, x, gain=1.0):
        i = max(0, int(t * SR))
        if i >= self.n:
            return
        x = x[: self.n - i]; self.bus[bus][i:i + len(x)] += gain * x


rng = np.random.default_rng(0)


def kick(n=int(0.45 * SR)):
    t = np.arange(n) / SR
    f = 48 + 110 * np.exp(-t / 0.035)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.28)
    x[:120] += rng.standard_normal(120) * np.linspace(0.6, 0, 120)
    return np.tanh(1.6 * x)


def snare(n=int(0.3 * SR)):
    t = np.arange(n) / SR
    noise = hp(lp(rng.standard_normal(n), 7000), 900) * np.exp(-t / 0.12)
    tone = np.sin(2 * np.pi * 190 * t) * np.exp(-t / 0.05)
    return 0.8 * noise + 0.6 * tone


def clap(n=int(0.25 * SR)):
    x = np.zeros(n)
    for k, off in enumerate((0, 0.011, 0.022)):
        i = int(off * SR); m = n - i
        x[i:] += hp(lp(rng.standard_normal(m), 5000), 1000) * np.exp(-np.arange(m) / SR / (0.012 if k < 2 else 0.1))
    return 0.9 * x


def hat(open_=False):
    n = int((0.3 if open_ else 0.06) * SR)
    return hp(rng.standard_normal(n), 7500, 4) * np.exp(-np.arange(n) / SR / (0.09 if open_ else 0.015))


def crash():
    n = int(2.0 * SR)
    return hp(rng.standard_normal(n), 4500, 2) * np.exp(-np.arange(n) / SR / 0.6) * 0.5


def riser(dur):
    n = int(dur * SR); t = np.arange(n) / SR
    x = rng.standard_normal(n)
    out = np.zeros(n); seg = SR // 20
    for i in range(0, n, seg):                       # sweep a band-pass upward
        f = 400 * (12 ** (i / n)); y = hp(lp(x[i:i + seg], f * 2), f)
        out[i:i + len(y)] = y
    return out * (t / dur) ** 2 * 0.5


def pluck(f, dur, bright=4000, detune=0.0):
    n = int(dur * SR)
    x = saw(f, n) + (saw(f * (1 + detune), n, 0.3) if detune else 0)
    return lp(x, bright) * env(n, 0.003, dur * 0.5)


def pad(freqs, dur, cutoff=2200):
    n = int(dur * SR); x = np.zeros(n)
    for f in freqs:
        for dt in (-0.012, -0.005, 0, 0.005, 0.012):
            x += saw(f * (1 + dt), n, rng.random())
    x = lp(x / (len(freqs) * 5), cutoff)
    return x * env(n, 0.08, 10, 1.0, 0.15, hold=dur - 0.15)


def guitar(root_midi, dur, mute=True):
    n = int(dur * SR); f = hz(root_midi)
    x = saw(f, n) + saw(f * 1.4983, n, 0.2) + 0.6 * saw(f * 2, n, 0.5) + 0.3 * saw(f * 0.5, n)
    x = np.tanh(4.5 * lp(x, 5000))
    x = lp(hp(x, 90), 3200 if mute else 4200)
    return x * env(n, 0.002, 0.09 if mute else dur, 0.0 if mute else 0.6, 0.03, hold=dur - 0.03)


def bass808(f0, f1, dur):
    n = int(dur * SR); t = np.arange(n) / SR
    f = f1 + (f0 - f1) * np.exp(-t / 0.06) if f0 != f1 else np.full(n, f0)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR)
    return np.tanh(2.2 * x) * env(n, 0.003, 0.9, 0.0, 0.08, hold=dur - 0.08)


def reese(f, dur):
    n = int(dur * SR); x = saw(f, n) + saw(f * 1.007, n, 0.4) + saw(f * 0.993, n, 0.7)
    lfo = 300 + 250 * (1 + np.sin(2 * np.pi * 0.5 * np.arange(n) / SR))
    y = np.zeros(n); seg = SR // 50
    for i in range(0, n, seg):                           # slowly moving low-pass = the reese "growl"
        y[i:i + seg] = lp(x[i:i + seg], float(lfo[i]))
    return np.tanh(1.8 * y / 3) * env(n, 0.01, 10, 1.0, 0.05, hold=dur - 0.05)


def cowbell(f, dur=0.25):
    n = int(dur * SR); t = np.arange(n) / SR
    x = np.sign(np.sin(2 * np.pi * f * t)) + np.sign(np.sin(2 * np.pi * f * 1.48 * t))
    return lp(hp(x, 400), 6000) * np.exp(-t / 0.07) * 0.5


def rhodes(freqs, dur):
    n = int(dur * SR); t = np.arange(n) / SR; x = np.zeros(n)
    for f in freqs:
        x += np.sin(2 * np.pi * f * t + 0.6 * np.sin(2 * np.pi * f * 2 * t) * np.exp(-t / 0.4))
    return x / len(freqs) * env(n, 0.004, 1.2, 0.25, 0.1, hold=dur - 0.1) * (1 + 0.15 * np.sin(2 * np.pi * 4.5 * t))


def tom(f, n=int(0.35 * SR)):
    t = np.arange(n) / SR
    fr = f * (1 + 0.6 * np.exp(-t / 0.03))
    return np.sin(2 * np.pi * np.cumsum(fr) / SR) * np.exp(-t / 0.16) * 0.9


def bell(f, dur):
    n = int(dur * SR); t = np.arange(n) / SR
    x = np.sin(2 * np.pi * f * t + 1.8 * np.exp(-t / 0.25) * np.sin(2 * np.pi * f * 3.5 * t))
    return x * env(n, 0.002, dur * 0.6, 0.0) * 0.6


# ------------------------------------------------------------------------------------------------
# Arrangement engine (2026-12-08: the user found the old tracks monotonous: one 4-chord loop, one
# 8-note motif repeated every bar, the same drum bar throughout, no fills, no breakdowns).
# Now: song form (intro / verse / build / drop / breakdown / outro), a seeded 4-bar melody per
# section type in question-and-answer form over the real chords, a verse progression and a different
# chorus progression, voice-led chords, drum fills every 4 bars and bigger ones at section changes,
# hats that thicken through a section, a silent beat before each drop, sidechain pumping, reverb and
# delay, filter sweeps in the intro and builds, small timing / velocity humanisation.
# ------------------------------------------------------------------------------------------------
LEGACY = {   # the three hand-written styles, described like the generic ones
    'rock': dict(kit=dict(k=[0, 8], k2=[0, 8, 10], s=[4, 12], h=[0, 2, 4, 6, 8, 10, 12, 14]),
                 bass='pluck8', chords='guitar', lead='arp'),
    'funkhouse': dict(kit=dict(k=[0, 4, 8, 12], c=[4, 12], h=[1, 3, 5, 7, 9, 11, 13, 15], o=[2, 6, 10, 14]),
                      bass='funk', chords='stabs', lead='arp'),
    'trap': dict(kit=dict(k=[0, 6, 10], k2=[0, 3, 10, 14], c=[8], s=[8], h=[0, 2, 4, 6, 8, 10, 12, 14], rolls=True),
                 bass='808glide', chords='pad', lead='bell'),
}
PUMP = {'edm': 0.55, 'funkhouse': 0.45, 'synthwave': 0.35, 'phonk': 0.4, 'reggaeton': 0.3, 'dnb': 0.3}
ARP_LAYER = {'edm', 'synthwave', 'dnb', 'funkhouse', 'poppunk', 'reggaeton'}
ALIAS = {'verse': 'main', 'chorus': 'drop', 'breakdown': 'break'}
ENERGY = dict(intro=0.75, main=0.88, build=0.92, drop=1.0, brk=0.7, outro=0.85)
RHYTHMS = {
    0: [[0, 8], [0, 6, 12], [0, 10], [2, 8, 12], [0, 4, 10]],
    1: [[0, 3, 6, 10, 12], [0, 4, 6, 8, 12], [0, 2, 6, 8, 11], [0, 6, 8, 10, 14], [2, 4, 8, 12, 14], [0, 3, 8, 11]],
    2: [[0, 2, 3, 6, 8, 10, 11, 14], [0, 2, 4, 6, 8, 10, 12, 14], [0, 3, 4, 7, 8, 10, 12, 14], [0, 1, 4, 6, 8, 9, 12, 14]],
}


def arrange(seconds, bar):
    """Song form that covers `seconds`: intro, then verse / build / drop / breakdown / build / drop ...,
    outro 2 bars."""
    bars = math.ceil(seconds / bar)
    if bars <= 24:                                     # a Short: energy from the first bar
        mid = max(1, bars - 3)
        return [('intro', 1)] + ([('drop', 8), ('drop', mid - 8)] if mid >= 12 else [('drop', mid)]) + [('outro', 2)]
    plan = [('intro', 4 if bars >= 40 else 2)]; used = plan[0][1]
    cycle = [('main', 8), ('build', 2), ('drop', 8), ('break', 4), ('build', 2), ('drop', 8)]
    i = 0
    while True:
        left = bars - 2 - used
        if left <= 0:
            break
        kind, nb = cycle[i % len(cycle)]; i += 1
        if left < 4:                                   # a short remainder lengthens the last section
            k, n = plan[-1]; plan[-1] = (k, n + left); used += left; break
        if kind in ('build', 'break') and left - nb < 4:
            plan.append(('drop', left)); used += left; break
        nb = min(nb, left); plan.append((kind, nb)); used += nb
    k, n = plan[-1]
    if k == 'main':                                    # end on a chorus, not on a verse
        plan[-1:] = [('build', 2), ('drop', n - 2)] if n >= 6 else [('drop', n)]
    plan.append(('outro', 2))
    return plan


def key_scale(prog, key):
    """Pitch classes of the major / relative-minor diatonic scale that holds most of the progression's notes."""
    pcs = {(NOTE[r] + key + iv) % 12 for r, q in prog for iv in CHORD[q]}
    tonic = (NOTE[prog[0][0]] + key) % 12; best = None
    for t in range(12):
        sc = {(t + i) % 12 for i in (0, 2, 4, 5, 7, 9, 11)}
        sco = 10 * len(pcs & sc) + (3 if tonic in (t, (t + 9) % 12) else 0)
        if best is None or sco > best[0]:
            best = (sco, sc)
    return sorted(best[1])


def chord_pcs(root, q, key):
    r = (NOTE[root] + key) % 12
    return [(r + iv) % 12 for iv in CHORD[q]]


def voice(prev, pcs, lo=55):
    """Chord notes (MIDI) around lo..lo+19, the inversion closest to the previous chord (voice leading)."""
    cands = []
    for inv in range(len(pcs)):
        rot = pcs[inv:] + pcs[:inv]; notes = []; cur = lo - 1
        for pc in rot:
            nn = cur + 1 + ((pc - (cur + 1)) % 12); notes.append(nn); cur = nn
        cands.append(notes)
        if notes[-1] + 12 <= lo + 21:
            cands.append([nn + 12 for nn in notes])
    if prev is None:
        return min(cands, key=lambda c: abs(sum(c) / len(c) - (lo + 8)))
    return min(cands, key=lambda c: sum(min(abs(nn - p) for p in prev) for nn in c))


def melody(rng, scale, chords, density, lo, hi):
    """4-bar question-and-answer phrase over `chords` (4 lists of pitch classes) -> [(bar, step, midi, steps)].
    Strong steps take chord tones, the others move by scale step; bars 1-2 rise, 3-4 fall to the root."""
    notes_all = [m for m in range(lo, hi + 1) if m % 12 in scale]
    r1 = RHYTHMS[density][rng.integers(len(RHYTHMS[density]))]
    r2 = RHYTHMS[density][rng.integers(len(RHYTHMS[density]))]
    cad = sorted(set(r2[:max(2, len(r2) // 2)]))
    rhythm = [r1, r2, r1, cad]
    cur = notes_all[len(notes_all) // 2 - 2 + int(rng.integers(5))]; out = []
    for b in range(4):
        ch = chords[b]; target = hi - 3 if b < 2 else lo + 4
        for j, st in enumerate(rhythm[b]):
            nxt = rhythm[b][j + 1] if j + 1 < len(rhythm[b]) else 16
            ln = nxt - st
            if b == 3 and j == len(rhythm[b]) - 1:          # phrase end: the chord root, held
                cands = [m for m in range(lo, hi + 1) if m % 12 == ch[0]]
                cur = min(cands, key=lambda m: abs(m - cur)); out.append((b, st, cur, 16 - st)); continue
            if st % 4 == 0:                                   # strong step: chord tone, leaning towards the target
                cands = [m for m in range(lo, hi + 1) if m % 12 in ch]
                cur = min(cands, key=lambda m: abs(m - cur) + 0.35 * abs(m - target) + rng.random())
            else:                                             # passing note: one or two scale steps
                i = notes_all.index(cur) if cur in notes_all else len(notes_all) // 2
                d = 1 if target > cur else -1
                if rng.random() < 0.3:
                    d = -d
                cur = notes_all[min(len(notes_all) - 1, max(0, i + d * int(rng.integers(1, 3))))]
            out.append((b, st, cur, max(1, min(ln, 4))))
    return out


def sweep(x, i0, i1, f0, f1, kind='low'):
    """Time-varying 2-pole filter between samples i0 and i1 (exponential cutoff glide)."""
    from scipy.signal import sosfilt_zi
    i0 = max(0, i0); i1 = min(len(x), i1); blk = 512; zi = None; y = x.copy()
    for i in range(i0, i1, blk):
        k = (i - i0) / max(1, i1 - i0); f = f0 * (f1 / f0) ** k
        sos = butter(2, min(max(f, 20), SR / 2 - 200), 'lowpass' if kind == 'low' else 'highpass', fs=SR, output='sos')
        if zi is None:
            zi = sosfilt_zi(sos) * x[i]
        y[i:i + blk], zi = sosfilt(sos, x[i:i + blk], zi=zi)
    return y


def reverb_ir(sec, seed):
    r = np.random.default_rng(seed); n = int(sec * SR); t = np.arange(n) / SR
    ir = lp(r.standard_normal(n), 6000) * np.exp(-t / (sec / 5)); ir[:int(0.012 * SR)] = 0   # 12 ms pre-delay
    return ir / np.sqrt((ir ** 2).sum())                                                      # unit energy


def render(style, seconds, bpm, sections, seed, variant=0, key=0):
    """variant 0 = the style's main progression, 1.. = its alternatives; key = transpose in semitones."""
    global rng
    rng = np.random.default_rng(seed)
    S = dict(STYLES[style]); S.update(LEGACY.get(style, {}))
    progs = [S['prog']] + S.get('alt', []); A = progs[variant % len(progs)]
    B = progs[(variant + 1) % len(progs)] if len(progs) > 1 else A[2:] + A[:2]   # chorus progression
    beat = 60.0 / bpm; bar = 4 * beat; st16 = beat / 4; kit = S['kit']
    if not sections:
        sections = arrange(seconds, bar)
    sections = [(ALIAS.get(k, k), n) for k, n in sections]
    total = sum(b for _, b in sections) * bar
    T = Track(max(seconds, total)); T.bus['arp'] = np.zeros(T.n)
    K, SN, CL, HC, HO, CR = kick(), snare(), clap(), hat(), hat(True), crash()
    TOMS = [tom(f) for f in (180, 140, 105)]
    scale = key_scale(A + B, key); kicks = []
    swing = kit.get('swing', 0.0)
    mel_cache = {}; prev_v = None; drops_seen = 0; n_drops = sum(1 for k, _ in sections if k == 'drop')

    def hit(bus, t, x, g):
        T.add(bus, t, x, g * (1 + 0.07 * rng.standard_normal()))

    t0 = 0.0
    for si, (kind, nb) in enumerate(sections):
        nxt = sections[si + 1][0] if si + 1 < len(sections) else None
        prog = B if kind in ('drop', 'break') else A
        en = ENERGY['brk' if kind == 'break' else kind]
        if kind == 'drop':
            drops_seen += 1
        last_drop = kind == 'drop' and drops_seen == n_drops and n_drops > 1
        if kind in ('main', 'drop', 'outro'):
            T.add('fx', t0, CR, 0.7 if kind == 'drop' else 0.45)
        # melodies: one per (section type, chord position), so a chorus comes back recognisably
        if kind in ('main', 'drop', 'break'):
            mk = ('drop' if kind == 'break' else kind)
            if mk not in mel_cache:
                chords = [chord_pcs(*prog[b % len(prog)], key) for b in range(4)]
                dens = 1 if mk == 'main' else (2 if style in ('dnb', 'edm', 'poppunk', 'synthwave', 'funkhouse') else 1)
                lo = 60 if mk == 'main' else 67
                mel_cache[mk] = (melody(rng, scale, chords, dens, lo, lo + 14), melody(rng, scale, chords, dens, lo, lo + 14))
        for b in range(nb):
            tb = t0 + b * bar
            root, q = prog[b % len(prog)]
            nroot = prog[(b + 1) % len(prog)][0] if b + 1 < nb else ((B if nxt in ('drop', 'break') else A)[0][0] if nxt else root)
            rm = 40 + (NOTE[root] + key) % 12; nrm = 40 + (NOTE[nroot] + key) % 12
            pcs = chord_pcs(root, q, key)
            prev_v = voice(prev_v, pcs); cm = prev_v
            second_half = b >= nb / 2; last_bar = b == nb - 1
            fill = (b % 4 == 3) and not last_bar and kind in ('main', 'drop')
            big_fill = last_bar and nxt in ('drop', 'main', 'break') and kind in ('main', 'drop', 'build')
            gap = last_bar and kind == 'build' and nxt == 'drop'          # silent last beat before the drop
            # ---------------- drums ----------------
            for s in range(16):
                ts = tb + s * st16 + (swing * st16 if s % 2 else 0)
                if gap and s >= 12:
                    continue
                if (fill and s >= 12) or (big_fill and s >= 8):
                    if kind == 'build':
                        continue
                    if s % 2 == 0 or big_fill:
                        if style in ('rock', 'poppunk', 'boombap') or rng.random() < 0.5:
                            hit('drums', ts, TOMS[min(2, (s - 8) // 3)], 0.55 + 0.03 * (s - 8))
                        else:
                            hit('drums', ts, SN, 0.4 + 0.03 * (s - 8))
                    continue
                kpat = kit.get('k2', kit['k']) if b % 2 else kit['k']
                if kind in ('main', 'drop', 'outro') or (kind == 'intro' and second_half and nb >= 2):
                    if s in kpat:
                        hit('drums', ts, K, 0.95 * en); kicks.append(ts)
                    if s in kit.get('s', []) and kind != 'intro':
                        hit('drums', ts, SN, 0.75 * en)
                    if s in kit.get('c', []) and kind != 'intro':
                        hit('drums', ts, CL, 0.6 * en)
                    if kit.get('rolls') and kind == 'drop' and b % 2 and s == 12:
                        for r in range(8):
                            T.add('drums', ts + r * beat / 8, HC, 0.1 + 0.02 * r)
                elif kind == 'break':                         # half-time pulse: the video keeps moving
                    if s in (0, 8) and not (s == 8 and b % 2):
                        hit('drums', ts, K, 0.55); kicks.append(ts)
                    if s == 8 and b >= nb / 2:
                        hit('drums', ts, CL, 0.4)
                hats = kit.get('h', [])
                if kind == 'break':
                    hats = [x for x in hats if x % 4 == 2]
                if s in hats:
                    hit('drums', ts + 0.003 * rng.standard_normal(), HC, (0.2 if kind != 'intro' else 0.13) * en)
                elif kind in ('drop',) and second_half and s % 2 == 1:        # thicken: 16th ghost hats
                    hit('drums', ts, HC, 0.08)
                if kind not in ('intro', 'break') and s in kit.get('o', []):
                    hit('drums', ts, HO, 0.25 * en)
                if kind == 'drop' and second_half and s in (6, 14) and not kit.get('o'):
                    hit('drums', ts, HO, 0.15)
            if kind == 'build':                               # snare roll accelerating, riser on top
                steps = 8 if (nb > 1 and b < nb - 1) else 16
                for r in range(steps if not gap else 12):
                    T.add('drums', tb + r * bar / steps, SN, 0.2 + 0.5 * (b * steps + r) / (nb * 16))
                if b == 0:
                    T.add('fx', tb, riser(bar * nb), 0.55)
                if last_bar and nxt == 'drop':
                    rc = CR[::-1][-int(bar * SR):]; T.add('fx', tb + bar - len(rc) / SR - (beat if gap else 0), rc, 0.45)
            if b % 8 == 0 and b > 0 and kind in ('main', 'drop'):
                T.add('fx', tb, CR, 0.35)
            # ---------------- bass ----------------
            bk = S['bass']
            if kind == 'break':
                T.add('bass', tb, pluck(hz(rm), bar * 0.95, 300), 0.55)
            elif kind != 'intro' or second_half or nb == 1:
                g = 0.55 * en
                if bk == 'reese':
                    T.add('bass', tb, reese(hz(rm - 12), bar / 2), 0.5 * en)
                    T.add('bass', tb + bar / 2, reese(hz(rm - 12 + (7 if b % 2 else 0)), bar / 2), 0.5 * en)
                elif bk == 'pluck8':
                    for s in range(8):
                        n_ = rm + (12 if (kind == 'drop' and s in (3, 7) and b % 2) else 0)
                        if s == 7 and b % 2 and nrm != rm:
                            n_ = nrm - 1 if nrm > rm else nrm + 2       # approach note into the next chord
                        T.add('bass', tb + s * beat / 2, pluck(hz(n_), beat / 2 * 0.95, 900), g)
                elif bk == 'arp':
                    for s in range(16):
                        T.add('bass', tb + s * st16, pluck(hz(rm + (12 if s % 2 else 0) + (7 if s % 8 == 7 and kind == 'drop' else 0)), st16 * 0.9, 1200), 0.45 * en)
                elif bk == 'sub':
                    for s in (kit.get('k2', kit['k']) if b % 2 else kit['k']):
                        T.add('bass', tb + s * st16, pluck(hz(rm), beat * 0.9, 600), 0.6 * en)
                    if b % 2 and kind == 'drop':
                        T.add('bass', tb + 14 * st16, pluck(hz(nrm + 12), beat * 0.4, 800), 0.35)
                elif bk == '808s':
                    for s in (kit.get('k2', kit['k']) if b % 2 else kit['k']):
                        T.add('bass', tb + s * st16, bass808(hz(rm), hz(rm), beat * 0.7), 0.6 * en)
                elif bk == 'funk':
                    pat = ((0, 0, 0.6), (3, 12, 0.3), (6, 0, 0.3), (8, 0, 0.5), (11, 12, 0.3), (14, 7, 0.3))
                    if b % 2:
                        pat = pat[:-1] + ((14, (nrm - rm) - 1 if nrm != rm else 7, 0.3),)
                    for s, o, ln in pat:
                        T.add('bass', tb + s * st16, pluck(hz(rm + o), beat * ln, 1400), g)
                elif bk == '808glide':
                    T.add('bass', tb, bass808(hz(rm), hz(rm - 12 + 12), bar * 0.48), 0.7 * en)
                    T.add('bass', tb + bar / 2, bass808(hz(rm), hz(rm + (3 if b % 2 else 0)), bar * 0.48), 0.6 * en)
            # ---------------- chords ----------------
            fr = [hz(m) for m in cm]; ck = S['chords']
            if kind in ('intro', 'break', 'build'):
                T.add('chords', tb, pad(fr, bar, 2000), 0.45 if kind != 'build' else 0.32)
            elif ck == 'guitar':
                for s in range(8):
                    T.add('chords', tb + s * beat / 2, guitar(rm + 12, beat / 2, mute=kind == 'main' and s % 4 != 0), 0.3 * en)
            elif ck == 'rhodes':
                T.add('chords', tb, rhodes(fr, beat * 2.5), 0.45); T.add('chords', tb + beat * 2.5, rhodes(fr, beat * 1.5), 0.3)
            elif ck == 'pluck':
                for s in ((0, 3, 6, 10, 12) if b % 2 == 0 else (0, 3, 6, 8, 11, 14)):
                    T.add('chords', tb + s * st16, sum(pluck(f * 2, beat * 0.3, 3000) for f in fr) / len(fr), 0.4)
            elif ck == 'stabs':
                T.add('chords', tb, pad(fr, bar, 1600), 0.22)
                for s in ((2, 6, 10, 14) if kind == 'drop' else (2, 10)):
                    T.add('chords', tb + s * st16, sum(pluck(f * 2, beat * 0.22, 3500) for f in fr) / len(fr), 0.4)
            elif ck == 'supersaw' and kind == 'drop':
                for s in (2, 6, 10, 14):
                    T.add('chords', tb + s * st16, pad([f * 2 for f in fr], beat * 0.45, 6000), 0.5)
                T.add('chords', tb, pad(fr, bar, 2500), 0.2)
            else:
                T.add('chords', tb, pad(fr, bar, 2200 if kind == 'drop' else 1600), 0.3)
            # ---------------- lead melody ----------------
            if kind in ('main', 'drop', 'break') and S.get('lead', 'bell') != 'none':
                ph = mel_cache['drop' if kind == 'break' else kind]
                phrase = ph[1] if (b // 4) % 2 else ph[0]                 # A then A' (other ending)
                if (b // 4) % 2 and kind != 'break':
                    phrase = [n for n in ph[0] if n[0] < 2] + [n for n in ph[1] if n[0] >= 2]
                lead = S.get('lead') or 'bell'
                if kind == 'break':
                    lead = 'bell'
                if kind == 'main' and b < 2:
                    phrase = []                                      # let the verse groove start first
                for pb, st, m, ln in phrase:
                    if pb != b % 4:
                        continue
                    ts = tb + st * st16; dur = ln * st16
                    if lead == 'cowbell':
                        T.add('lead', ts, cowbell(hz(m + 12), min(dur, 0.3)), 0.35 * en)
                    elif lead == 'bell':
                        T.add('lead', ts, bell(hz(m + 12), max(dur, 0.25)), 0.3 * en)
                    else:
                        T.add('lead', ts, pluck(hz(m + 12), dur * 0.9, 4500 if kind == 'drop' else 2500, 0.006), 0.24 * en)
                    if last_drop:                                    # final chorus: octave doubling
                        T.add('lead', ts, pluck(hz(m + 24), dur * 0.9, 6000, 0.004), 0.1)
            # ---------------- counter arp (second half of drops) ----------------
            if kind == 'drop' and style in ARP_LAYER and (second_half or last_drop):
                seq = sorted(cm) + [max(cm) + 12]
                for s in range(16):
                    m = seq[(s if (b % 2 == 0) else -s - 1) % len(seq)] + 12
                    T.add('arp', tb + s * st16, pluck(hz(m), st16 * 0.8, 3000), 0.11)
        # filter moves over the section
        i0, i1 = int(t0 * SR), int((t0 + nb * bar) * SR)
        if kind == 'intro':
            T.bus['chords'] = sweep(T.bus['chords'], i0, i1, 1200, 14000, 'low')
            T.bus['drums'] = sweep(T.bus['drums'], i0, i1, 3000, 16000, 'low')
        if kind == 'build':
            for k_ in ('chords', 'bass'):
                T.bus[k_] = sweep(T.bus[k_], i0, i1, 30, 600, 'high')
        if kind == 'break':
            T.bus['drums'] = sweep(T.bus['drums'], i0, i1, 2500, 2500, 'low')
        t0 += nb * bar
    # final hit
    T.add('drums', t0, K, 0.9); T.add('fx', t0, CR, 0.8); kicks.append(t0)
    r0 = 40 + (NOTE[A[0][0]] + key) % 12
    T.add('chords', t0, guitar(r0 + 12, 2.5, mute=False) if style in ('rock', 'poppunk')
          else pad([hz(r0 + 12 + iv) for iv in CHORD[A[0][1]]], 2.5), 0.35)
    # ---------------- mix ----------------
    depth = PUMP.get(style, 0.0)
    if depth and kicks:                                          # sidechain pumping from the kick
        gain = np.ones(T.n); ln = int(beat * SR); tt = np.arange(ln) / SR
        shape = 1 - depth * np.exp(-tt / (beat * 0.28))
        for tk in kicks:
            i = int(tk * SR); m = min(ln, T.n - i)
            if m > 0:
                gain[i:i + m] = np.minimum(gain[i:i + m], shape[:m])
        for k_ in ('chords', 'bass', 'arp'):
            T.bus[k_] *= gain
    from scipy.signal import fftconvolve
    ir_l, ir_r = reverb_ir(1.6, seed + 1), reverb_ir(1.6, seed + 2)
    send = hp(T.bus['chords'] * 0.35 + T.bus['lead'] * 0.6 + T.bus['arp'] * 0.5 + hp(T.bus['drums'], 2000) * 0.15, 250)
    rev_l = fftconvolve(send, ir_l)[:T.n]; rev_r = fftconvolve(send, ir_r)[:T.n]
    d = int(beat * 0.75 * SR); dl = np.zeros(T.n); dr = np.zeros(T.n); x = lp(T.bus['lead'], 5000)
    for k_, g in enumerate((0.32, 0.2, 0.12)):                     # dotted-8th ping-pong delay on the lead
        o = d * (k_ + 1)
        (dl if k_ % 2 == 0 else dr)[o:] += x[:T.n - o] * g
    gb = dict(drums=1.0, bass=0.9, chords=0.7, lead=0.55, fx=0.5, arp=0.6)
    L = np.zeros(T.n); R = np.zeros(T.n)
    for k_, x in T.bus.items():
        x = hp(x, 30) * gb[k_]
        if k_ in ('chords', 'lead', 'arp'):                         # small stereo widening
            dd = int(0.011 * SR); y = np.concatenate([np.zeros(dd), x[:-dd]])
            L += x * 0.8 + y * 0.2; R += x * 0.2 + y * 0.8
        else:
            L += x; R += x
    WET = 0.7
    L += rev_l * WET + dl * 0.55; R += rev_r * WET + dr * 0.55
    end = int((t0 + 2.6) * SR)
    mix = np.stack([L[:end], R[:end]], 1)
    mix = np.tanh(1.3 * mix / (np.abs(mix).max() + 1e-9)) * 0.8       # gentle bus saturation
    fade = int(0.4 * SR); mix[-fade:] *= np.linspace(1, 0, fade)[:, None]
    return mix, sections


HISTORY = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'references', 'history.md')
RECENT = 4


def recent_styles(path=HISTORY, n=RECENT):
    """The last n different styles in the history table, newest first."""
    seen = []
    if not os.path.exists(path):
        return seen
    for line in open(path, encoding='utf-8'):
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells) < 4 or cells[0].startswith('Date') or set(cells[0]) <= set('-: '):
            continue
        st = cells[3].lower().replace('-', '').replace(' house', 'house').split(' ')[0].strip(',(')
        if st in STYLES:
            if st in seen:
                seen.remove(st)
            seen.insert(0, st)
    return seen[:n]


def master(mix, out, lufs):
    tmp = tempfile.mktemp(suffix='.wav')
    wavfile.write(tmp, SR, (mix * 32767).astype(np.int16))
    r = subprocess.run(['ffmpeg', '-hide_banner', '-i', tmp, '-af', f'loudnorm=I={lufs}:TP=-1.5:LRA=11:print_format=json',
                        '-f', 'null', '-'], capture_output=True, text=True).stderr
    m = json.loads(r[r.rindex('{'):r.rindex('}') + 1])
    af = (f"loudnorm=I={lufs}:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
          f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', tmp, '-af', af, '-ar', str(SR), '-c:a', 'pcm_s24le', out], check=True)
    os.remove(tmp)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('out'); ap.add_argument('--style', default='rock', choices=list(STYLES))
    ap.add_argument('--seconds', type=float, required=True); ap.add_argument('--bpm', type=float)
    ap.add_argument('--sections'); ap.add_argument('--seed', type=int, default=3); ap.add_argument('--lufs', type=float, default=-14)
    ap.add_argument('--variant', type=int, default=0, help='0 = main chord progression, 1.. = alternatives')
    ap.add_argument('--key', type=int, default=0, help='transpose by N semitones (-6..6)')
    ap.add_argument('--allow-repeat', action='store_true', help='allow a style used in the last few videos')
    if '--list' in sys.argv:
        rec = recent_styles()
        for k, v in STYLES.items():
            print(f"{k:10} {v['bpm']:3} BPM  {1 + len(v.get('alt', []))} progressions  {v['desc']}"
                  + ('   (used recently)' if k in rec else ''))
        print('recent, newest first:', ', '.join(rec) or '-')
        sys.exit(0)
    a = ap.parse_args()
    rec = recent_styles()
    if a.style in rec and not a.allow_repeat:
        sys.exit(f"{a.style} was used recently ({', '.join(rec)}, newest first): pick another style "
                 f"(the user wants a new one each video) or pass --allow-repeat if they asked for it")
    secs = [(s.split(':')[0], int(s.split(':')[1])) for s in a.sections.split(',')] if a.sections else None
    bpm = a.bpm or STYLES[a.style]['bpm']
    mix, secs = render(a.style, a.seconds, bpm, secs, a.seed, a.variant, a.key)
    master(mix, a.out, a.lufs)
    info = dict(out=a.out, style=a.style, bpm=bpm, bar_s=240 / bpm, seed=a.seed, variant=a.variant, key=a.key,
                sections=secs, seconds=len(mix) / SR,
                section_starts=[[k, round(sum(n for _, n in secs[:i]) * 240 / bpm, 3)] for i, (k, _) in enumerate(secs)])
    json.dump(info, open(os.path.splitext(a.out)[0] + '.json', 'w'), indent=1)   # sidecar: check.py compares bpm
    print(json.dumps(info))
