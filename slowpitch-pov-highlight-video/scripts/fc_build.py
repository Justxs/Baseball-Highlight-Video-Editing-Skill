"""Write one FilmCraft sequence per edit file into a saved FilmCraft project.

  python3 fc_build.py --project SAVED.fcproj --out NAME_EDIT.fcproj EDIT1.json [EDIT2.json ...]

SAVED.fcproj = the project you saved in FilmCraft after importing (GUI) the 4K originals and the
helper layers from `render.py assets` (cards / _BG.mp4 / _Music.wav). FilmCraft must import the media
itself so it fills in durations, frame rates and colour info; this script only adds sequences.
Grades come from lumetri_fit.json (grade.py fit) next to the first edit file.
"""
import argparse, copy, fnmatch, json, os, re
from common import load

TPS = 254016000000                        # FilmCraft ticks per second
HERE = os.path.dirname(os.path.abspath(__file__))

ap = argparse.ArgumentParser()
ap.add_argument('--project', required=True); ap.add_argument('--out', required=True)
ap.add_argument('--templates', default=os.path.join(HERE, '..', 'assets', 'filmcraft_templates.json'))
ap.add_argument('--win-dir', help=r'project folder on the PC, e.g. C:\Users\JustasPranauskis\Videos\Warsaw; '
                                   'writes <out>_export.ps1 with one filmcraft-cli export per sequence')
ap.add_argument('edits', nargs='+')
a = ap.parse_args()

d = json.load(open(a.project)); P = d['project']; T = json.load(open(a.templates))
edits = [load(f) for f in a.edits]
fit = json.load(open(os.path.join(edits[0]['_dir'], 'lumetri_fit.json')))

# media items: drop duplicates (a repeated import), index by file name
seen, dup = {}, set()
for k in sorted(P['items'], key=int):
    v = P['items'][k]
    if 'Media' not in v['kind']:
        continue
    if v['name'].lower() in seen:
        dup.add(int(k))
    else:
        seen[v['name'].lower()] = int(k)
for k in dup:
    del P['items'][str(k)]
P['root']['children'] = [c for c in P['root']['children'] if c.get('Item') not in dup]
if dup:
    print('removed duplicate media items:', sorted(dup))


def media(name_or_pattern):
    hits = [k for n, k in seen.items() if fnmatch.fnmatch(n, name_or_pattern.lower())]
    if len(hits) != 1:
        raise SystemExit(f'expected exactly one media item matching {name_or_pattern}, found {len(hits)}: import it in FilmCraft first')
    item = P['items'][str(hits[0])]
    return hits[0], item['name'], item['kind']['Media']['info']


nid = [P['next_id']]


def new_id():
    nid[0] += 1
    return nid[0] - 1


def lumetri(g):
    e = copy.deepcopy(T['lumetri']); p = e['params']
    for k, v in (('contrast', 0.0), ('temperature', 0.0), ('tint', 0.0), ('exposure', 0.0), ('vignette_amount', 0.0),
                 ('saturation', g['saturation']), ('creative_sat', 100.0), ('vibrance', 0.0), ('faded_film', 0.0), ('sharpen', 0.0)):
        p[k]['value'] = {'Float': float(v)}
    p['vignette_on']['value'] = {'Bool': False}
    for ch, key in enumerate(('curve_red', 'curve_green', 'curve_blue')):
        p[key]['value'] = {'Curve': [[x, y] for x, y in g['curves'][ch]]}
    p['curve_luma']['value'] = {'Curve': [[0.0, 0.0], [1.0, 1.0]]}
    return e


def vclip(item, name, info, start_f, nframes, src_s, canvas, anchor, scale, grade=None):
    tpf = TPS * 1001 // 30000
    fr = info['video']['frame_rate']; src_tpf = TPS * fr['den'] // fr['num']
    c = copy.deepcopy(T['video_clip'])
    c.update(id=new_id(), item=item, name=name, start=start_f * tpf, duration=nframes * tpf,
             source_in=round(src_s * fr['num'] / fr['den']) * src_tpf, link=None, label='Iris')
    mot = next(x for x in c['effects'] if x['effect'] == 'motion')['params']
    mot['position']['value'] = {'Vec2': {'x': canvas[0] / 2, 'y': canvas[1] / 2}}
    mot['anchor']['value'] = {'Vec2': {'x': float(anchor[0]), 'y': float(anchor[1])}}
    mot['scale']['value'] = {'Float': float(scale)}
    c['effects'] = ([lumetri(grade)] if grade else []) + c['effects']
    if c['source_in'] + c['duration'] > info['duration']:
        raise SystemExit(f'{name}: segment runs past the end of the source clip')
    return c


def slug(s):
    return re.sub(r'[^A-Za-z0-9]+', '_', s).strip('_')


