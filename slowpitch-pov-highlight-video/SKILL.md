---
name: slowpitch-pov-highlight-video
description: Turn the user's DJI action-cam slowpitch softball footage (Kaunas Slowpitch; SD card or a footage folder such as D:\videos to edit) into colour-corrected, music-synced YouTube videos, aftermovies or vertical Shorts, rendered in 4K with ffmpeg on the GPU. Use for "make a highlight video / Shorts / aftermovie from my softball (game, training, tournament) footage", re-rendering or fixing an earlier one, YouTube title/description/thumbnail for one, uploading or scheduling it on YouTube with all its details (YouTube Data API), and cleaning up its files.
---

# Slowpitch POV highlight video: raw footage → final 4K video

The user plays slowpitch softball with **Kaunas Slowpitch** (Lithuania) and films POV with a DJI action
camera (OsmoNano). This skill takes a session to a finished YouTube video or Shorts. It was proven on the
Warsaw tournament aftermovie, three training videos and the Warsaw final Shorts; the 2026-08-19 training
video was made end to end on the PC (find plays → preview → GPU final in ~5 min).

Scripts are in `scripts/`. Details: `references/edit_format.md` (the edit file), `references/history.md`
(past videos and the music they used), `references/design.md` (type, colour, layout, Shorts safe zones and
motion rules for every on-screen graphic: follow it when adding or changing one).

## The user's standing preferences (non-negotiable)

