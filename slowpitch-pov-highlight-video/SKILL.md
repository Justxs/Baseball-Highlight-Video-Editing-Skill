---
name: slowpitch-pov-highlight-video
description: Turn the user's DJI action-cam slowpitch softball footage (Kaunas Slowpitch, SD card or a footage folder such as D:\videos to edit) into colour-corrected, music-synced YouTube videos, aftermovies or vertical Shorts, exported with FilmCraft. Use for "make a highlight video / Shorts / aftermovie from my softball (game, training, tournament) footage", re-exporting or fixing an earlier one, YouTube title/description/thumbnail for one, and cleaning up its files.
---

# Slowpitch POV highlight video: raw footage → final export

The user plays slowpitch softball with **Kaunas Slowpitch** (Lithuania) and films POV with a DJI action
camera (OsmoNano). This skill takes a session on the SD card to a finished YouTube video or Shorts.
It was proven on the Warsaw tournament aftermovie, three training videos and the Warsaw final Shorts.
The 2026-08-19 training video was made entirely on the PC (Windows shell, no cloud transfers): that is
now the preferred route when a Windows shell is available (see "Running on the PC").

Scripts are in `scripts/`. Details: `references/edit_format.md` (the edit file), `references/filmcraft.md`
(CLI commands, GUI fallback, export settings, project JSON), `references/history.md` (past videos).

## The user's standing preferences (non-negotiable)

1. **Only action, whole plays.** No standing around. Never cut mid-swing or before a catch. Fielding runs
   **through the catch and the throw after it**. Batting runs from the pitch through contact and the run
   to first. Fungo runs until the far fielder catches and throws back. (The user corrected "cuts too early"
   twice: when in doubt, end later. Segment lengths are rounded **up** to whole beats for this reason.)
   **Catch-and-throw / long toss:** start ~1.4 s before the catch (ball visible in the air), end ~1.7 s
   **after the release** of the throw back, so the ball is well on its way to the partner; ending at the
   release was "cut too early" (Aug 19 training). Pin the release on a 0.25 s strip for every play.
   **Order:** keep plays in shooting order (clip number, then time). A warm-up throw placed after the
   batting was noticed at once.
2. **No game sound.** Original, royalty-free music only (`music.py`). Cuts land on the beat. -14 LUFS.
3. **Colour-corrected and high quality.** Final from the 4K originals.
4. **Preview first.** Send a preview for approval; the final starts only after a yes.
5. **Branding:** "KAUNAS SLOWPITCH" plus event titles like "WARSAW SLOWPITCH TOURNAMENT 2026". Keep
   titles positive and neutral (they lost the Warsaw final). Music they liked: 120 BPM stadium rock (Warsaw),
   Funk House (Aug 17), trap (Nov 25). Vary the style between videos unless asked (10 styles, each with
   progression / key / seed variants): check `references/history.md` for what was used last.
