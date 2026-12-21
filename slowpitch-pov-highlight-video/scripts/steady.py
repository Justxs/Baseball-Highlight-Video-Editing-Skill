"""Steady camera path for plays marked "stabilise": measured once, then used by the preview, the cards and the final.

  python steady.py EDIT.json [EDIT2.json ...]     # optional: render.py and final.py do this themselves when needed

A POV camera shakes by TURNING, so the picture is corrected by turning it back through a model of the lens (made for
the DJI Osmo Nano on 2026-12-19) instead of sliding and scaling a flat frame. It replaced ffmpeg's vid.stab, which
was not strong enough for the indoor game footage and worked in 8 bit; this keeps the 10 bits of the originals.
  1. track    the camera's rotation between consecutive frames, from points followed at 1280x720 (the 4K original when
              it is there, else the proxy); people moving through the picture are outvoted
  2. smooth   the smoothest path that never shows an edge inside a fixed crop. The crop depends on the measured
              shake: 8 % zoom for a calm play, 12 % for a shaky one, 18 % for a run. More was "too much closed in"
              (user, 2026-12-19); "stabilise": {"max_zoom": 10} caps it lower for one play
  3. warp     every frame is redrawn along that path while it is rendered (render.py, cards.py, final.py)
Steps 1 + 2 are stored in steady/<clip>_f<frames>_z<zoom>.npz next to the edit file, so the final moves exactly like the
approved preview. Delete that folder to measure again. Needs: pip install opencv-python-headless scipy
"""
import glob, os, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from common import load, original, proxy, stab_opts

FS = 60000 / 1001                      # the paths are stored at the originals' rate; proxy frame k = original frame 2k
F, K1, K2 = 545.5, 0.4456, -0.0536     # lens: focal length (px at 1280 wide) and distortion
TW, TH = 1280, 720                     # frame the lens numbers and the tracking refer to
CENTRE = np.array([(TW - 1) / 2, (TH - 1) / 2])
PAD = 1.0                              # s measured before and after a play
NEED = 0.7                             # s of that which a card dissolve can use
TAGS = 'setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709'


# ---------------------------------------------------------------- lens

def ray(p, f=F):
    """Unit viewing direction of each picture point (px at 1280x720)."""
    x = (p - CENTRE) / f; r = np.hypot(x[..., 0], x[..., 1]) + 1e-9; th = np.arctan(r)
    for _ in range(8):
        th = th - (th + K1 * th ** 3 + K2 * th ** 5 - r) / (1 + 3 * K1 * th ** 2 + 5 * K2 * th ** 4)
    s = np.sin(th) / r
    return np.stack([x[..., 0] * s, x[..., 1] * s, np.cos(th)], -1)


def project(d):
    """Picture point (px at 1280x720) of each viewing direction."""
    th = np.arccos(np.clip(d[..., 2], -1, 1)); r = F * (th + K1 * th ** 3 + K2 * th ** 5)
    n = np.hypot(d[..., 0], d[..., 1]) + 1e-9
    return np.stack([d[..., 0] / n * r, d[..., 1] / n * r], -1) + CENTRE


# ---------------------------------------------------------------- 1. track

def cuda(_cache=[]):
    """Can ffmpeg decode on an NVIDIA GPU here?"""
    if not _cache:
        _cache.append(subprocess.run(['ffmpeg', '-v', 'quiet', '-init_hw_device', 'cuda', '-f', 'lavfi', '-i',
                                      'color=s=64x64:d=0.1', '-f', 'null', '-'], capture_output=True).returncode == 0)
    return _cache[0]


def video_info(src):
    """(width, height, frames per second)"""
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height,r_frame_rate',
                        '-of', 'csv=p=0', src], capture_output=True, text=True, check=True).stdout.strip().split(',')
    n, d = r[2].split('/')
    return int(r[0]), int(r[1]), int(n) / int(d)


def fit_rotation(a, b, w):
    U, _, V = np.linalg.svd((b * w[:, None]).T @ a)
    return U @ np.diag([1, 1, np.linalg.det(U @ V)]) @ V