sids = []
for e in edits:
    short = e['format'] == 'short'
    W, H = (1440, 2560) if short else (3840, 2160)
    tpf = TPS * 1001 // 30000
    seq = copy.deepcopy(T['sequence'])
    seq['settings'].update(width=W, height=H, frame_rate={'num': 30000, 'den': 1001}, preset='Custom',
                           max_bit_depth=True, max_render_quality=True)
    tracks = []
    def track(kind, name):
        t = copy.deepcopy(T[kind]); t.update(id=new_id(), name=name, items=[], transitions=[]); return t
    v_main = track('video_track', '4K play' if short else 'Video 1')
    if short:
        v_bg = track('video_track', 'Background + titles')
        k, nm, info = media(f"{e['name']}_BG.mp4")
        v_bg['items'].append(vclip(k, nm, info, 0, e['total_frames'], 0.0, (W, H), (W / 2, H / 2), 100.0))
    glob4k = e.get('clip_glob', 'DJI_*_{clip}_D.LRF').rsplit('.', 1)[0] + '.MP4'
    ncard = 0
    for it in e['timeline']:
        if 'card' in it:
            ncard += 1
            k, nm, info = media(f"Card_{ncard:02d}_{slug(it['card'].get('title', 'card'))}.mp4")
            v_main['items'].append(vclip(k, nm, info, it['start_f'], it['frames'], 0.0, (W, H), (W / 2, H / 2), 100.0))
            continue
        k, nm, info = media(glob4k.format(clip=it['clip']))
        sw, sh = info['video']['width'], info['video']['height']
        if short:     # 4:5 centre of the 4K frame, 1800 px tall at 1440x2560 (canvas edge crops the sides)
            anchor, scale = (sw / 2, sh / 2), 100.0 * (H * 1350 / 1920) / sh
        else:         # optional left crop as a fraction of width, kept 16:9 and vertically centred
            cr = it.get('crop', 0.0)
            anchor, scale = (sw / 2 + cr * sw / 2, sh / 2), 100.0 / (1 - cr) * W / sw
        g = fit[nm.rsplit('.', 1)[0]]
        v_main['items'].append(vclip(k, nm, info, it['start_f'], it['frames'], it['start'], (W, H), anchor, scale, grade=g))
    a_mus = track('audio_track', 'Music')
    k, nm, info = media(f"{e['name']}_Music.wav")
    m = copy.deepcopy(T['audio_clip'])
    m.update(id=new_id(), item=k, name=nm, start=0, duration=min(e['total_frames'] * tpf, info['duration']),
             source_in=0, link=None, label='Caribbean')
    for fx in m['effects']:
        if fx['effect'] == 'volume':
            fx['params']['level']['value'] = {'Float': 0.0}          # the demo template ships at -14 dB
    a_mus['items'].append(m)
    a2 = track('audio_track', 'Audio 2')
    seq.update(video_tracks=([v_bg, v_main] if short else [v_main, track('video_track', 'Video 2')]),
               audio_tracks=[a_mus, a2])
    for t in seq['video_tracks'] + seq['audio_tracks']:            # contiguity check
        end = 0
        for c in t['items']:
            assert c['start'] == end, f"gap/overlap in {t['name']} at {c['name']}"
            end = c['start'] + c['duration']
    sid = new_id(); sids.append(sid)
    P['items'][str(sid)] = {'id': sid, 'name': e.get('title', e['name']), 'label': 'Forest',
                            'kind': {'Sequence': seq}, 'metadata': {}, 'created': sid}
    P['root']['children'].append({'Item': sid})
    print(f"{e['name']}: {W}x{H}, {len(v_main['items'])} items, {e['total_frames']} frames ({e['duration']:.2f} s)")
P['next_id'] = nid[0]
d['view'] = {'open_sequences': sids, 'active_sequence': sids[0],
             'sequences': {str(s): {'pps': 40.0, 'scroll': 0.0, 'v_scroll': 0.0, 'a_scroll': 0.0, 'video_track_h': 60.0,
                                    'audio_track_h': 56.0} for s in sids},
             'playheads': {str(s): 0 for s in sids}}
json.dump(d, open(a.out, 'w'), ensure_ascii=False, separators=(',', ':'))
print('wrote', a.out)

if a.win_dir:   # headless GPU export with filmcraft-cli (H.265 NVENC; H.265 has no 2-pass, so VBR 1 pass)
    CLI = r'C:\Program Files\ArtCraft\FilmCraft\filmcraft-cli.exe'
    wd = a.win_dir.rstrip('\\'); proj = wd + '\\' + os.path.basename(a.out)
    L = ['$ErrorActionPreference = "Stop"', f'$cli = "{CLI}"', f'$proj = "{proj}"', '']
    for e, sid in zip(edits, sids):
        short = e['format'] == 'short'
        kb, mx = (50000, 80000) if short else (70000, 100000)
        out = wd + '\\' + e['name'] + ('.mp4' if short else '_4K.mp4')     # landscape: <name>_4K.mp4, like the Nov 25 upload
        req = {'path': out, 'sequence': sid, 'format': 'hevc', 'hardwareEncoding': 'auto', 'bitrateMode': 'vbr1Pass',
               'bitrateKbps': kb, 'settings': {'maxBitrateKbps': mx, 'renderAtMaxDepth': True, 'maxRenderQuality': True,
                                               'gpuRendering': 'auto', 'audio': {'codec': 'aac', 'bitrate_kbps': 320}},
               'wait': True}
        # one-line .jsonl + `run`: Windows PowerShell 5.1 mangles the quotes of an inline `exec` JSON argument
        jl = os.path.splitext(a.out)[0] + f'_export_{sid}.jsonl'
        open(jl, 'w', encoding='utf-8', newline='\n').write(json.dumps({'id': 'file.exportMedia', 'params': req}) + '\n')
        jw = wd + '\\' + os.path.basename(jl)
        L += [f'Write-Host "Exporting {e["name"]} ({e["duration"]:.1f} s, sequence {sid}) -> {out}"',
              f'& $cli --project $proj --compact run "{jw}"', 'if ($LASTEXITCODE) { throw "export failed" }',
              f'& $cli probe "{out}"', '']
    L += ['# remove any .<name>.fcproj.lock the CLI left behind before opening the project in the GUI (FilmCraft must be closed)',
          'Get-ChildItem -Force (Split-Path $proj) -Filter ".*.fcproj.lock" | Remove-Item -Force']
    ps = os.path.splitext(a.out)[0] + '_export.ps1'
    open(ps, 'w', newline='\r\n').write('\n'.join(L) + '\n')
    print('wrote', ps, '(sequences:', ', '.join(f"{e['name']}={s}" for e, s in zip(edits, sids)) + ')')
