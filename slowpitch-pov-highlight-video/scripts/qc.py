"""Check a finished video (final or preview) before it goes to the user. final.py and render.py preview run it
on every file they write; run it by hand on anything else.

  python qc.py VIDEO.mp4 [VIDEO2.mp4 ...] [--edit EDIT.json] [--frames N] [--kind final|preview] [--fix]

One row per check, PASS / WARN / FAIL, then one summary line to quote in the report, e.g.
  QC PASS  Kaunas_..._4K.mp4: 2:24.14, 3840x2160, 59.94 fps, HEVC Main 10, 96 Mbps, AAC 48 kHz stereo, -14.0 LUFS, -1.6 dBTP
Exit code 1 when any row FAILs.

Rows (the expected values come from the edit file when given, else from the file name and shape):
  video      final: HEVC Main 10, tagged hvc1 (QuickTime / YouTube); preview: H.264
  size       final 3840x2160 (Shorts 1440x2560); preview 1280x720 (Shorts 1080x1920)
  fps        preview 30000/1001; final the edit's "fps" (60 = 60000/1001 by default). Without --edit a final may be
             either, with a WARN at 30: the user wants 60 fps finals
  frames     = the edit's total_frames (or --frames): a dropped or doubled frame moves every later cut
  length     video and audio within 0.1 s of each other (a short audio track ends the video in silence)
  audio      AAC, 48 kHz, stereo
  loudness   -14 LUFS +- 1 LU (YouTube's level; louder is turned down, quieter just plays quiet)
  true peak  <= -1.0 dBTP (above it the AAC decode on phones clips)
  bitrate    final >= 40 Mbps (4K) / 30 Mbps (Shorts): lower means the encoder settings were lost (WARN)
  Shorts     <= max_seconds (default 60, the user's preference) and <= 180 s (YouTube's limit)
  faststart  moov atom before the media (WARN only: the upload starts processing sooner)
--fix: a loudness / true-peak miss is fixed in place: the audio is re-normalised (common.loudnorm), the video
stream-copied, then the file is checked again. Nothing else is changed automatically.
"""
import argparse, json, os, subprocess, sys
from common import RATES, LUFS, TP, TP_MAX, LUFS_TOL, SHORT_MAX_S, measure_loudness, loudnorm

YT_SHORT_MAX = 180.0


def probe(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', path],
                       capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f'{path}: not a readable video ({r.stderr.strip()[:200]})')
    return json.loads(r.stdout)


def moov_first(path):
    """True when the moov atom comes before mdat (mp4 +faststart)."""
    with open(path, 'rb') as f:
        pos = 0; size = os.path.getsize(path)
        while pos < size:
            f.seek(pos); h = f.read(16)
            if len(h) < 8:
                return False
            n = int.from_bytes(h[:4], 'big'); kind = h[4:8]
            if kind == b'moov':
                return True
            if kind == b'mdat':
                return False
            n = int.from_bytes(h[8:16], 'big') if n == 1 else (size - pos if n == 0 else n)
            pos += max(n, 8)
    return False


def mmss(s):
    return f"{int(s // 60)}:{s % 60:05.2f}"


def kind_of(path):
    name = os.path.basename(path)
    return 'preview' if '_preview' in name or '_540p' in name else 'final'