1. **Good plays, only action, whole plays.** The video is carried by plays that worked: contact,
   clean catches, good throws, safe on base. **A few entertaining misses may stay** ("some bad plays can be
   included too", 2026-12-19: 4 of 56 plays): set `"outcome": "kept"` and a light label (TOO HIGH, TOO HOT); the
   rest of the misses go to `rejected`. **Teammates' good plays and faces belong in it too**, not only the
   wearer's own ("you can show more people too"). But **never cut a play as a drop
   or miss from the 720p proxy**: on Aug 17 two good catches (a high fly ball and a raised-glove grab) were
   cut as drops and the user had to point them out. Judge every doubtful catch on the 4K original
   (`sheets.py strip` on the `.MP4`, `--step 0.1`, `--zoom` on the glove): a catch = the ball goes into the
   glove and stays, or a throw follows. When still unsure, keep it and say so. Every play gets an `outcome`
   (hit / catch / throw / out / run); left-out plays go to `rejected` with the reason and are shown to the
   user with the preview (`sheets.py rejects`). No standing around. Never cut mid-swing or before a catch. Fielding runs
   **through the catch and the throw after it**. Batting runs from the pitch through contact and the run
   to first. Fungo runs until the far fielder catches and throws back. (The user corrected "cuts too early"
   three times: when in doubt, end later. Segment lengths are rounded **up** to whole beats for this reason.)
   **Catch-and-throw / long toss:** start ~1.4 s before the catch (ball visible in the air), end ~1.7 s
   **after the release** of the throw back, so the ball is well on its way to the partner. Pin the release
   on a 0.25 s strip for every play.
   **Drills:** show a rep whole, to its end (the over-the-shoulder catches were cut short once), and name the
   drill correctly: ask when a label is a guess.
   **Order:** keep plays in shooting order (clip number, then time). A warm-up throw placed after the
   batting was noticed at once.
2. **No game sound.** Original, royalty-free music only (`music.py`), plus short transition stingers made
   fresh per video (`sfx.py`, see Engagement): never the camera's own audio. Cuts land on the beat. -14 LUFS with
   the true peak under -1 dBTP (YouTube's level; `qc.py` checks every rendered file).
3. **Colour-corrected and high quality.** Final from the 4K originals, HEVC Main10, **59.94 fps** ("rerender my
   final videos to 60fps", 2026-12-20): long videos and Shorts, the default of `render.py assets`, `final.py` and
   `qc.py`. `"fps": 30` in the edit file only when the user asks. Previews stay at 29.97 (the proxies' rate): say so.
4. **Preview first.** Send a preview for approval; the final starts only after a yes.
5. **Branding:** "KAUNAS SLOWPITCH" plus event titles like "WARSAW SLOWPITCH TOURNAMENT 2026". Keep
   titles positive and neutral (they lost the Warsaw final). Music they liked: Funk House (Aug 17), trap (Nov 25), EDM (Aug 19).
   **Not rock** ("I dont like this music", 2026-12-09), unless the user asks for it. **Every video and every Short gets its
   own track in a different style** ("switch between musics in each short, and both long form videos should have
   different music styles"). **A new style every video** (10 styles, each with progression / key / seed variants): `music.py`
   refuses the last 4 different styles in `references/history.md` unless `--allow-repeat` (when the user
   asks for a style again, or one session has more videos than unused styles). Add the history line for every video, or the check can't work.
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
     In between (Aug 26: 2:24, drills switching back and forth between fielding and batting) opening and
     closing only was used and uploaded as is.
   - Smooth transitions: text rises in line by line, rule grows, text fades before the cut, dissolves.
7. **Engaging edits** (the user asked for videos that are engaging to watch, 2026-12-08). See "Engagement"
   below: cold open, slow motion on the best moments, speed-up of dead time inside plays, zoom on far
   action, play labels, Shorts that open on the peak with a text hook and loop. Shorts are **all real
   action**: no walking, waiting or ground-only stretches. YouTube descriptions **never** carry a music line
   ("Music: original track made for this video (royalty-free)." was rejected). Thumbnails are **sharp
   close-ups** from the 4K original (glove, ball in the glove, bat on the plate, a face), never a wide field.
8. **Cleanup only on request**, after confirming which items (working files / copied originals / raw
   footage / final videos). The final video is deleted only if explicitly chosen.
9. **Keep the user posted.** They ask "are you stuck?" / "progress?" when nothing has been heard for ~5
   minutes. Send a one-line status with what's done and an ETA whenever a step takes longer than that
   (proxies, renders), and before any long wait. Base ETAs on measured speed, not guesses.

## Defaults (decide, don't ask)

- Format: "video" = 16:9 landscape 4K (3840×2160, 59.94 fps), file `<name>_4K.mp4`. "Shorts" = vertical
  1440×2560 final (1080×1920 preview), **up to 60 s each** (the user prefers short ones; YouTube allows up
  to 3 min, so only go longer when the user asks, via `max_seconds` in the edit file). For a game, at
  least batting, fielding and a recap with the handshake line at the end.
  For a training, Shorts of **~30 s** each (the user cut 45 s ones to 30 s), each with its own track. **As many
  as the footage carries** ("make more shorts too do not stop at 4, you can do as many as you can", 2026-12):
  one per distinct drill, light or idea: Aug 26 (39 min) made 4, Dec 9 made 11, Dec 16 made 9, the Dec 19 game 4. A
  short session (Aug 19, 16 min) gives 2. Plays may appear in both the main
  video and a Short. File names: `<name>_ShortN_<Words>.mp4`.
- Length: a long video is **4 to 6 minutes with many plays** ("make long form video much longer", 2026-12;
  accepted: 3:54 to 5:40). When there is more than that, make **two videos split by theme** (Part 1 Fielding, Part 2
  Batting), each with its own music style, instead of cutting good plays. A
  training video uses every good play; when a session has too little for ~4 min, say so and keep it shorter
  rather than padding. A tournament aftermovie uses the best plays per game with a card per game (the cards
  also become YouTube chapters). The user may ask for Shorts only (Aug 17): then make no long video.
- Only ask when the session is ambiguous (which date/clips) or the user names something you can't find.

## Environment

- **Footage:** either the SD card (`D:\DCIM\DJI_001\DJI_YYYYMMDDHHMMSS_NNNN_D.MP4` + `.LRF` proxies) or a
  folder the user names (e.g. `D:\videos to edit` on an external SSD) holding only the `_D.MP4` originals.
  Originals: 3840×2160 **HEVC 10-bit 59.94 fps**. `.LRF` = 1280×720 29.97 fps, **same timing**. Review and
  previews use only proxies; when there are no `.LRF` files, make them with `proxies.py`. **Never write to
  D:.** Finished videos live in `D:\Uploaded videos\{Long Form videos,Shorts}`: look there for the expected
  look and to see what has already been made.
- **Work and output on C:**: `C:\Videos\<Project>\` with `_proxies\`, `_work\` (edit file, music,
  colorstats, `out\` previews, `assets\`) and the final `<name>_4K.mp4` at the top. Check free space first.
- **PC (Windows), the normal place to work** (Windows shell / Git Bash): Python 3.12 as `python` (`python3`
  is a Store stub), **ffmpeg 9.1** (`winget install Gyan.FFmpeg`; in Git Bash add
  `/c/Users/JustasPranauskis/AppData/Local/Microsoft/WinGet/Links` to PATH), NVIDIA RTX 3050 laptop GPU with
  NVDEC + NVENC. **`export PYTHONUTF8=1`** (otherwise the edit JSON is read as cp1252 and "·" turns into
  "Â·"). Fonts: Poppins is installed for the user (`%LOCALAPPDATA%\Microsoft\Windows\Fonts`); Anton and
  Poppins Medium come from `preflight.sh` into `assets/fonts/` (ask before downloading). Pass Windows paths to
  Python as `C:/...` (a Git Bash `/c/...` path with a `:t0:t1` suffix is not converted).
- **Cloud shell only** (no Windows shell): play finding and previews work on staged `.LRF` files
  (`device_stage_files`, ≤400 MB per file, ≤500 MB per call), but the final needs the 4K originals and the
  GPU: do it on the PC.
- **Attachments:** files over 20 MB don't reach the user's phone/web: send previews as a 540p ~1.2 Mbps
  copy and give the path of anything bigger.
- Computer use (only for SD-card cleanup in File Explorer): grant File Explorer (click). Three monitors:
  check them all.

## Engagement (apply to every video)

Viewers decide in the first seconds. Measured on the Sigulda video before these rules: the first play
started ~10 s in (opening card + GAME 1 card), every play ran at one speed and rhythm, and many frames were
only grass, dirt or sky. The edit file keys are in `references/edit_format.md`.

- **Cold open (long videos).** Start with 2-3 of the best moments as `"teaser": true` entries, 2-4 beats
  each (~5 s in all), cut on the beat, the best one first, slow motion allowed. Then the opening card.
  Never open on a blurry moment (Dec 19 did at first): look at the teaser frames at full size.
  Teasers may stop before `end` (they are moments, not whole plays); the full plays come later in order.
- **No card walls.** Opening card 8 beats; merge it with the first section card (KAUNAS SLOWPITCH /
  SIGULDA TOURNAMENT 2026 / GAME 1 · LATVIA · 11 . 07 . 2026, `"chapter": "Game 1"`), never two cards back
  to back. Later section cards 6 beats. Closing card >= 10 s (YouTube end screen: Subscribe + next video).
- **Slow motion** on the 3-5 best moments per long video and 1-2 per Short: `"slowmo": [t0, t1]` around
  contact or the ball entering the glove (~0.6-1.0 s of source, played at 0.5x). The 59.94 fps originals
  make it smooth in the final: about 30 different pictures a second at 0.5x (the preview from the 29.97
  proxy shows half of that: say so).
- **Speed up dead time inside a play**: `"fast": [[t0, t1]]` (2x) on the jog under a fly ball, the run to
  first, the walk back; contact, catch and throw stay real speed. The play stays whole (preference 1).
- **Zoom on far action**: `"zoom": {"z": 1.3, "x": .., "y": ..}` when the catch / runner is small in the
  frame; **move into it** ("add transitions for zoom ins"): `"z": 1.0, "to": 1.3, "at": 0.5, "over": 0.8` holds wide, then
  eases in. Keep it gentle: the user found tight framing "too much closed in"; `check.py` warns above 1.4x.
- **Play labels** on the best plays only (about one in four): `"label": "DIVING CATCH"`, 1-3 words, shown
  for 1.8 s from the slow motion (or `label_at`). Positive and neutral, like the titles.
- **Energy arc**: pass `--sections` to `music.py` so a drop lands on the best play and each game / drill
  starts a new section; put a quick run of 2-beat hits at the drop in the middle of a ~4 min video.
- **Shorts**: open on the peak (the first frame is the ball in the air or the bat at contact, 0.3-0.6 s
  before the key moment; `draft_edit.py --format short` uses `--pre 0.6`), best play first. `titles.hook`
  = a 2-4 word text hook for the first 2 s ("CAN I CATCH THIS?", "POV: LEFT FIELD"). 4-6 plays, ~20-30 s,
  a whole number of bars so it **loops** on the beat (a looping Short has no fade-out). `"layout": "full"`
  fills the screen with a 9:16 window that follows `cx` per play (set it so the ball / glove stays in
  frame) and keeps only a small KAUNAS SLOWPITCH mark; the default `"classic"` is the Warsaw look with
  the blurred bars: since 2026-12-14 all its text (mark, title, sub · footer_sub) is in the top bar and the
  bottom bar is left empty, because YouTube's channel name and title cover it on a phone. Make one of each for a session and let the user compare in YouTube Studio
  ("viewed vs. swiped away") before switching for good.
- **Stabilise what shakes**: `"stabilise": true` on a play whose picture jitters (running to a ball, a jog to first), or
  once at the top of the edit file for a whole game filmed without RockSteady (`"stabilise": false` on a play opts it
  out). `steady.py` measures how the camera turned and turns the picture back through a model of the Osmo Nano's lens;
  it zooms 8 % on a calm play, 12 % on a shaky one, 18 % on a run and never shows a black edge. More zoom than that
  was "too much closed in" (the first Dec 19 version cropped up to 45 %). It replaced vid.stab, which was not strong enough for
  the indoor game.
  The preview measures each play once (`steady/` next to the edit file) and the final uses the same path, so
  judge it on the preview. It cannot repair motion blur: leave out plays that are a smear, and pass on the camera
  settings below.
- **Camera settings for the next session** (when footage is shaky or smeared, tell the user once): indoors 1/200 s,
  ISO up to 3200, RockSteady on, fixed white balance around 5000K, Normal colour, 10-bit, 4K 60 fps.
- **Dead stretches**: before every preview, `sheets.py plays EDIT.json plays.jpg` and look at each row;
  trim or `fast` anything that is only grass, dirt or sky (a fly ball in the sky is action, keep it).
- **Transition stingers** (added 2026-12-16): `"sfx": true` in every edit file (`draft_edit.py` writes it).
  `sfx.py` makes a riser + hit into each title card after a play, a whoosh on each card dissolve and on the
  cold open's cuts, a soft hit under the closing title; in Shorts a hit on the first frame and a whoosh on
  every cut. Ordinary play-to-play cuts stay music only. The sounds come from earshot (a catalogue of film
  and motion sounds rendered by code, MIT, no model, no network): a new design per role and a new take per
  cue for every video, so no two videos share the same stock sounds; the takes are kept in `sfx/<name>/`
  so preview and final match, and `sfx.py EDIT.json --fresh` re-rolls them. They sit under the music
  and follow its level (quieter in an intro). `"sfx": {"level": -3}` makes them quieter,
  `{"skip": ["whoosh"]}` drops a role, `{"designs": {"hit": "slam/title"}}` pins one (`earshot sounds
  --search whoosh` lists designs). If the user finds them too much, set `level` or remove the key.
- **Packaging**: `youtube.titles` = 3 title options that lead with the moment and keep place / year /
  Kaunas Slowpitch for search ("POV: 3 Games in One Day | Sigulda Slowpitch Tournament 2026");
  `youtube.thumbs` = 3 close-up thumbnails with 2-3 words for YouTube's Test & Compare; the description's
  first line sells the moment; chapters named after the best play of each part where it fits.

## Pipeline

Track it with a checklist: preflight → proxies → plays → music → preview → approval → assets → GPU final →
verify → deliver → upload (when asked). `S=scripts` below; run from `_work\`.

**A render is done only when its output check passes.** `render.py preview` and `final.py` end by running
`qc.py` on the file they wrote (codec, size, frame rate, frame count, audio as long as the video, -14 LUFS
±1, true peak <= -1 dBTP, Short length); a loudness miss is fixed in place (audio re-normalised, video
copied), anything else stops with FAIL rows. Report from its `QC PASS` line, never from memory, and never
send a file whose check failed without saying which row.

### 0. Preflight
`bash $S/preflight.sh` → checks ffmpeg, installs missing Python modules (numpy, scipy, Pillow, OpenCV for the
stabiliser, earshot for the stingers; not its 1.1 GB listening models), fetches
Anton / Poppins Regular + Medium into `assets/fonts/` if absent, ends with `PREFLIGHT OK`.

### 1. Find the session, make proxies
List the footage folder (or `D:\DCIM\DJI_001`) and pick the clips by the date/time in the filename (a later
time block on a tournament day = the final). Probe durations (`ffprobe`) and tell the user what's there if
the ask is ambiguous. No `.LRF` files →
`python $S/proxies.py "<footage dir>" ../_proxies --pattern 'DJI_<date>*_D.MP4'` (NVDEC/NVENC, ~5× realtime).

### 2. Find the plays
```bash
F=C:/Videos/<Project>/_proxies
python $S/hits.py $F/DJI_<date>*.LRF > hits.json                            # bat/glove candidates from audio
python $S/listen.py hits.json $F/DJI_<date>*.LRF > heard.json               # optional: what each one sounds like + cheers
python $S/draft_edit.py hits.json --name Kaunas_Slowpitch_<Event> --format landscape|short \
        --footage $F > edit1.json 2> strips.sh                               # draft plays + one strip command each
bash strips.sh                                                               # filmstrips per candidate play
python $S/sheets.py contact $F/<clip>.LRF sh/<NNNN>.jpg --step 3            # what's in a clip (+audio peaks)
python $S/sheets.py strip far.jpg $F/<clip>.LRF:24:29 --zoom 0.22,0.3,0.55,0.3   # far fielders' catch/throw
python $S/sheets.py strip c.jpg "<4K dir>/<clip>.MP4":31.4:33 --step 0.1 --zoom 0.4,0.3,0.4,0.6   # catch or drop?
python $S/sheets.py plays edit1.json plays.jpg                             # every play over time: dead stretches
python $S/check.py edit1.json                                              # plan + problems (must say OK) + WARN advice
```
**Listening (optional, `listen.py`):** earshot's listening models tag every candidate as bat / glove / cheer /
voice / noise and find cheers, including cheers after plays the click detector missed. Pass `heard.json`
instead of `hits.json` to `draft_edit.py`: plays get `_heard` and `_cheer`, strips.sh a comment line per
strip. Read voice / noise candidates quickly, look hardest at `_cheer` plays (candidates for teaser,
slowmo, label, the Short's first play). It needs `pip install "earshot[listen] @ git+https://github.com/Leonxlnx/earshot@v1.0.0"`
(CPU torch first) and a one-time **1.1 GB model download** (2.2 GB on disk): ask the user before the first
`earshot doctor --fetch`. It runs on the CPU, ~30 s to load plus a few seconds per clip. The tags are hints:
never leave a play out because of them without looking (preference 1); the 4K check still decides catches.
In the cloud shell the model host may be blocked: then skip it and use `hits.json` as before.

Read every strip. The draft is only candidates: for each real play pin pitch/contact/catch/throw, set
`start` ≈ 1–1.5 s before the first key action (Shorts: 0.3-0.6 s) and `end` per preference 1 (fungo:
`swing−1.5 … swing+3.75`), set `outcome`, delete non-plays, plays where someone blocks the view and clips
the user excluded, and remove the `_hits` / `_check` keys. Failed plays go to `rejected`
(`{"clip", "t", "why"}`) after a 4K check (preference 1); `check.py` refuses a play whose outcome is a
drop / miss and any leftover TODO. Then add the engagement keys (teasers, slowmo, fast, zoom, labels,
Shorts hook and cx) and run `sheets.py plays` for dead stretches. In catch-and-throw drills the wearer's own catches are the loudest hits (≥ ~35 dB over the
median, glove in frame); the release follows ~1.5–1.8 s later. Sort the timeline in shooting order. Set
`originals_dir` to the folder of the 4K MP4s. Add the cards (preference 6). One edit file per video
(`references/edit_format.md`). Clips under ~1 s break contact sheets: skip them.

### 3. Music
```bash
python $S/music.py --list                                 # 10 styles with BPM and character
python $S/music.py music.wav --style <style> --seconds <total+8> [--variant N] [--key K] [--seed N] \
        [--sections intro:2,main:8,build:1,drop:8,outro:2]
```
Styles: rock (120), funkhouse (124), trap (140), dnb (174), poppunk (168), synthwave (108), boombap (90),
edm (128), reggaeton (96), phonk (130). `--list` marks the recently used ones; `music.py` refuses them
(new style every video) unless the user asked for a repeat (`--allow-repeat`). Match the style to the
footage. Plan the sections so the drop lands on the best play.
The generator writes songs, not loops (rewritten 2026-12-08 after "it sounds very monotonic"): intro with
an opening filter, verse, build with a snare roll and a silent beat, drop with the chorus melody on a
second progression, breakdown, build, drop, ..., ending on a drop. `music.json` lists `section_starts`
(seconds): start each Short's `music.start` at a drop and put the opening card on the intro / verse. It writes `music.json` next to the WAV; `check.py` compares the edit's `bpm` with it.
When plays are lengthened later, re-run with the same seed and more `--seconds`. Pass explicit `--sections`
when cards must land on section starts (bar = 240/bpm s). **One track per video and per Short**, each in another
style (or at least another variant, key and seed when there are more Shorts than styles): pass `--allow-repeat` for the
styles beyond the unused ones, and never give two neighbours in the publishing order the same style.

**Ready-made tracks** (YouTube Audio Library "Attribution not required", Suno / Udio tracks the user made,
any track the user supplies, usually in `C:\Videos\Music`): use one instead of `music.py` when the user
asks for it or has put tracks there. Never download or use music the user did not choose or that has no
license for YouTube. Then:
```bash
python $S/track.py "<track>.mp3" music.wav [--bpm N] [--from S] [--title T --artist A --license L --credit "..."]
```
It finds the beat grid (librosa), cuts the track so t=0 is a downbeat, normalises to -14 LUFS and writes
`music.json` (bpm, section_starts by energy) like `music.py`, so `check.py`, cuts on the beat and Shorts
`music.start` work unchanged. Check its `grid_error_ms` (under ~15 ms) and that the BPM is plausible
(pass `--bpm` if it is halved or doubled). `--credit` only for tracks whose license requires a credit
(youtube.py then adds that one line; otherwise still no music line). YouTube Audio Library tracks are only
promised safe on YouTube: say so if the video also goes to TikTok. Log the track in `history.md`
(style `library: <title>`) so it isn't reused.

### 4. Grade + preview → approval
```bash
python $S/check.py edit1.json [edit2.json ...]           # render.py refuses to run while problems remain
python $S/grade.py stats edit1.json [edit2.json ...]      # colorstats.json (play clips + card backgrounds)
python $S/render.py preview edit1.json                    # out/<name>_preview.mp4 (animated cards, stingers) + QC
bash $S/verify.sh out/<name>_preview.mp4 <frames> 1 3 5 ...   # QC, frame sheet (+ Shorts safe-zone sheet)
python $S/youtube.py edit1.json [...]                     # out/<name>_youtube.md + _thumb.jpg / _thumb2 / _thumb3 (from 4K)
python $S/sheets.py rejects edit1.json out/<name>_left_out.jpg   # plays left out, with the reason
```
Look at the sheet: plays complete (catch + throw visible), crop keeps the action, titles readable. For a
Short also look at `_safe.jpg`: hook, labels and anything else to be read stay out of the red bands
(YouTube's own buttons and captions cover them on a phone).
Look at every thumbnail too: it must be sharp (the user rejected blurry ones). `youtube.py` grabs it from
the 4K original and takes the sharpest frame within ±0.6 s of `thumb.time`; pick a moment where the camera
is still (ball in the sky, ball on the plate, a floodlit field), set `thumb.x` so a Short's 9:16 crop keeps
the ball / glove, and `"exact": true` to force the time. Also
pull one frame from the middle of each card and the last frame of each catch-and-throw play. Attach a 540p
copy of the preview(s), the thumbnails and the left-out sheet with a short summary (plays, length, music,
what was left out and why) and the title options, so a wrongly cut play is caught now and not after the
4K render. **Wait for approval.** Apply feedback in the edit file, re-run `grade.py stats` if cards or
clips changed, and re-render. (Aug 19 took six rounds: card style, transitions, photo backgrounds, throw
length, section cards, order. All of those are now preferences above: get them right the first time.)

### 5. Final on the GPU
```bash
python $S/render.py assets edit1.json assets              # animated 4K card layers + <name>_Music.wav
python $S/final.py edit1.json C:/Videos/<Project>/<name>_4K.mp4 --originals "<4K folder>" --jobs 2
```
`render.py assets` reads the 4K originals for the cards (`originals_dir`, ~4 min for two cards).
`final.py` decodes each play from the 4K original on the GPU, applies the same grade chain as the preview,
lays Shorts out like the preview, and encodes HEVC Main10 NVENC at 59.94 fps (VBR 95/140 Mbps for 4K, 70/110 for Shorts),
AAC 320, joined frame-exactly, then runs `qc.py` on the result. Size: ~0.7 GB per minute of 4K, and while rendering it needs twice
that free on C: (it checks first, and removes its `final_*` folder even when it fails). Time: the 1:59 Aug 19 video took
~5 minutes at 29.97 fps; 59.94 is twice the frames, and stabilised plays are redrawn on the CPU at 4K, slower than the
rest. Give the ETA from the first segments' printed times, not from these numbers.
The card layers must have the final's frame rate: after changing `"fps"`, run `render.py assets` again.
Optional speed-up: copy the used originals from an external drive to `C:\Videos\<Project>\source\` first
(if C: has room) and pass that as `--originals`. Tell the user the ETA before starting.

### 6. Verify
`REF=out/<name>_preview.mp4 bash $S/verify.sh <final>.mp4 <frames> <times>` → the QC rows and line,
sheet, and an SSIM score per time against the approved preview. On fast POV motion the SSIM
vs the 720p preview can drop to ~0.55 while the frames match (the 4K grass is just sharper): look at the
CHECK frames side by side before worrying. If loudness or true peak is off, `python $S/qc.py
<final>.mp4 --fix` re-normalises the audio in place (video stream-copied) instead of re-rendering. Delete `_chk/`.

### 7. Deliver
Report the path, the `QC PASS` line (length, resolution, fps, codec, bitrate, audio, loudness, true peak),
the encoder and render time, and
attach `<name>_youtube.md` (title options, description with chapters, tags, the "when uploading" list:
Related video for Shorts, end screen, playlist, Test & Compare) and the thumbnails. Add the
`references/history.md` line (date, event, format, style, BPM, seed) to the skill repo
(https://github.com/Justxs/Baseball-Highlight-Video-Editing-Skill, on a branch) or give it to the user.
Re-rendering needs the originals, `_proxies\` and `_work\`. Offer the upload (step 7b) and cleanup.

### 7b. Upload to YouTube (when the user asks)
`upload.py` uploads the finals with the YouTube Data API v3 and fills in everything the user used to type
into Studio: title, description with chapters, tags, category Sports, recording date, "not made for kids",
altered content "no", privacy or a scheduled publish time, the thumbnail and the playlist. The metadata is
`out/<name>_youtube.json`, written by `youtube.py` with the `.md` (same content). Runs on the PC (Git Bash),
where the finals are; `export PYTHONUTF8=1` as always.
```bash
python $S/upload.py long.json short1.json short2.json --dry-run --publish-at "2026-12-18 18:00" \
        --playlist "<season playlist>" --shorts-playlist "<Shorts playlist>"     # the plan: no sign-in, no network
python $S/upload.py long.json short1.json short2.json --publish-at "2026-12-18 18:00" \
        --playlist "<season playlist>" --shorts-playlist "<Shorts playlist>"     # after the user's yes
```
- **Publishing is outward-facing: show the dry-run plan first** (file, title, schedule in Vilnius time,
  playlist, thumbnail) and run the real upload only after the user's yes. The user picking a title option or
  changing a word is applied in `_youtube.json` (`"title"`) or with `--title N`, then dry-run again.
- **Schedule** (the user's routine): long video first, then one Short a day, 18:00 Europe/Vilnius:
  `--publish-at "<day> 18:00" --every 1`, files listed in that order. Without a schedule the default is
  `private` (publish in Studio); `--privacy unlisted|public` only when the user says so. A time in the past is
  refused (YouTube would publish at once).
- It checks each file with `qc.py` first (a FAIL stops that video), waits until YouTube has processed a
  Short before setting its thumbnail (otherwise YouTube may keep its own frame), and records every upload in
  `out/<name>_upload.json` (id, link, Studio link, schedule): a second run skips it, `--update` re-sends the
  title, description, tags and thumbnail without uploading again (the privacy / schedule only with
  `--privacy` / `--publish-at`), `--force` uploads again. Report from its summary (`UPLOAD DONE` / the links).
- **Not possible through the API**, listed under "in Studio" in the summary: Test & Compare (only the first
  thumbnail is set: upload `_thumb2` / `_thumb3` in Studio), a Short's Related video, end screens. Remind
  the user of these with the links.
- **Test first, then the rest** (2026-12-17): upload the smallest Short alone and check it ends without a
  privacy warning (the project's schedule held then); then run the rest in one background job (measured
  ~5 MB/s, a 3 GB long video in ~10 min, each Short waits for processing before its thumbnail). Afterwards
  confirm on YouTube with `videos.list` (publishAt, processing succeeded, full duration) and report every
  link with its publish time.
- On 2026-12-17 (two long videos + 9 Shorts) the user chose both long videos first on consecutive days, then
  one Short a day, all 18:00, subscribers notified: run `upload.py` once for the long videos and once for the
  Shorts, each with its own `--publish-at` and `--every 1`. Offer that kind of choice when there are two long videos.
- **TikTok** (no API here): Claude in Chrome's file upload is capped at 10 MB, so the user picks the files in
  TikTok Studio (tiktok.com/tiktokstudio/upload) themselves. Give every caption in its own copyable block,
  headed by its file name: the YouTube title without `#shorts`, the description's first line, then
  `#slowpitch #softball #KaunasSlowpitch #softballtraining #Lithuania`. `music.py` tracks are original and
  fine on TikTok; YouTube Audio Library tracks are not (see Music).
- Quota: uploads have their own bucket (100 a day); thumbnail, playlist and update cost 50 of the 10,000
  daily units, so a whole session is far below it.
- Playlists are found by name (case-insensitive) or id; a missing one stops the run unless the user asked
  for a new one (`--create-playlist`, public by default, `--playlist-privacy`).

**One-time setup (the user does steps 1-4 in a browser; ~10 minutes):**
1. https://console.cloud.google.com → new project (e.g. "Kaunas Slowpitch uploads") → APIs & Services →
   Library → **YouTube Data API v3** → Enable.
2. Google Auth Platform (OAuth consent screen): External, app name, the user's email; Audience → add the
   user's Google account as a **test user**. If "Publish app" is available, publish it: a Testing app's sign-in
   expires after 7 days (then `upload.py` says so and `login` is run again, a one-minute browser step).
3. Clients → Create client → **Desktop app** → download the JSON.
4. Custom thumbnails need a phone-verified channel (https://www.youtube.com/verify).
5. `pip install google-api-python-client google-auth-oauthlib tzdata` (~10 MB), then
   `python $S/upload.py login --client-secret "<downloaded>.json"`: a browser opens, the user signs in, picks
   the channel (Kaunas Slowpitch may be a brand account: pick the right one) and accepts the "Google hasn't
   verified this app" screen (Advanced → continue; it is their own app). It prints `LOGIN OK channel "…"`.
   The client JSON and the token are kept in `%APPDATA%\slowpitch-youtube\`, never in the skill, the repo or
   `C:\Videos`. Never ask for or handle the user's Google password: the sign-in happens in their browser.
6. **API audit.** YouTube locks every video uploaded from an API project that has not passed its compliance
   audit to **private** (since 2020; still the rule in Dec 2026). So the first upload is a private test:
   `upload.py` compares what YouTube kept with what it asked for and warns when the schedule or privacy was
   dropped. Then the user submits the audit form (https://support.google.com/youtube/contact/yt_api_form;
   use case: uploading their own club's videos to their own channel with a personal script). Until it is
   approved, upload private and publish in Studio, or upload in Studio as before.

### 8. Cleanup (only when asked)
The user's routine once everything is uploaded ("everything is uploaded, clean it up"; `out/*_upload.json` lists what `upload.py` uploaded): the finals go to
`D:\Uploaded videos\{Long Form videos,Shorts}` and `C:\Videos` ends up empty (Aug 19 and Aug 26). Writing to
D: is blocked by the auto-mode safety check: delete what is on C: except the finals, then ask whether to
move the finals to D: (the user may approve the prompt, or move them) or delete them. Raw footage in
`D:\videos to edit` stays unless the user names it.
Ask which items to delete (multi-select): working files (`_work\assets`, `out\`, `_chk`), proxies
(`_proxies\`), copied originals (`source\`), raw footage on the card or SSD, final videos. Delete on C:
only what was confirmed. Before deleting `_work\`, diff `_work\_skill\` (the patched copy used for the video)
against the skill and keep any change that is not in it yet, and keep `out\*_upload.json`. Once
everything is uploaded the user may have the finals deleted instead of moved (2026-12-17). SD card: Explorer → `D:\DCIM\DJI_001` → "…" → Select all (or click specific
files) → Delete → check that the "permanently delete N items" count matches → Yes.

## Pitfalls already hit
- Stingers louder than the music in a quiet intro: their level follows the music around each cue now; if
  one still sticks out, `"sfx": {"level": -3}` (or skip that role) and re-render the preview.
- Catch-and-throw plays ended at the release: "cut too early". End ~1.7 s after it (preference 1).
- Plays out of shooting order (a warm-up throw after the batting): sort by clip and time.
- Stock card style (title + small green line on a heavily blurred still) was rejected: use `cards.py`.
- Section cards in a 2-minute video: rejected, opening + closing only.
- "·" rendered as "Â·" on Windows: `PYTHONUTF8=1`.
- `render.py assets` cards read the 4K originals (`originals_dir`), so the footage folder must be present.
- The FilmCraft export of 10-bit 4K originals took > 45 min for 2 min of video; `final.py` did it in 5
  (FilmCraft was dropped from the skill on 2026-12-07).
- Cuts before the catch: always run through the throw. (Beat rounding used to shorten plays by up to half
  a beat; it now rounds up.)
- `-shortest` when muxing dropped the last frame (removed from `render.py`).
- Card background from a clip no play uses crashed the grade: `grade.py stats` now measures card clips too.
- Corrupt clips can hang decoders: skip damaged files.
- Clips under ~1 s break contact sheets: skip them.
- Blurry thumbnails (Aug 26): `youtube.py` used the 720p proxy and the middle of a play (fast POV motion).
  It now reads the 4K original and picks the sharpest nearby frame; still look at each one.
- Two clean catches cut as drops from the 720p proxy (Aug 17, "there was one very nice catch you removed"):
  judge catches on the 4K original and show the left-out plays with the preview.
- Wide-field thumbnails were rejected (Sigulda): close-ups only. A music line in the description was
  rejected: `youtube.py` no longer writes one.
- Shorts with dirt / grass stretches while running (Sigulda On the Bases): `sheets.py plays`, then trim or
  `fast`.
- A colour heuristic for "dead" frames was tried and dropped (2026-12-08): it flagged real action (a fly
  ball against the sky, wide shots of the field). Look at the plays sheet instead.
- Dusk footage between sunset and the floodlights (Aug 26 clips 0029–0030) is too dark to use even with the
  grade's maximum gamma (1.5): leave it out and say so. Floodlit footage grades fine.
- Previews measured -0.4 / -0.9 dBTP true peak (Dec 2026): the mix was normalised to -1.5 dBTP but the AAC
  encode lifted the peaks, and nothing measured the finished file. `common.loudnorm` now measures what it
  wrote and aims lower when needed, and `qc.py` checks every output. A quiet library track with sharp drum
  hits made ffmpeg's loudnorm fall back to dynamic mode and land at -16.7 LUFS: it now limits those peaks
  first so the one-gain (linear) mode hits -14.
- Finals at 29.97 fps looked smeared next to the 59.94 fps originals and had to be rendered again (Dec 20): 60 is the default.
- Closing card after a sped-up play dissolved from the wrong moment, and a card next to a zoomed play jumped in framing
  (fixed 2026-12-21): `cards.py` now takes the play's real last frame, zoom and stabilisation.
- `grade.py stats` for one edit used to wipe the other edits' clips from `colorstats.json` (fixed 2026-12-21): it adds now and
  keeps earlier values, so an approved preview keeps its colours; `--fresh` measures again.
- The copy of this skill on claude.ai fell behind the repo, because saving SKILL.md alone leaves the scripts old.
  After changing any script, give the user the whole folder as a zip to upload: https://claude.ai/plugins >
  Add > Upload plugin. Claude's browser tools can open that page but not click on claude.ai, so the user does this step.
- An "AT THE BAG" card was rejected: no section card for a part that small.
- 10-bit is not HDR: the Osmo originals are 10-bit SDR (BT.709, normal colour). A clip filmed in D-Log M or
  HLG (`ffprobe` color_transfer `arib-std-b67`) looks flat or wrong through the grade: say so rather than
  push the grade.
