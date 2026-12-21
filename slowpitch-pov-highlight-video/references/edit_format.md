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
  "fps": 60,                                         // frame rate of the final: 60 (default) or 30
  "footage_dir": "/mnt/user-data/uploads/DCIM/DJI_001",
  "clip_glob": "DJI_20261010*_{clip}_D.LRF",         // {clip} = 4-digit clip number; the 4K MP4 uses the same pattern.
                                                     // A number used on two days: "clip": "20261010143000_0007"
  "originals_dir": "D:/videos to edit",              // optional: folder of the 4K _D.MP4s when they are not next to the proxies
  "max_seconds": 60,                                 // optional length cap; Shorts default 60 (user preference; YouTube allows 180)
  "layout": "classic",                               // Shorts: "classic" (4:5 picture, all titles in the top bar) or "full" (9:16, small mark)
  "loop": true,                                      // Shorts: no music fade-out, so the replay continues the groove (default true)
  "music": {"wav": "music_rock.wav", "start": 0.0},  // excerpt start in the track; keep it on a bar line
  "sfx": true,                                       // transition stingers (sfx.py), or {"level": -3, "skip": ["riser"],
                                                     // "designs": {"whoosh": "whoosh/fast"}}; leave out for music only
  "titles": {                                        // Shorts only: classic header = footer (mark), title, "sub · footer_sub"
    "title": "THE FINAL", "sub": "AT THE PLATE",
    "footer": "KAUNAS SLOWPITCH", "footer_sub": "WARSAW · 10 . 10 . 2026",
    "hook": "CAN I CATCH THIS?"                      // text hook over the first 2 s ("hook_s" to change;
                                                     // "hook_y": 0.45 moves its plate down when it covers the ball)
  },
  "timeline": [
    {"clip": "0007", "start": 31.2, "end": 32.6, "slowmo": [31.6, 32.4], "beats": 4, "teaser": true},  // cold open moment
    {"clip": "0003", "start": 13.0, "end": 14.0, "beats": 3, "teaser": true},
    {"card": {"title": "KAUNAS SLOWPITCH", "sub": "OUTDOOR TRAINING", "line3": "19 . 08 . 2026",
              "chapter": "Warm-up", "bg_clip": "0001", "bg_time": 15.0}, "beats": 8},  // opening card over live footage
    {"clip": "0001", "start": 34.0, "end": 40.0, "outcome": "throw"},   // source seconds (same in LRF and MP4)
    {"clip": "0014", "start": 16.9, "end": 22.15, "crop": 0.25, "outcome": "catch"},  // landscape only: drop 25 % from the left
    {"clip": "0007", "start": 22.0, "end": 32.75, "outcome": "catch",
     "fast": [[22.0, 28.5]],                         // jog under the ball at 2x ([t0, t1, factor] for another speed)
     "slowmo": [31.5, 32.5],                         // the catch at 0.5x ([t0, t1, factor]); smooth from the 59.94 fps original
     "label": "FLY BALL"},                           // 1-3 words, 1.8 s from the slow motion (or "label_at": s into the segment)
    {"clip": "0009", "start": 64.6, "end": 68.6, "outcome": "catch",
     "zoom": {"z": 1.0, "to": 1.3, "x": 0.5, "y": 0.6}},  // push-in 1.0 -> 1.3 towards (x, y); without "to" a fixed zoom
    {"clip": "0002", "start": 133.0, "end": 142.5, "beats": 19, "outcome": "hit"},  // optional explicit length in beats
    {"clip": "0012", "start": 40.0, "end": 47.5, "outcome": "run",
     "stabilise": true},                             // steady a shaky play; or {"max_zoom": percent}
    {"card": {"title": "SEE YOU ON THE FIELD", "line3": "KAUNAS SLOWPITCH · OUTDOOR TRAINING · 19 . 08 . 2026",
              "bg_clip": "0003", "bg_time": 64.4, "still": true}, "beats": 22}   // closing card on a still photo, >= 10 s
  ],
  "rejected": [                                      // plays left out, shown to the user with the preview (sheets.py rejects)
    {"clip": "0011", "t": 47.3, "why": "ball past the glove (checked on the 4K original)"}
  ],
  "youtube": {                                       // optional, for youtube.py; every key has a default
    "titles": ["POV: Our Weekend in Warsaw | Warsaw Slowpitch Tournament 2026",   // 3 options, the first is the default
               "Diving Catch in the Final | Kaunas Slowpitch POV", "Warsaw Slowpitch Tournament 2026 | Kaunas Slowpitch POV"],
    "description": "One line that sells the moment.",  // no music line
    "tags": ["slowpitch", "softball", "Kaunas Slowpitch"],
    "playlist": "Season 2026",                       // optional: playlist name or id for upload.py
    "category": "17", "language": "en",              // optional: YouTube category (17 = Sports) and language
    "altered_content": false,                        // optional: YouTube's altered / synthetic content disclosure
    "thumbs": [{"clip": "0014", "time": 18.2, "title": "DIVING CATCH", "sub": "WARSAW 2026",
                "x": 0.4, "exact": false}, {...}, {...}]   // up to 3 CLOSE-UPS from the 4K original, sharpest frame within +-0.6 s;
  }                                                         // x = Short crop centre ("thumb": {...} for a single one);
                                                            // "side": "left"/"right"/"center" for the title (default:
                                                            // the calmer side of the frame, away from glove and ball)
}
```

Rules:
- Segment length = `max(6, ceil(output seconds/beat))` beats unless `beats` is given (teasers: min 2). It is
  rounded **up**, so a play runs up to one beat past `end` and never stops before it. Set `end` just after
  the throw. Output seconds count slow motion (longer) and `fast` (shorter). Explicit `beats` that would
  stop a play before `end` are refused, except on `"teaser": true` entries.
- `outcome`: what worked (hit / catch / throw / out / run), or `kept` for one of the few entertaining misses that
  stay in (`check.py` warns above 15 % of the plays). drop / miss / fumble / error / foul ... are refused: those
  plays go to `rejected`. `draft_edit.py` writes `"TODO"`, which is refused too.
- `slowmo` / `fast` ranges are in source seconds, inside the play, not overlapping; factors 0.25..4.
- `zoom`: `z` (and `to`) 1.0..2.0, `x` / `y` = the point to zoom towards, as fractions of the frame.
  With `"over": s` (and `"at": s`) the move from `z` to `to` starts `at` seconds into the segment and eases
  in and out over `over` seconds, then holds (e.g. hold wide, then push in on the catch).
- Shorts: `cx` per play (or for the whole edit) = centre of the 9:16 window in `"layout": "full"`, and of
  the sharp foreground crop in the `"classic"` layout (default 0.5).
- Thumbnails (`thumb` / `thumbs`): `"zoom": 2.3` crops a close-up of the 4K frame around (`x`, `y`)
  (fractions of the frame), for a glove or a ball on the tee that is small in the shot.
- `fps`: frame rate of the final, 60 (59.94, the default) or 30 (29.97, only when the user asks). Previews are always 29.97.
- `stabilise` (or `stabilize`): `true`, or `{"max_zoom": 10}` = the most the frame may be enlarged (percent, 2-25,
  default 18) to hide the moving edges; how much is used depends on the measured shake. On a play, or at the top of
  the edit file for every play (then `false` on a play opts it out). Works on the source before slow motion and `fast`. Needs
  OpenCV (`preflight.sh` installs it). The measured paths are kept in `steady/`: keep that folder until the final is
  rendered; delete it to measure again. The old keys `shake` and `smooth` are ignored.
- `check.py` prints every segment with how far it runs past `end`, and lists problems (length cap, BPM
  vs the music's sidecar JSON, music too short, segment past the end of its clip, missing clips).
  `render.py` runs the same checks and refuses to render while any remain.
- `sfx`: where the stingers go is set by the timeline (cards, the cold open, Shorts cuts), never by hand.
  `check.py` lists the cues; `level` is dB (-20..10), roles are hit, hit_soft, whoosh, riser. The takes live
  in `sfx/<name>/` next to the edit file: keep that folder until the final is rendered (`render.py assets`
  mixes the same takes into `<name>_Music.wav`).
- `draft_edit.py` writes a draft from `hits.py`: entries carry `_hits` and `_check: "TODO"`. From `listen.py` output plays
  also carry `_heard` (bat / glove / cheer / voice / noise per hit) and `_cheer`. Remove those keys once the
  play is confirmed on a strip.
- Cards are for landscape videos only (intro, section titles, outro). Shorts open straight on a play.
  Card keys: `title` (big white Anton), `sub` (optional pale-green Anton line), `line3` (small spaced
  Poppins line), `bg_clip` + `bg_time` (footage start, or the photo's frame with `"still": true`),
  optional `blur` (fraction of the width; default 0 for footage, 1/260 for stills), `dark` (default 0.36)
  and `chapter` (YouTube chapter name; default the title). Animation and dissolves to the neighbouring
  plays are automatic (`cards.py`). Opening card 8 beats (merged with the first section card), section
  cards 6 beats, closing card >= 10 s. `check.py` warns about back-to-back cards and a short closing card.
- Frames per segment are computed from cumulative beat times, so the cuts never drift off the beat.
- Shorts stay within `max_seconds` (default 60 s): sum of beats × 60/bpm. Make it a whole number of bars
  (4 beats) so the loop lands on the beat; `check.py` warns otherwise.
