# Graphics design system

Every piece of text the skill puts on screen (title cards, play labels, the Shorts hook and header, thumbnails)
follows these rules. They refine the user's house style from the Nov 25 2026 training video. They don't replace
it: Anton titles, a pale-green second line, the green rule and a letter-spaced Poppins line stay.
The rules were set after an [impeccable](https://github.com/pbakaus/impeccable) critique (typeset, layout,
colorize, polish).

## Type: two families, fixed roles
| Role | Face | Where |
|---|---|---|
| Display | Anton, uppercase | card title + sub, labels, hook, Shorts header/mark, thumbnail title |
| Secondary | Poppins **Medium**, uppercase, tracked 0.08 to 0.16 em | card third line, Shorts sub line (sub · footer_sub), thumbnail sub |

- Sizes are set by **capital height** (`common.ink(text, kind, cap)`), not point size, so every role keeps
  the same size whatever the font metrics.
- Use Medium, not Regular, for small light text on footage: light-on-dark text needs one weight step up.
- DM Sans is no longer used. `font('dms')` maps to Poppins Medium.

## Colour roles
| Token | Value | Role |
|---|---|---|
| `WHITE` | 255,255,255 | display text |
| `TINT` | 222,245,214 | secondary text and the card's sub line. Pale green from the accent hue, never grey |
| `ACCENT` | 60,178,90 | the green rule only. The accent owns this one role |
| `PLATE` | 12,22,15 @ 88 % | the Shorts hook plate |

## The motif
The **green rule** sits under every display line: on cards, labels, the hook and thumbnails. It is the one
recurring brand device. Do not add others such as side bars, badges or icons.

## Legibility on footage
- **Contrast:** white text needs at least **3:1** against the brightest 10 % of the background behind it.
  Check this on a flat overcast sky, the worst case.
- **Labels:** a soft gaussian shade (`common.scrim`) sits behind the label.
- **Shorts top mark:** a cosine-faded top shade (`common.band`). It also calms YouTube's own top buttons.
- **Thumbnails:** a shade on the title side.
- Measured on the Sigulda test frames, against the brightest 10 % of the background:

  | Element | Before | After |
  |---|---|---|
  | Landscape label | 2.5:1 | 6.6:1 |
  | Shorts label | 1.7:1 | 4.3:1 |
  | Shorts mark | 2.2:1 | 5.7:1 |

- **Shadows are always soft:** a blur of about 8 % of the cap height, offset down. Never use hard offset
  copies.
- **Avoid glass and blur boxes.** The hook sits on a solid dark plate with a small radius.

## Layout
- **Landscape labels:** bottom-left, at a 5.5 % margin, with the ink top at 72 % of the height. The rule
  sits under the label at 6 % of the width.
- **Shorts labels:** centred. The ink top is at 58.5 % of the height for the full layout and 69 % for classic.
- **Spacing:** groups sit tight and separations are generous. The gap between a title and its sub is
  smaller than the gap down to the rule.
- **Thumbnails (landscape):**
  - Big Anton: a cap height of 17 % of the height on one line, or 13.5 % per line on two.
  - The title goes on the calmer side of the frame (`calm_side`), so the glove and ball stay clear. Set
    `side` to override this.
- **Thumbnails (Shorts):** centred in the lower middle.

## Safe zones
Adopted from [ffmpeg-skill](https://github.com/kajisho5/ffmpeg-skill)'s platform table (MIT): on a phone,
YouTube draws its own UI over a Short. On a 1080x1920 frame: the **bottom 22 %** across the whole width
(channel name, subscribe, title, sound), the **right 15 %** (like / comment / share column), and at the top
the status bar plus the icons in the corners (back, search, menu). Keep **5 %** clear on the left. Text the
viewer has to read stays out of those areas.
- `common.SAFE` holds the fractions. Centred Shorts text (hook plate, labels, the classic header lines) stays
  inside the middle 70 % of the width (`SAFE_W`): a long line is set smaller rather than run under the icons.
- **Classic layout** (since 2026-12-14): every line sits in the header above the picture: the KAUNAS
  SLOWPITCH mark, the title, `sub · footer_sub` and the green rule. The picture starts at 17.2 %
  (`CLASSIC_TOP`) and the bottom bar is left empty for YouTube's own text (the footer used to sit there and
  was covered by the channel line and title).
- The hook plate sits at 20 % (both layouts), just inside the picture; the labels at 58.5 / 69 %.
- The full layout's small mark is centred at the top, between the corner icons.
- `verify.sh` writes `_chk/<file>_safe.jpg` for vertical videos: the checked frames with the covered areas
  shaded red. Look at it with every Short preview.
- Landscape videos have no overlay while playing: keep the usual 5 % title-safe border (labels sit at
  5.5 %). The YouTube end screen covers the closing card's last 5-20 s: keep its text centred and large.

## Motion
There is one authored move. The card text rises in and its rule grows. Labels follow the same idea: they
slide 2.5 % in from the left (on Shorts, up) with a 0.4 s ease-out cubic.

Exits are quicker, a 0.2 s fade. The hook simply appears (0.12 s), because it has to be read at once.
