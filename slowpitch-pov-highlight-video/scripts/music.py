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
Without --sections the arrangement is built automatically to cover --seconds: intro 2 bars, then
main/build/drop blocks, outro 2 bars. Card positions can be matched by passing explicit sections.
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
        i = int(t * SR)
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


def arrange(seconds, bar):
    bars = math.ceil(seconds / bar)
    secs = [('intro', 2)]; left = bars - 4; k = 0
    while left > 0:
        kind = 'main' if k % 2 == 0 else 'drop'
        if kind == 'drop' and left > 2:
            secs.append(('build', 1)); left -= 1
        b = min(8, left); secs.append((kind, b)); left -= b; k += 1
    secs.append(('outro', 2))
    return secs


def generic_drums(T, kit, kind, b, tb, beat, K, SN, CL, HC, HO):
    sw = kit.get('swing', 0.0)
    for st in range(16):
        ts = tb + st * beat / 4 + (sw * beat / 4 if st % 2 else 0)
        if kind not in ('intro', 'build') and st in (kit.get('k2', kit['k']) if b % 2 else kit['k']):
            T.add('drums', ts, K, 0.95)
        if kind not in ('intro', 'build') and st in kit.get('s', []):
            T.add('drums', ts, SN, 0.75)
        if kind not in ('intro', 'build') and st in kit.get('c', []):
            T.add('drums', ts, CL, 0.6)
        if st in kit.get('h', []):
            T.add('drums', ts, HC, 0.2 if kind != 'intro' else 0.12)
        if kind != 'intro' and st in kit.get('o', []):
            T.add('drums', ts, HO, 0.25)


def generic_bass(T, kind_b, kit, kind, b, tb, beat, bar, rm):
    if kind_b == 'reese':
        T.add('bass', tb, reese(hz(rm - 12), bar / 2), 0.5); T.add('bass', tb + bar / 2, reese(hz(rm - 12 + (7 if b % 2 else 0)), bar / 2), 0.5)
    elif kind_b == 'pluck8':
        for st in range(8):
            T.add('bass', tb + st * beat / 2, pluck(hz(rm), beat / 2 * 0.95, 900), 0.55)
    elif kind_b == 'arp':
        for st in range(16):
            T.add('bass', tb + st * beat / 4, pluck(hz(rm + (12 if st % 2 else 0)), beat / 4 * 0.9, 1200), 0.45)
    elif kind_b == 'sub':
        for st in (kit.get('k2', kit['k']) if b % 2 else kit['k']):
            T.add('bass', tb + st * beat / 4, pluck(hz(rm), beat * 0.9, 600), 0.6)
    elif kind_b == '808s':
        for st in (kit.get('k2', kit['k']) if b % 2 else kit['k']):
            T.add('bass', tb + st * beat / 4, bass808(hz(rm), hz(rm), beat * 0.7), 0.6)


def generic_chords(T, kind_c, kind, tb, beat, bar, rm, cm):
    fr = [hz(m) for m in cm]
    if kind_c == 'guitar':
        if kind in ('main', 'drop', 'build'):
            for st in range(8):
                T.add('chords', tb + st * beat / 2, guitar(rm + 12, beat / 2, mute=kind != 'drop'), 0.3)
        else:
            T.add('chords', tb, guitar(rm + 12, bar, mute=False), 0.3)
    elif kind_c == 'rhodes':
        T.add('chords', tb, rhodes(fr, beat * 2.5), 0.45); T.add('chords', tb + beat * 2.5, rhodes(fr, beat * 1.5), 0.3)
    elif kind_c == 'pluck':
        for st in (0, 3, 6, 10, 12):
            T.add('chords', tb + st * beat / 4, sum(pluck(f * 2, beat * 0.3, 3000) for f in fr) / len(fr), 0.4)
    elif kind_c == 'supersaw' and kind == 'drop':
        for st in (2, 6, 10, 14):
            T.add('chords', tb + st * beat / 4, pad([f * 2 for f in fr], beat * 0.45, 6000), 0.5)
        T.add('chords', tb, pad(fr, bar, 2500), 0.2)
    else:
        T.add('chords', tb, pad(fr, bar, 1200 if kind == 'intro' else 2200), 0.3)


