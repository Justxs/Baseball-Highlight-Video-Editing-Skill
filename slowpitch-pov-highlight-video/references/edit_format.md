# Edit file format (one JSON per video)

Keep every edit file of one project in one folder: `colorstats.json`, the music
WAV, `out/` previews and the assets are all written next to them. The `//` comments below are
explanations only: real edit files are plain JSON without comments.

```json
{
  "name": "Kaunas_Slowpitch_Warsaw_Final_Short1",   // file-safe; also the prefix of the _BG.mp4 / _Music.wav layers
  "title": "Short 1 - At the Plate",                 // human-readable name (optional)
  "format": "short",                                 // "short" (vertical 9:16, <=60 s) or "landscape" (16:9)
  "light": "outdoor",                                // "outdoor" (WB from clouds, sat 1.14) or "indoor" (WB from neutrals, sat 1.12)
  "bpm": 120,                                        // must match the music
  "footage_dir": "/mnt/user-data/uploads/DCIM/DJI_001",
  "clip_glob": "DJI_20261010*_{clip}_D.LRF",         // {clip} = 4-digit clip number; the 4K MP4 uses the same pattern
  "originals_dir": "D:/videos to edit",              // optional: folder of the 4K _D.MP4s when they are not next to the proxies
  "max_seconds": 60,                                 // optional length cap; Shorts default 60 (user preference; YouTube allows 180)
  "music": {"wav": "music_rock.wav", "start": 0.0},  // excerpt start in the track; keep it on a bar line
  "titles": {                                        // Shorts only: header + footer
    "title": "THE FINAL", "sub": "AT THE PLATE",
    "footer": "KAUNAS SLOWPITCH", "footer_sub": "WARSAW · 10 . 10 . 2026"
  },
  "timeline": [
    {"card": {"title": "KAUNAS SLOWPITCH", "sub": "OUTDOOR TRAINING", "line3": "19 . 08 . 2026",
              "bg_clip": "0001", "bg_time": 15.0}, "beats": 12},      // opening card over live footage from bg_time
    {"clip": "0001", "start": 34.0, "end": 40.0},                 // source seconds (same in LRF and MP4)
    {"clip": "0014", "start": 16.9, "end": 22.15, "crop": 0.25},  // landscape only: drop 25 % from the left
    {"clip": "0002", "start": 133.0, "end": 142.5, "beats": 19},  // optional explicit length in beats
    {"card": {"title": "SEE YOU ON THE FIELD", "line3": "KAUNAS SLOWPITCH · OUTDOOR TRAINING · 19 . 08 . 2026",
              "bg_clip": "0003", "bg_time": 64.4, "still": true}, "beats": 16}   // closing card on a still photo
  ],
  "youtube": {                                       // optional, for youtube.py; every key has a default
    "title": "Warsaw Slowpitch Tournament 2026 | Kaunas Slowpitch POV",
    "description": "Our weekend at the Warsaw tournament, from the player's eyes.",
    "tags": ["slowpitch", "softball", "Kaunas Slowpitch"],
    "thumb": {"clip": "0014", "time": 18.2, "title": "WARSAW 2026", "sub": "AFTERMOVIE",
              "x": 0.4, "exact": false}   // from the 4K original, sharpest frame within +-0.6 s; x = Short crop centre
  }
}
```

Rules:
- Segment length = `max(6, ceil((end-start)/beat))` beats unless `beats` is given. It is rounded **up**,
  so a play runs up to one beat past `end` and never stops before it. Set `end` just after the throw.
- `check.py` prints every segment with how far it runs past `end`, and lists problems (length cap, BPM
  vs the music's sidecar JSON, music too short, segment past the end of its clip, missing clips).
  `render.py` runs the same checks and refuses to render while any remain.
- `draft_edit.py` writes a draft from `hits.py`: entries carry `_hits` and `_check: "TODO"`. Remove
  those keys once the play is confirmed on a strip.
- Cards are for landscape videos only (intro, section titles, outro). Shorts open straight on a play.
  Card keys: `title` (big white Anton), `sub` (optional pale-green Anton line), `line3` (small spaced
  Poppins line), `bg_clip` + `bg_time` (footage start, or the photo's frame with `"still": true`),
  optional `blur` (fraction of the width; default 0 for footage, 1/260 for stills) and `dark` (default 0.36).
  Animation and dissolves to the neighbouring plays are automatic (`cards.py`). Section cards: only
  `title` + `line3`, 8 beats; opening 12 beats; closing 16 beats.
- Frames per segment are computed from cumulative beat times, so the cuts never drift off the beat.
- Shorts stay within `max_seconds` (default 60 s): sum of beats × 60/bpm.