def follow(g0, g1):
    """Points of frame g0 and where they are in g1 (checked by following them back)."""
    import cv2
    p = cv2.goodFeaturesToTrack(g0, 300, 0.008, 18)
    if p is None:
        return np.empty((0, 2)), np.empty((0, 2))
    kw = dict(winSize=(27, 27), maxLevel=5)
    q, s, _ = cv2.calcOpticalFlowPyrLK(g0, g1, p, None, **kw); b, s2, _ = cv2.calcOpticalFlowPyrLK(g1, g0, q, None, **kw)
    ok = (s[:, 0] == 1) & (s2[:, 0] == 1) & (np.abs(b - p).max((1, 2)) < .8)
    return p[ok, 0].astype(np.float64), q[ok, 0].astype(np.float64)


def rotation(p, q):
    """Camera rotation that explains the point motion: RANSAC, then a reweighted fit. (3x3, inliers, median error px)"""
    if len(p) < 12:
        return np.eye(3), 0, 99.0
    a, b = ray(p), ray(q); rng = np.random.default_rng(len(p)); best, R = -1, np.eye(3)
    for _ in range(40):
        i = rng.integers(0, len(a), 3); M = fit_rotation(a[i], b[i], np.ones(3))
        n = (np.linalg.norm(a @ M.T - b, axis=1) * F < 2.0).sum()
        if n > best:
            best, R = n, M
    for _ in range(6):
        err = np.linalg.norm(a @ R.T - b, axis=1) * F; R = fit_rotation(a, b, 1 / (1 + err ** 2) ** 2)
    err = np.linalg.norm(a @ R.T - b, axis=1) * F
    return R, int((err < 2).sum()), float(np.median(err))


