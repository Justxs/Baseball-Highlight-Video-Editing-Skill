# Slowpitch POV highlight video skill

A Claude skill that turns DJI action-camera slowpitch softball footage into colour-corrected, music-synced
YouTube videos or vertical Shorts, exported headless with FilmCraft (H.265 NVENC).

The skill is in [`slowpitch-pov-highlight-video/`](slowpitch-pov-highlight-video/SKILL.md):
`SKILL.md` (workflow), `scripts/` (play finding, music, grading, previews, checks, FilmCraft build/export,
YouTube extras), `references/` (edit file format, FilmCraft CLI, video history), `assets/` (FilmCraft templates).

Install: zip the `slowpitch-pov-highlight-video` folder and upload it as a skill. The Anton and DM Sans
fonts (OFL) are not committed; `scripts/preflight.sh` downloads them.