6. **Title cards: the house style** (reference: `D:\Uploaded videos\Long Form videos\Kaunas_Slowpitch_Indoor_Training_2026-11-25_4K.mp4`,
   3:16; the user points to `D:\Uploaded videos\` for "what I expect"). `cards.py` renders it:
   big white **Anton** title, optional pale-green Anton second line, short green rule, small letter-spaced
   **Poppins** third line (date `DD . MM . YYYY`, or `KAUNAS SLOWPITCH · OUTDOOR TRAINING · DD . MM . YYYY`).
   Backgrounds must stay readable: footage or a photo, darkened, at most lightly blurred.
   - **Opening card:** over live, moving footage of the session (unblurred, dimmed), e.g.
     KAUNAS SLOWPITCH / OUTDOOR TRAINING (or INDOOR TRAINING) / date; dissolves into the first play.
   - **Closing card:** SEE YOU ON THE FIELD / rule / KAUNAS SLOWPITCH · OUTDOOR TRAINING · date, on a
     **still photo** that represents the session and differs from the opening's footage (`"still": true`),
     lightly blurred, slow push-in, dissolve in from the last play, fade to black.
   - **Section cards** (one word per drill: WARM-UP, LONG TOSS, BATTING, FIELDING, TEE WORK) only in long
     videos (~3 min, like the Nov 25 one). For a ~2 min video the user wants **opening and closing cards only**.
   - Smooth transitions: text rises in line by line, rule grows, text fades before the cut, dissolves.
7. **Cleanup only on request**, after confirming which items (working files / project files / raw footage
   / final videos). The final video is deleted only if explicitly chosen.
8. **Keep the user posted.** They ask "are you stuck?" when nothing has been heard for ~5 minutes. Send a
   one-line status with what's done and an ETA whenever a step takes longer than that (renders,
   transfers, exports), and before any long wait.

## Defaults (decide, don't ask)

- Format: "video" = 16:9 landscape 4K (3840×2160, 29.97). "Shorts" = vertical 1440×2560 final
  (1080×1920 preview), **up to 60 s each** (the user prefers short ones; YouTube allows up to 3 min, so
  only go longer when the user asks, via `max_seconds` in the edit file). For a game, make 2–3 Shorts:
  batting, fielding, recap with the handshake line at the end.
- Length: a training video uses every good play (the Aug 19 one: 21 plays, 1:59; Nov 25: 3:16). A tournament aftermovie uses the best plays per
  game with a card per game (the cards also become YouTube chapters).
- Only ask when the session is ambiguous (which date/clips) or the user names something you can't find.

## Environment

- **Footage:** the user may instead give a folder (e.g. `D:\videos to edit`, an external SSD) holding only
  the `_D.MP4` originals, no `.LRF`: run `scripts/proxies.py` to make LRF-equivalent proxies on C: first.
  Never write to D:. Finished videos live in `D:\Uploaded videos\{Long Form videos,Shorts}`: read them to
  learn the expected look and to check what has already been made.
- **Camera:** the SD card is `D:` → `D:\DCIM\DJI_001\DJI_YYYYMMDDHHMMSS_NNNN_D.MP4` = 4K 3840×2160 **HEVC
  10-bit 59.94 fps**, plus `.LRF` proxy = 1280×720 29.97 fps, **same timing**. Review and previews use only
  the LRFs. If `D:` is missing, the card isn't in: ask the user to insert it.
- **Output on C:**: `C:\Users\JustasPranauskis\Videos\<Project>\` (videos, assets, FilmCraft projects).
  `build.ps1` checks free space on C: and copies the originals there only if they fit with the exports
  and 5 GB to spare; otherwise it imports from the card and says so (the card must then stay in).
- **PC (Windows):** FilmCraft 0.21.1 with `filmcraft-cli.exe` (`references/filmcraft.md`), Python 3.12
  as `python` (`python3` is a Store stub). **ffmpeg 9.1** installed 2026-12-07 (`winget install Gyan.FFmpeg`;
  in Git Bash add `/c/Users/JustasPranauskis/AppData/Local/Microsoft/WinGet/Links` to PATH). NVIDIA RTX 3050
  laptop GPU: NVDEC + NVENC (H.264/H.265). Fonts: Poppins is installed for the user
  (`%LOCALAPPDATA%\Microsoft\Windows\Fonts`); Anton/DM Sans come from `preflight.sh` (ask before downloading).
- **Two ways onto the PC**, often only one at a time:
  - *Folder tools* (`device_list_dir`, `device_stage_files`, `device_commit_files`, `device_bash`):
    transfers, and ffmpeg checks in `device_bash`, which is a **Linux VM**: it can't run Windows programs
    and can't mount `D:` (use `device_list_dir` / `device_stage_files` for the card, File Explorer to
    delete there).
  - *A Windows shell* (Remote Control session): runs `filmcraft-cli`, PowerShell, `python`, copies D:→C:.
  Batch the work: commit everything first, then do all CLI work in one Windows-shell visit, then verify
  with folder tools. No Windows shell available → GUI fallback (computer use) in `references/filmcraft.md`.
- Transfer limits: stage ≤400 MB per file and ≤500 MB per call; commit reads ≤25 MB per file. Commit big
  files as `split -b 20000000` parts and `cat` them together in `device_bash`. The transfer adds
  ~5.9 KB of MP4/WAV metadata, so verify decoded content with `ffmpeg -i F -map 0:0 -f md5 -`, not sha256.
- Computer use (GUI fallback and card cleanup): grant FilmCraft (full) and File Explorer (click). Three
  monitors: check them all with `computer_switch_display`. Release the lock (`computer_release_lock`) while waiting.

## Pipeline

Track it with a task list: preflight → proxies → plays → music → preview → approval → assets → PC build →
export → verify → deliver.

### Running on the PC (preferred when a Windows shell is available)
Everything below runs in Git Bash on the PC with `python` for `python3`, `export PYTHONUTF8=1` (otherwise the
edit JSON is read as cp1252 and "·" turns into "Â·") and ffmpeg on PATH. Work in `C:\Videos\<Project>\`:
`_proxies\` (from `proxies.py`), `_work\` (edit file, music, colorstats, `out\` previews, `assets\`).
Set `footage_dir` to `_proxies` and `originals_dir` to the folder of the 4K MP4s. No staging, no split
transfers, no md5 round trips: `render.py assets` reads the 4K originals directly. Previews: also make a
540p ~1.2 Mbps copy, since attachments are limited to 20 MB.

### 0. Preflight (cloud shell)
`bash scripts/preflight.sh` → checks ffmpeg, installs missing Python modules (numpy, scipy, Pillow),
fetches the Anton / DM Sans fonts into `assets/fonts/` if absent, ends with `PREFLIGHT OK`. Don't start without it.

### 1. Find the session, stage proxies (or make them: `python scripts/proxies.py <footage dir> _proxies --pattern 'DJI_<date>*_D.MP4'`)
`device_list_dir D:\DCIM\DJI_001`, pick the clips by the date/time in the filename (a later time block on a
tournament day = the final). Stage only their `.LRF` files, in batches under 500 MB.

### 2. Find the plays
```bash
S=scripts; F=/mnt/user-data/uploads/DCIM/DJI_001
python3 $S/hits.py $F/DJI_<date>*.LRF > hits.json                           # bat/glove candidates from audio
python3 $S/draft_edit.py hits.json --name Kaunas_Slowpitch_<Event> --format landscape|short \
        --footage $F > edit1.json 2> strips.sh                              # draft plays + one strip command each
bash strips.sh                                                              # filmstrips per candidate play
python3 $S/sheets.py contact $F/<clip>.LRF sh/<NNNN>.jpg --step 3          # what's in a clip (+audio peaks)
python3 $S/sheets.py strip far.jpg $F/<clip>.LRF:24:29 --zoom 0.22,0.3,0.55,0.3   # far fielders' catch/throw
python3 $S/check.py edit1.json                                             # plan + problems; must say OK
```
Read every strip. The draft is only candidates: for each real play pin pitch/contact/catch/throw, set
`start` ≈ 1–1.5 s before the first key action and `end` just after the throw (fungo: `swing−1.5 … swing+3.75`),
delete non-plays, plays where someone blocks the view and clips the user excluded, and remove the `_hits` /
`_check` keys. One edit file per video (`references/edit_format.md`). Clips under ~1 s break contact sheets: skip them.

### 3. Music
```bash
python3 $S/music.py --list                                # 10 styles with BPM and character
python3 $S/music.py music.wav --style <style> --seconds <total+4> [--variant N] [--key K] [--seed N] \
        [--sections intro:2,main:8,build:1,drop:8,outro:2]
```
Styles: rock (120), funkhouse (124), trap (140), dnb (174), poppunk (168), synthwave (108), boombap (90),
edm (128), reggaeton (96), phonk (130). Same style, different video: change `--variant` (alternative chord
progression), `--key` (transpose, -6..6 semitones) and `--seed` (melody, drum fills). Pick a style
different from the last entry in `references/history.md` unless asked, and match it to the footage:
fast styles (dnb, poppunk) for quick fielding cuts, slower ones (boombap, reggaeton) for longer batting
plays, since every cut lands on a beat and segments are at least 6 beats. It writes `music.json` (style,
bpm, seed, variant, key, sections) next to the WAV; `check.py` compares the edit's `bpm` with it. Pass
explicit `--sections` when cards must land on section starts (bar = 240/bpm s). For several Shorts, render
one track and give each Short a different `music.start` on a bar line.

### 4. Grade + preview → approval
```bash
python3 $S/check.py edit1.json [edit2.json ...]          # render.py refuses to run while problems remain
python3 $S/grade.py stats edit1.json [edit2.json ...]     # colorstats.json (play clips + card backgrounds)
python3 $S/render.py preview edit1.json                   # out/<name>_preview.mp4
bash $S/verify.sh out/<name>_preview.mp4 <frames> 1 3 5 ...   # frames, loudness, frame sheet
python3 $S/youtube.py edit1.json [...]                    # out/<name>_youtube.md + out/<name>_thumb.jpg
```
Look at the sheet: plays complete (catch + throw visible), crop keeps the action, titles readable. Also
pull one frame from the middle of each card and from the last frame of each catch-and-throw play. Attach
the preview(s) and the thumbnail to your reply with a short summary (plays, length, music) and the proposed
YouTube title. **Wait for approval.** Apply feedback in the edit file and re-render.

### 5. Final assets + PC bundle (cloud)
```bash
python3 $S/grade.py fit edit1.json [...]                  # lumetri_fit.json (expect < 3/255 on real footage)
python3 $S/render.py assets edit1.json assets/            # cards / _BG.mp4 layer + _Music.wav, exact length
python3 $S/fc_cli.py --project <Project> --win-dir 'C:\Users\JustasPranauskis\Videos\<Project>' \
        --assets assets/ edit1.json [...]                 # pc/: build.ps1, fc_build.py, edits, fit
```
Commit `assets/*` to `Videos\<Project>\` (split files over 20 MB; reassemble; md5-check decoded content)
and `pc/*` to `Videos\<Project>\_build\` (keep its `scripts\` and `assets\` subfolders). Also commit
`scripts/verify.sh` and the approved preview(s) to `Videos\<Project>\`.

### 5b. Final with ffmpeg on the GPU (landscape; preferred on the PC)
`python scripts/final.py edit1.json C:\Videos\<Project>\<name>_4K.mp4 --originals <4K folder>` renders
every play from the 4K original (NVDEC, the same grade chain as the preview) and the animated card layers,
HEVC Main10 NVENC VBR 70/100 Mbps, AAC 320, joined frame-exactly. Aug 19: 1:59 in about 5 minutes, where the
FilmCraft export of the same edit was still at 75 % after 45 minutes. Verify with
`REF=<preview> bash verify.sh <final> <frames> <times>`: on fast POV motion SSIM vs the 720p preview can
drop to ~0.55 while the frames match; look at the CHECK frames side by side before worrying.
Build the FilmCraft project (step 6) only when the user wants to tweak the edit by hand, and for Shorts.

### 6. Build the FilmCraft project (Windows shell)
`powershell -ExecutionPolicy Bypass -File C:\Users\JustasPranauskis\Videos\<Project>\_build\build.ps1`
It checks the card and originals, checks space on C: and copies the originals there if they fit, creates
`<Project>.fcproj` with every original and asset imported (≤8 per import; fails on offline media), runs
`fc_build.py` (removes duplicate imports, checks gaps and source overruns, music at 0 dB) →
`<Project>_EDIT.fcproj` and `<Project>_EDIT_export.ps1`, and prints the sequences with ids and durations.
Check the item count and that each sequence's duration matches the preview's frame count.

### 7. Export (Windows shell, GPU)
Tell the user the ETA first (speed reference in `references/filmcraft.md`; 1080p HEVC ≈ 128 fps, 4K and
10-bit decode slower) and send a status line every ~5 min. Then run
`powershell -ExecutionPolicy Bypass -File ...\<Project>_EDIT_export.ps1`: one H.265 NVENC export per
sequence (`Kaunas_Slowpitch_<Event>_<Part>.mp4` = edit `name`), VBR 1 pass 50/80 Mbps (Shorts) or 70/100
(4K), max depth + max render quality + GPU compositing, AAC 320; `probe` after each. For live progress use
the `mcp` + `jobs.list` flow in `references/filmcraft.md`. GUI fallback: Ctrl+M → same settings → Send to
Queue → Start Queue (FilmCraft must stay open). Never H.264: no hardware H.264 encoder on this PC.

### 8. Verify on the PC (`device_bash`)
`REF=<preview>.mp4 bash verify.sh <export>.mp4 <frames> <same times as the preview sheet>` → frames OK,
≈ -14 LUFS, sheet, and an SSIM score per time against the approved preview (any `CHECK` line = look at
that frame). Stage and look at the sheet. If loudness is off, remux the `_Music.wav`
(`-map 0:v -map 1:a -c:v copy`) instead of re-rendering. Delete `_chk/`.

### 9. Deliver
Report the path, specs (resolution, fps, codec and bitrate, encoder), length and loudness, the
`_EDIT.fcproj` location, and attach `<name>_youtube.md` (title, description with chapters, tags) and the
thumbnail. Give the user the new `references/history.md` line (date, event, format, style, BPM, seed)
to add to the skill, since the skill folder is read-only from a session. Re-rendering needs the card (or
`source\`) and the assets. Offer cleanup.

### 10. Cleanup (only when asked)
Ask which items to delete (multi-select): working files (assets, parts, `_chk`, `_build`, cloud copies),
copied originals in `source\`, FilmCraft projects, raw footage on the card, final videos. PC:
`device_request_delete_permission` on Videos, then `rm` the confirmed files. SD card: Explorer →
`D:\DCIM\DJI_001` → "…" → Select all (or click specific files) → Delete → check that the "permanently
delete N items" count matches → Yes. FilmCraft must not have those files open.

## Pitfalls already hit
- Catch-and-throw plays ended at the release: "cut too early". End ~1.7 s after it (preference 1).
- Plays out of shooting order (a warm-up throw after the batting): sort by clip and time.
- Stock card style (title + small green line on a heavily blurred still) was rejected: use `cards.py`.
- "·" rendered as "Â·" on Windows: `PYTHONUTF8=1`.
- `render.py assets` cards read the 4K originals (`originals_dir`), so the footage folder must be present.
- `build.ps1` import failed with "expected value at line 1 column 1": Windows PowerShell 5.1 wrote
  import.jsonl with a UTF-8 BOM. Fixed in `fc_cli.py` (WriteAllLines, no BOM).
- FilmCraft exports of 10-bit 4K originals are slow on the laptop (> 45 min for 2 min): use `final.py`.
- Export `exec file.exportMedia '{json}'` failed under Windows PowerShell 5.1 ("key must be a string"):
  the export script now writes a one-line `.jsonl` per sequence and calls `run`. Landscape exports are
  named `<name>_4K.mp4`, like the Nov 25 upload.
- Cuts before the catch: always run through the throw. (Beat rounding used to shorten plays by up to half
  a beat; it now rounds up.)
- Music 14 dB too quiet: the template volume was -14 dB (`fc_build.py` sets 0).
- `-shortest` when muxing dropped the last frame (removed from `render.py`).
- "GPU" ticked but CPU busy: H.264 has no hardware encoder here; use H.265.
- Duplicate media after a repeated import: `fc_build.py` removes them, but save and count before retrying.
- `exec`/`run` with `wait:false` exits and kills the export: use `wait:true`, or the `mcp` flow for progress.
- Card background from a clip no play uses crashed the grade: `grade.py stats` now measures card clips too.
- Resolve: use Render at source resolution; skip corrupt clips (one froze Resolve). Details in `references/filmcraft.md`.
- Clips under ~1 s break contact sheets: skip them.
