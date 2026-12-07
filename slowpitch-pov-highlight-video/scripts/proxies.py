"""Make .LRF-equivalent review proxies when the footage has none (e.g. clips copied to an SSD without the LRFs).

  python proxies.py SRC_DIR OUT_DIR [--pattern 'DJI_20260819*_D.MP4'] [--cpu]

Each DJI_..._D.MP4 becomes OUT_DIR/DJI_..._D.LRF: 1280x720, 29.97 fps, H.264 4 Mbps + AAC, same timing as the
original, so every script (hits.py, sheets.py, render.py preview, check.py) works unchanged with
footage_dir = OUT_DIR. Uses NVDEC + NVENC (about 5x realtime on the user's RTX 3050 laptop); --cpu for
libx264. Existing proxies are skipped. The originals are only read, never changed.
"""
import argparse, glob, os, subprocess, time

ap = argparse.ArgumentParser(); ap.add_argument('src'); ap.add_argument('out')
ap.add_argument('--pattern', default='DJI_*_D.MP4'); ap.add_argument('--cpu', action='store_true')
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
for f in sorted(glob.glob(os.path.join(a.src, a.pattern))):
    dst = os.path.join(a.out, os.path.basename(f).rsplit('.', 1)[0] + '.LRF')
    if os.path.exists(dst) and os.path.getsize(dst) > 0:
        continue
    t = time.time()
    if a.cpu:
        cmd = ['ffmpeg', '-v', 'error', '-y', '-i', f, '-vf', 'scale=1280:720,fps=30000/1001',
               '-c:v', 'libx264', '-preset', 'veryfast', '-b:v', '4M']
    else:
        cmd = ['ffmpeg', '-v', 'error', '-y', '-hwaccel', 'cuda', '-hwaccel_output_format', 'cuda', '-i', f,
               '-vf', 'scale_cuda=1280:720:format=nv12,fps=30000/1001', '-c:v', 'h264_nvenc', '-preset', 'p4', '-b:v', '4M']
    subprocess.run(cmd + ['-c:a', 'aac', '-b:a', '128k', '-f', 'mp4', dst], check=True)
    print(os.path.basename(dst), f'{time.time() - t:.0f} s')