def check(path, e=None, kind=None, frames=None, fix=False, quiet=False):
    """Check one file; print the rows and the summary line. Returns True when nothing FAILs."""
    name = os.path.basename(path)
    kind = kind or kind_of(name)
    j = probe(path); v = next((s for s in j['streams'] if s['codec_type'] == 'video'), None)
    au = next((s for s in j['streams'] if s['codec_type'] == 'audio'), None)
    rows = []

    def row(what, ok, got, want=''):
        rows.append((what, ok if isinstance(ok, str) else ('PASS' if ok else 'FAIL'), got, want))

    if v is None:
        row('video', False, 'no video stream')
        return report(path, rows, '')
    short = (e['format'] == 'short') if e else int(v['height']) > int(v['width'])
    if frames is None and e:
        frames = e['total_frames']
    small = '_540p' in name                                     # the 540p phone copy of a preview
    # video codec
    if kind == 'final':
        ok = v['codec_name'] == 'hevc' and 'Main 10' in v.get('profile', '') and v.get('codec_tag_string') == 'hvc1'
        row('video', ok, f"{v['codec_name']} {v.get('profile', '')} {v.get('codec_tag_string', '')}", 'hevc Main 10 hvc1')
    else:
        row('video', v['codec_name'] in ('h264', 'hevc'), f"{v['codec_name']} {v.get('profile', '')}", 'h264')
    # size
    want = {('final', True): (1440, 2560), ('final', False): (3840, 2160),
            ('preview', True): (1080, 1920), ('preview', False): (1280, 720)}[(kind, short)]
    wh = (int(v['width']), int(v['height']))
    if small:
        row('size', 'PASS' if wh[0] * want[1] == wh[1] * want[0] else 'FAIL', f'{wh[0]}x{wh[1]}', 'same aspect, phone copy')
    else:
        row('size', wh == want, f'{wh[0]}x{wh[1]}', f'{want[0]}x{want[1]}')
    rate = v['r_frame_rate']
    if kind == 'preview':
        row('fps', rate == RATES[30], rate, RATES[30])
    elif e:
        row('fps', rate == e['_rate'], rate, e['_rate'])
    else:
        row('fps', 'PASS' if rate == RATES[60] else 'WARN' if rate == RATES[30] else 'FAIL', rate, RATES[60])
    n = int(v.get('nb_frames') or 0)
    if frames and not small:
        row('frames', n == frames, str(n), str(frames))
    vdur = float(v.get('duration') or j['format']['duration'])
    # audio
    lm = None
    if au is None:
        row('audio', False, 'no audio stream', 'AAC 48 kHz stereo')
    else:
        adur = float(au.get('duration') or vdur)
        row('length', abs(adur - vdur) <= 0.1, f'video {vdur:.2f} s, audio {adur:.2f} s', 'within 0.1 s')
        row('audio', au['codec_name'] == 'aac' and au.get('sample_rate') == '48000' and au.get('channels') == 2,
            f"{au['codec_name']} {au.get('sample_rate')} Hz {au.get('channels')} ch", 'aac 48000 Hz 2 ch')
        lm = measure_loudness(path)
        if fix and (abs(lm['I'] - LUFS) > LUFS_TOL / 2 or lm['TP'] > TP_MAX) and lm['I'] != float('-inf'):
            tmp = path + '.loud.mp4'
            vtag = ['-tag:v', 'hvc1'] if v['codec_name'] == 'hevc' else []
            br = au.get('bit_rate') and f"{max(256, round(int(au['bit_rate']) / 1000))}k" or '320k'
            print(f'  fixing loudness: {lm["I"]:.1f} LUFS / {lm["TP"]:.1f} dBTP -> {LUFS:g} LUFS / {TP:g} dBTP (video copied)')
            loudnorm(path, tmp, ['-map', '0:v:0', '-map', '0:a:0', '-c:v', 'copy', *vtag, '-c:a', 'aac', '-b:a', br,
                                 '-ar', '48000', '-movflags', '+faststart'])
            os.replace(tmp, path)
            return check(path, e, kind, frames, fix=False, quiet=quiet)
        if lm['I'] == float('-inf'):
            row('loudness', False, 'silent', f'{LUFS:g} LUFS')
        else:
            row('loudness', abs(lm['I'] - LUFS) <= LUFS_TOL, f"{lm['I']:.1f} LUFS", f'{LUFS:g} +- {LUFS_TOL:g} LU')
            row('true peak', lm['TP'] <= TP_MAX, f"{lm['TP']:.1f} dBTP", f'<= {TP_MAX:g} dBTP')
    # bitrate
    vbr = int(v.get('bit_rate') or j['format'].get('bit_rate') or 0) / 1e6
    if kind == 'final':
        lo = 30 if short else 40
        row('bitrate', 'PASS' if vbr >= lo else 'WARN', f'{vbr:.0f} Mbps', f'>= {lo} Mbps')
    if short:
        cap = (e or {}).get('max_seconds', SHORT_MAX_S)
        row('Short length', vdur <= min(cap, YT_SHORT_MAX) + 0.05, mmss(vdur), f'<= {min(cap, YT_SHORT_MAX):.0f} s')
    row('faststart', 'PASS' if moov_first(path) else 'WARN', 'moov first' if moov_first(path) else 'moov at the end',
        'moov before mdat')
    fps = {RATES[30]: '29.97', RATES[60]: '59.94'}.get(rate, rate)
    summ = (f"{mmss(vdur)}, {wh[0]}x{wh[1]}, {fps} fps, {v['codec_name'].upper().replace('H264', 'H.264')}"
            f"{' ' + v['profile'] if kind == 'final' and v.get('profile') else ''}, {vbr:.{0 if vbr >= 10 else 1}f} Mbps"
            + (f", AAC {int(au['sample_rate']) // 1000} kHz {'stereo' if au.get('channels') == 2 else str(au.get('channels')) + ' ch'}"
               if au else '') + (f", {lm['I']:.1f} LUFS, {lm['TP']:.1f} dBTP" if lm and lm['I'] != float('-inf') else ''))
    return report(path, rows, summ, quiet)


def report(path, rows, summ, quiet=False):
    bad = [r for r in rows if r[1] == 'FAIL']
    for what, st, got, want in rows:
        if not quiet or st != 'PASS':
            print(f"  {st:4}  {what:12} {got}" + (f"   (want {want})" if st != 'PASS' and want else ''))
    print(f"QC {'FAIL' if bad else 'PASS'}  {os.path.basename(path)}: {summ}")
    return not bad


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('files', nargs='+')
    ap.add_argument('--edit', help='the edit file: expected format, frames and Short length')
    ap.add_argument('--frames', type=int, help='expected frame count (default: the edit\'s total_frames)')
    ap.add_argument('--kind', choices=['final', 'preview'], help='default: preview when the name has _preview')
    ap.add_argument('--fix', action='store_true', help='re-normalise the audio in place when loudness / true peak is off')
    a = ap.parse_args()
    from common import load
    ok = True
    for f in a.files:
        kind = a.kind or kind_of(f)
        ok &= check(f, load(a.edit, final=kind == 'final') if a.edit else None, kind, a.frames, a.fix)
    sys.exit(0 if ok else 1)