def track(src, t0, t1):
    """Camera orientation at 59.94 fps from second t0 on. Returns (orientations n x 3 x 3, first frame number, reached the
    end of the clip)."""
    import cv2
    from scipy.spatial.transform import Rotation, Slerp
    cv2.setNumThreads(1)
    fps = video_info(src)[2]; k0 = int(np.ceil(t0 * fps - 1e-6)); want = int((t1 - t0) * fps) + 1
    dec, vf = [], f'scale={TW}:{TH},format=gray'
    if cuda():
        dec = ['-hwaccel', 'cuda', '-hwaccel_output_format', 'cuda']
        vf = f'scale_cuda={TW}:{TH}:format=nv12,hwdownload,format=nv12,extractplanes=y'
    p = subprocess.Popen(['ffmpeg', '-v', 'error', *dec, '-ss', f'{max(0, k0 - .5) / fps:.5f}', '-i', src, '-vf', vf,
                          '-fps_mode', 'passthrough', '-frames:v', str(want), '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], stdout=subprocess.PIPE)
    fits, prev, got = [], None, 0
    with ThreadPoolExecutor(max(2, (os.cpu_count() or 4) - 1)) as pool:
        while True:
            raw = p.stdout.read(TW * TH)
            if len(raw) < TW * TH:
                break
            g = np.frombuffer(raw, np.uint8).reshape(TH, TW); got += 1
            if prev is not None:
                fits.append(pool.submit(lambda x, y: rotation(*follow(x, y)), prev, g))
                if len(fits) > 60:
                    fits[-60].result()                     # keep only about a second of frames in memory
            prev = g
        fits = [f.result() for f in fits]
    p.stdout.close(); p.wait()
    if got < 2:
        raise SystemExit(f'stabilise: no frames at {t0:.2f} s in {src}')
    v = Rotation.from_matrix(np.array([f[0] for f in fits])).as_rotvec()
    bad = np.array([f[1] < 12 or f[2] > 3.5 for f in fits]); good = np.flatnonzero(~bad)
    if len(good):                                          # a blurred frame: take the motion of its neighbours
        for k in range(3):
            v[bad, k] = np.interp(np.flatnonzero(bad), good, v[good, k])
    P = [np.eye(3)]
    for r in Rotation.from_rotvec(v).as_matrix():
        P.append(r @ P[-1])
    P = np.array(P); n0 = int(round(k0 * FS / fps)); t = (n0 + np.arange(int((got - 1) * FS / fps + 1e-6) + 1)) / FS * fps - k0
    if abs(fps - FS) > 0.01:                               # tracked on a 29.97 fps file: fill in the frames between
        P = Slerp(np.arange(len(P)), Rotation.from_matrix(P))(np.clip(t, 0, len(P) - 1)).as_matrix()
    return P, n0, got < want


# ---------------------------------------------------------------- 2. smooth

def border(z):
    """Viewing directions along the edge of the output picture at crop zoom z."""
    a = np.linspace(0, TW - 1, 13); b = np.linspace(0, TH - 1, 9)
    return ray(np.r_[np.c_[a, 0 * a], np.c_[a, 0 * a + TH - 1], np.c_[0 * b, b], np.c_[0 * b + TW - 1, b]], F * z)


def average(P, sigma):
    """Gaussian-weighted mean orientation around each frame (sigma in frames)."""
    n = len(P); j = np.arange(n); W = np.exp(-.5 * ((j[None] - j[:, None]) / sigma) ** 2); W /= W.sum(1, keepdims=True)
    U, _, V = np.linalg.svd((W @ P.reshape(n, 9)).reshape(n, 3, 3))
    D = np.tile(np.eye(3), (n, 1, 1)); D[:, 2, 2] = np.linalg.det(U @ V)
    return U @ D @ V


def margin(C, B):
    """Px between the output's edge and the source picture's edge, per frame (negative = a black edge would show)."""
    d = np.einsum('nji,bj->nbi', C, B); p = project(d); p[d[..., 2] < .05] = -1e4
    return np.minimum(np.minimum(p[..., 0], TW - 1 - p[..., 0]), np.minimum(p[..., 1], TH - 1 - p[..., 1])).min(1)


def correction(P, z, up=0.2):
    """Per-frame turn C that gives the smoothest path inside crop zoom z (source ray = C^T * output ray): smooth hard, push
    back inside the crop, repeat with ever lighter smoothing. up = where the crop sits in its room (a bit high)."""
    from scipy.spatial.transform import Rotation
    pitch = Rotation.from_rotvec([np.arctan(-up * (1 - 1 / z) * (TH / 2) / F), 0, 0]).as_matrix()
    B = border(z); Pt = P.transpose(0, 2, 1); S = average(P, .7 * FS)
    for sg in [0] + [12] * 14 + [9] * 10 + [7] * 8 + [5] * 6 + [3.5] * 4:
        if sg:
            S = average(S, sg)
        v = Rotation.from_matrix(S @ Pt).as_rotvec(); lo = np.zeros(len(P)); hi = np.ones(len(P))

        def fits(k):
            return margin(pitch @ Rotation.from_rotvec(v * k[:, None]).as_matrix(), B) > 3.0
        whole = fits(hi)
        for _ in range(9):                                 # largest share of the correction that stays inside
            m = (lo + hi) / 2; g = fits(m); lo = np.where(g, m, lo); hi = np.where(g, hi, m)
        S = Rotation.from_rotvec(v * np.where(whole, 1.0, lo)[:, None]).as_matrix() @ P
    return pitch @ S @ Pt


def shake(P):
    """How shaky: rms of the fast part (over ~1.5 Hz) of the camera's turning, in px per 1/30 s at 720p."""
    from scipy.ndimage import gaussian_filter1d
    from scipy.spatial.transform import Rotation
    if len(P) < 4:
        return 0.0
    v = Rotation.from_matrix(P[2:] @ P[:-2].transpose(0, 2, 1)).as_rotvec() * F
    return float(np.sqrt(((v - gaussian_filter1d(v, 10, axis=0)) ** 2).sum(1).mean()))


# ---------------------------------------------------------------- stored paths

def wanted(e):
    """[(clip, first second, last second, zoom cap)] of everything in the edit that is stabilised."""
    out = []
    for it in e['timeline']:
        o = stab_opts(it)
        if not o:
            continue
        cap = 1 + o['max_zoom'] / 100
        if 'clip' in it:
            out.append((it['clip'], it['start'], it['_src_end'], cap))
        elif not it['card'].get('still'):                  # a card's moving background
            t = it['card'].get('bg_time', 1.0); out.append((it['card']['bg_clip'], t, t + it['frames'] / it['_fps'], cap))
    return out


def find(e, clip, a, b, cap, _cache={}):
    """The stored path that covers seconds a..b of a clip within the zoom cap, or None."""
    for f in sorted(glob.glob(os.path.join(e['_dir'], 'steady', f'{clip}_f*.npz')), key=os.path.getmtime):   # oldest first:
        # a span added later for another edit must not change a play that was already approved
        key = (f, os.path.getmtime(f))
        if key not in _cache:
            with np.load(f) as d:
                _cache[key] = {k: d[k] for k in d.files}
        d = _cache[key]; t0 = int(d['n0']) / FS; t1 = t0 + len(d['C']) / FS
        if d['z'] <= cap + 1e-6 and t0 <= max(0.02, a - NEED) and (b + NEED <= t1 or (d['eof'] and a < t1)):
            return d
    return None


def path_of(e, it):
    """The path of a stabilised play, or None when it is not stabilised."""
    o = stab_opts(it)
    return find(e, it['clip'], it['start'], it['_src_end'], 1 + o['max_zoom'] / 100) if o else None


def ensure(e):
    """Measure and smooth whatever the edit stabilises and has no stored path yet."""
    todo = {}
    for clip, a, b, cap in wanted(e):
        if find(e, clip, a, b, cap) is None:
            todo.setdefault(clip, []).append([max(0.0, a - PAD), b + PAD, cap])
    for clip, spans in sorted(todo.items()):
        spans.sort(); merged = [spans[0]]
        for s in spans[1:]:
            if s[0] <= merged[-1][1]:
                merged[-1][1:] = [max(merged[-1][1], s[1]), min(merged[-1][2], s[2])]
            else:
                merged.append(s)
        try:
            src = original(e, clip)
        except FileNotFoundError:
            src = proxy(e, clip)
        for a, b, cap in merged:
            P, n0, eof = track(src, a, b); s0 = shake(P)
            z = min(cap, 1.08 if s0 < 2 else 1.12 if s0 < 5 else 1.18); C = correction(P, z)
            d = os.path.join(e['_dir'], 'steady'); os.makedirs(d, exist_ok=True)
            np.savez(os.path.join(d, f'{clip}_f{n0}-{n0 + len(C)}_z{100 * z:.0f}.npz'), C=C, z=z, n0=n0, eof=eof)
            print(f'stabilise {clip} {a:.1f}-{b:.1f} s: shake {s0:.1f} -> {shake(C @ P):.1f}, zoom {100 * (z - 1):.0f} %'
                  + ('' if src.upper().endswith('.MP4') else ' (measured on the proxy)'), flush=True)


# ---------------------------------------------------------------- 3. warp

def lerp_matrix(grid, n):
    """n x len(grid) weights that interpolate values on grid points to every pixel 0..n-1."""
    x = np.arange(n); i = np.clip(np.searchsorted(grid, x, side='right') - 1, 0, len(grid) - 2)
    t = (x - grid[i]) / (grid[i + 1] - grid[i]); A = np.zeros((n, len(grid)), np.float32); A[x, i] = 1 - t; A[x, i + 1] = t
    return A


def turn_at(C, i):
    """The correction at (fractional) frame i of a path; the ends hold."""
    i = min(max(i, 0.0), len(C) - 1.0); k = int(i); f = i - k
    if f < 0.05 or k + 1 >= len(C):
        return C[k]
    if f > 0.95:
        return C[k + 1]
    U, _, V = np.linalg.svd((1 - f) * C[k] + f * C[k + 1])
    return U @ V


def feed(path, src, t, out, deep, info, count=None):
    """Write the steadied frames of src from second t on to `out`, until the reader closes it or the clip ends."""
    import cv2
    W, H, fps = info; C, z, n0 = path['C'], float(path['z']), int(path['n0'])
    px, dt = ('p010le', np.uint16) if deep else ('nv12', np.uint8)
    gx = np.linspace(0, W - 1, 121); gy = np.linspace(0, H - 1, 69); AX, AY = lerp_matrix(gx, W).T, lerp_matrix(gy, H)
    k = TW / W; R = ray(np.stack(np.meshgrid((gx + .5) * k - .5, (gy + .5) * k - .5), -1).reshape(-1, 2), F * z)
    i = max(0, int(np.ceil(t * fps - 1e-2)))
    p = subprocess.Popen(['ffmpeg', '-v', 'fatal', *(['-hwaccel', 'cuda'] if deep and cuda() else []), '-ss',
                          f'{max(0, i - .5) / fps:.5f}', '-i', src, *(['-frames:v', str(count)] if count else []),
                          '-fps_mode', 'passthrough', '-pix_fmt', px, '-f', 'rawvideo', '-'], stdout=subprocess.PIPE, bufsize=0)
    buf = np.empty(W * H * 3 // 2, dt); mv = memoryview(buf).cast('B')
    try:
        while True:
            got = 0
            while got < len(mv):
                r = p.stdout.readinto(mv[got:])
                if not r:
                    return
                got += r
            Y = buf[:W * H].reshape(H, W); UV = buf[W * H:].reshape(H // 2, W // 2, 2)
            s = ((project(R @ turn_at(C, i / fps * FS - n0)) + .5) / k - .5).reshape(len(gy), len(gx), 2).astype(np.float32)
            mx, my = AY @ s[..., 0] @ AX, AY @ s[..., 1] @ AX
            cx, cy = (cv2.resize(m, (W // 2, H // 2), interpolation=cv2.INTER_AREA) for m in (mx, my))
            y = cv2.remap(Y, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            uv = cv2.remap(UV, (cx + .5) / 2 - .5, (cy + .5) / 2 - .5, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            for a in (y, np.ascontiguousarray(uv)):
                a = memoryview(a).cast('B'); done = 0
                while done < len(a):
                    done += out.write(a[done:])
            i += 1
    except OSError:                                        # the reader has every frame it wants and closed the pipe
        pass
    finally:
        p.stdout.close(); p.kill(); p.wait()
        try:
            out.close()
        except OSError:
            pass


def start(path, src, t, args, deep=False, count=None, **popen):
    """Run ffmpeg with the steadied frames of src from second t on as its first input; args = everything after that
    input. deep = 10 bit (the final). Returns (process, feeding thread)."""
    info = video_info(src); W, H, fps = info
    if abs(W / H - TW / TH) > 0.01:
        raise SystemExit(f'stabilise: {src} is {W}x{H}; the lens model is for 16:9 video')
    rate = '60000/1001' if abs(fps - FS) < 0.01 else '30000/1001' if abs(fps - FS / 2) < 0.01 else f'{fps:.5f}'
    q = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'p010le' if deep else 'nv12',
                          '-s', f'{W}x{H}', '-r', rate, '-i', '-', *args], stdin=subprocess.PIPE, bufsize=0, **popen)
    th = threading.Thread(target=feed, args=(path, src, t, q.stdin, deep, info, count), daemon=True); th.start()
    return q, th


def run(path, src, t, args, deep=False):
    """start() and wait; stops with an error when ffmpeg fails."""
    q, th = start(path, src, t, args, deep); rc = q.wait(); th.join()
    if rc:
        raise SystemExit(f'ffmpeg failed ({rc}) on the stabilised play {os.path.basename(src)} @{t:.2f}')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for f in sys.argv[1:]:
        ensure(load(f))