def render(style, seconds, bpm, sections, seed, variant=0, key=0):
    """variant 0 = the style's main progression, 1.. = its alternatives; key = transpose in semitones."""
    global rng
    rng = np.random.default_rng(seed)
    S = dict(STYLES[style]); progs = [S['prog']] + S.get('alt', []); S['prog'] = progs[variant % len(progs)]
    beat = 60.0 / bpm; bar = 4 * beat; kit = S.get('kit')
    if not sections:
        sections = arrange(seconds, bar)
    total = sum(b for _, b in sections) * bar
    T = Track(max(seconds, total))
    K, SN, CL, HC, HO, CR = kick(), snare(), clap(), hat(), hat(True), crash()
    motif = [int(x) for x in rng.choice(len(S['scale']), 8)]           # 8-step lead motif, seeded
    t0 = 0.0; bar_i = 0
    for kind, nb in sections:
        T.add('fx', t0, CR, 0.7 if kind in ('drop', 'main') else 0.4)
        for b in range(nb):
            tb = t0 + b * bar
            root, q = S['prog'][bar_i % len(S['prog'])]; bar_i += 1
            rm = 40 + (NOTE[root] + key) % 12                      # bass octave (E2 = 40), transposed
            cm = [rm + 12 + iv for iv in CHORD[q]]
            full = kind in ('main', 'drop'); hot = kind == 'drop'
            # ---------------- drums ----------------
            if style == 'rock':
                for s in range(8):
                    ts = tb + s * beat / 2
                    if kind != 'intro' or s % 2 == 0:
                        T.add('drums', ts, HC, 0.25 if s % 2 else 0.35)
                    if kind in ('main', 'drop', 'outro') and s in (0, 4, 5 if hot else 0):
                        T.add('drums', ts, K, 0.95)
                    if kind in ('main', 'drop', 'outro') and s in (2, 6):
                        T.add('drums', ts, SN, 0.8)
            elif style == 'funkhouse':
                for s in range(16):
                    ts = tb + s * beat / 4
                    if kind != 'intro' and s % 4 == 0:
                        T.add('drums', ts, K, 0.95)
                    if full and s in (4, 12):
                        T.add('drums', ts, CL, 0.7)
                    if s % 4 == 2:
                        T.add('drums', ts, HO, 0.28)
                    elif kind != 'intro':
                        T.add('drums', ts, HC, 0.12 + 0.06 * (s % 2 == 0))
            elif kit:
                generic_drums(T, kit, kind, b, tb, beat, K, SN, CL, HC, HO)
            else:  # trap: half-time, kick pattern, clap on beat 3, rolling hats
                kpat = [0, 6, 10] if b % 2 == 0 else [0, 3, 10, 14]
                for s in range(16):
                    ts = tb + s * beat / 4
                    if kind not in ('intro', 'build') and s in kpat:
                        T.add('drums', ts, K, 0.8)
                    if kind != 'intro' and s == 8:
                        T.add('drums', ts, CL, 0.8); T.add('drums', ts, SN, 0.3)
                    if s % 2 == 0 or (hot and s in (13, 15)):
                        T.add('drums', ts, HC, 0.22)
                if hot and b % 2 == 1:                             # 32nd-note roll at the end of the bar
                    for r in range(8):
                        T.add('drums', tb + 3 * beat + r * beat / 8, HC, 0.12 + 0.02 * r)
            if kind == 'build':                                     # snare roll + riser into the drop
                for r in range(16):
                    T.add('drums', tb + r * beat / 4, SN, 0.25 + 0.04 * r)
                T.add('fx', tb, riser(bar), 0.6)
            # ---------------- bass ----------------
            if kit:
                if kind != 'intro':
                    generic_bass(T, S['bass'], kit, kind, b, tb, beat, bar, rm)
            elif kind != 'intro' or style == 'rock':
                if style == 'rock':
                    for s in range(8):
                        T.add('bass', tb + s * beat / 2, pluck(hz(rm), beat / 2 * 0.95, 900), 0.55 if kind != 'intro' else 0.0)
                elif style == 'funkhouse':
                    for s, oct_, ln in ((0, 0, 0.6), (3, 12, 0.3), (6, 0, 0.3), (8, 0, 0.5), (11, 12, 0.3), (14, 7, 0.3)):
                        T.add('bass', tb + s * beat / 4, pluck(hz(rm + oct_), beat * ln, 1400), 0.55)
                else:
                    T.add('bass', tb, bass808(hz(rm - 12 + 12), hz(rm - 12), bar * 0.48), 0.7)
                    T.add('bass', tb + bar / 2, bass808(hz(rm - 12), hz(rm - 12 + (3 if b % 2 else 0)), bar * 0.48), 0.6)
            # ---------------- chords ----------------
            if kit:
                generic_chords(T, S['chords'], kind, tb, beat, bar, rm, cm)
            elif style == 'rock':
                if kind in ('main', 'drop', 'build'):
                    for s in range(8):
                        T.add('chords', tb + s * beat / 2, guitar(rm + 12, beat / 2, mute=not hot), 0.32)
                else:
                    T.add('chords', tb, guitar(rm + 12, bar, mute=False), 0.3)
                    T.add('chords', tb, pad([hz(m) for m in cm], bar, 1800), 0.25)
            elif style == 'funkhouse':
                T.add('chords', tb, pad([hz(m) for m in cm], bar, 1200 if kind == 'intro' else 2400), 0.25)
                if full:
                    for s in (2, 6, 10, 14):
                        st = sum(pluck(hz(m + 12), beat * 0.22, 3500) for m in cm) / len(cm)
                        T.add('chords', tb + s * beat / 4, st, 0.4)
            else:
                T.add('chords', tb, pad([hz(m) for m in cm], bar, 1500), 0.3)
            # ---------------- lead ----------------
            if kit:
                if hot and S['lead'] == 'cowbell' or kind == 'main' and S['lead'] == 'cowbell' and b % 2:
                    for st in range(16):
                        if motif[st % 8] % 2 == 0 or st % 4 == 0:
                            T.add('lead', tb + st * beat / 4, cowbell(hz(rm + 36 + S['scale'][motif[st % 8]])), 0.35)
                elif hot and S['lead'] == 'arp':
                    for st in range(8):
                        if (st + b) % 3 != 2:
                            T.add('lead', tb + st * beat / 2, pluck(hz(rm + 24 + S['scale'][motif[st]]), beat / 2, 5000, 0.006), 0.22)
            elif hot or (kind == 'main' and style == 'funkhouse'):
                for s in range(8):
                    deg = S['scale'][motif[s]]
                    if (s + b) % 3 != 2:
                        T.add('lead', tb + s * beat / 2, pluck(hz(rm + 24 + deg), beat / 2, 5000, 0.006), 0.22)
        t0 += nb * bar
    # final hit
    T.add('drums', t0, K, 0.9); T.add('fx', t0, CR, 0.8)
    r0 = 40 + (NOTE[S['prog'][0][0]] + key) % 12
    T.add('chords', t0, guitar(r0 + 12, 2.5, mute=False) if style in ('rock', 'poppunk')
          else pad([hz(r0 + 12 + iv) for iv in CHORD[S['prog'][0][1]]], 2.5), 0.35)
    # ---------------- mix ----------------
    g = dict(drums=1.0, bass=0.9, chords=0.7, lead=0.55, fx=0.5)
    L = np.zeros(T.n); R = np.zeros(T.n)
    for k, x in T.bus.items():
        x = hp(x, 30) * g[k]
        if k in ('chords', 'lead'):                                  # small stereo widening
            d = int(0.011 * SR); y = np.concatenate([np.zeros(d), x[:-d]])
            L += x * 0.8 + y * 0.2; R += x * 0.2 + y * 0.8
        else:
            L += x; R += x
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
                sections=secs, seconds=len(mix) / SR)
    json.dump(info, open(os.path.splitext(a.out)[0] + '.json', 'w'), indent=1)   # sidecar: check.py compares bpm
    print(json.dumps(info))
