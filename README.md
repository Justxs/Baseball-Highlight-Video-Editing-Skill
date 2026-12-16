# Slowpitch POV highlight video skill

A Claude skill that turns DJI action-camera slowpitch softball footage into colour-corrected, music-synced
YouTube videos or vertical Shorts, rendered with ffmpeg on the GPU (HEVC Main10 NVENC) from the 4K originals.

The skill is in [`slowpitch-pov-highlight-video/`](slowpitch-pov-highlight-video/SKILL.md):
`SKILL.md` (workflow), `scripts/` (proxies, play finding, music, grading, title cards, previews, checks,
GPU final render, YouTube extras, transition stingers and audio listening with
[earshot](https://github.com/Leonxlnx/earshot)), `references/` (edit file format, video history).

Install: zip the `slowpitch-pov-highlight-video` folder and upload it as a skill. The Anton, DM Sans and
Poppins fonts (OFL) are not committed; `scripts/preflight.sh` downloads them and installs earshot (MIT).
The optional listening step (`scripts/listen.py`) needs earshot's listen extra and a one-time 1.1 GB model download.
