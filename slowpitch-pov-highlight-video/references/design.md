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
| Secondary | Poppins **Medium**, uppercase, tracked 0.14 to 0.16 em | card third line, Shorts sub / footer line, thumbnail sub |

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
YouTube draws its own UI over a Short. On a 1080x1920 frame it covers the **top 15 %** (status bar, search
and menu), the **bottom 22 %** (channel name, subscribe, title, sound) and the **right 15 %** (like / comment
/ share column); keep **5 %** clear on the left. Text the viewer has to read stays out of those bands.
- `common.SAFE` holds the fractions. Centred Shorts text (hook plate, labels) stays inside the middle 70 % of
  the width (`SAFE_W`): a long label or hook is set smaller rather than run under the buttons.
- Already inside: the hook (16.5 / 20 % from the top), the labels (58.5 / 69 %).
- Known exceptions, kept because they are the user's approved look: the **classic** layout's header title
  sits in the top band and its KAUNAS SLOWPITCH footer in the bottom band, where YouTube's title and channel
  line can cover it. The full layout's small mark is in the top band on purpose (brand, not information).
- `verify.sh` writes `_chk/<file>_safe.jpg` for vertical videos: the checked frames with the bands shaded red.
  Look at it with every Short preview.
- Landscape videos have no overlay while playing: keep the usual 5 % title-safe border (labels sit at
  5.5 %). The YouTube end screen covers the closing card's last 5-20 s: keep its text centred and large.

## Motion
There is one authored move. The card text rises in and its rule grows. Labels follow the same idea: they
slide 2.5 % in from the left (on Shorts, up) with a 0.4 s ease-out cubic.

Exits are quicker, a 0.2 s fade. The hook simply appears (0.12 s), because it has to be read at once.
