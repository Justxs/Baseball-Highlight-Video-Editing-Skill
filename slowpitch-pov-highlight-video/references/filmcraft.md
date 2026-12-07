# FilmCraft on the user's PC

`C:\Program Files\ArtCraft\FilmCraft\filmcraft.exe`, version 0.21.1, a Premiere-style editor, plus
`filmcraft-cli.exe` (same folder, not on PATH: always call it by full path). **Use the CLI**; the GUI
recipes below are the fallback when no Windows shell is available.

## CLI (headless, tested 2026-12-07 on this PC)

The CLI is a Windows program: run it from a Windows shell on the PC (a Remote Control session), not
from `device_bash` (a Linux VM). It changes a project only with `--save` / `--save-as`.
`filmcraft-cli commands` lists every command id with its parameters; `describe <id>` explains one.

| Task | Command (`$c` = full path of filmcraft-cli.exe) |
|---|---|
| New project + import | `& $c --save-as X.fcproj run import.jsonl`; lines `{"id":"file.newProject","params":{"name":"X"}}`, `{"id":"file.import","params":{"paths":[...]}}` (`#` comments OK, `--keep-going` continues past errors) |
| Import into an existing project | `& $c --project X.fcproj --save import a.MP4 b.MP4` |
| Offline check | `& $c --project X.fcproj --compact exec media.status` → `[{item,name,path,status:"online"/"offline"/"generated"}]` |
| Inspect | `inspect project` (items with `type`, `duration` ticks; sequences have `"type":"Sequence"`), `inspect sequence`, `exec sequence.inspect '{"item":ID}'` |
| Probe a file | `& $c probe F.mp4` → codec, fps, pixel format, colour, duration (stands in for ffprobe on Windows) |
| Dry-run an export | `exec export.resolve '{...same settings as below...}'` → final settings, size estimate, warnings |
| Export one sequence | `exec file.exportMedia '{"path":"C:\\...\\X.mp4","sequence":ID,"format":"hevc","hardwareEncoding":"auto","bitrateMode":"vbr1Pass","bitrateKbps":50000,"settings":{"maxBitrateKbps":80000,"renderAtMaxDepth":true,"maxRenderQuality":true,"gpuRendering":"auto","audio":{"codec":"aac","bitrate_kbps":320}},"wait":true}'` → result shows `"encoder":"NVENC"` |
| Export a frame | `exec file.exportFrame '{"path":"f.png","sequence":ID,"time":TICKS}'` |
| Live progress | `wait:false` only works inside a long-lived `& $c --project X.fcproj mcp` (JSON-RPC over stdio): `tools/call command_run {"id":"file.exportMedia",...,"wait":false}`, then poll `command_run {"id":"jobs.list"}` → `{done,total,progress,etaSeconds,finished,result}`. A plain `exec`/`run` with `wait:false` exits and **kills the job**. |

Notes: H.265 rejects `vbr2Pass`. Measured 1080p HEVC export ≈ 128 fps. Untested so far: whether a
10-bit source gives 10-bit output (the 8-bit test gave 4:2:0 8-bit), opening a CLI-saved project in
the GUI, and whether `.<name>.fcproj.lock` files stay behind (`fc_build`'s export script removes any).
If PowerShell mangles the JSON quotes of `exec` (Windows PowerShell 5.1 can), put the same command in a
one-line `.jsonl` and use `run` instead.

## GUI recipes (fallback: computer use, FilmCraft granted at full tier)

| Action | How |
|---|---|
| New empty project | Ctrl+Alt+N |
| Import media | Ctrl+I → in the Windows dialog press **Alt+N** (File name box), type the folder path, Enter, then type the quoted names `"a.MP4" "b.MP4"`, Enter. **At most ~8 files per import.** Afterwards save and count the items in the JSON; never re-import blindly (it duplicates items). |
| Save As / Save a Copy / Save | Ctrl+Shift+S / Ctrl+Alt+S / Ctrl+S (File name box: Alt+N, Ctrl+A, type full path) |
| Open project | Ctrl+O |
| Jump to a timecode | click the Program monitor's timecode, Ctrl+A, type `00:00:02:03`, Enter |
| Export settings | focus the timeline, then Ctrl+M (exports the **active** sequence tab) |
| Queue | Export page → Send to Queue for each sequence → Start Queue. Each item shows "Encoding N% · m:ss left". Cancel/Remove per item. |

Window quirks: FilmCraft and its dialogs may open on any of the 3 monitors, or half off-screen. Use
`computer_switch_display` and screenshot each one. `computer_open_application` starts a **second instance**
if FilmCraft is already running, so click the taskbar icon instead. If Task Manager (elevated) is in front,
clicks fail: ask the user to minimise it.

## Export settings that work

- **Format: H.265 (HEVC).** The export panel then shows "Encoder: Hardware (H.265 has no software encoder)",
  which is NVIDIA NVENC. **Do not use H.264 when the user wants the GPU:** this PC has no hardware H.264
  encoder in FilmCraft, so it silently uses the CPU software encoder even with "Use the hardware encoder" ticked.
  AV1 is greyed out. H.265 has no 2-pass and no CRF: use **VBR, 1 pass**.
- Bitrate: Shorts 1440×2560 → target 50 Mbps, max 80. 4K 16:9 → target 60–80, max 100.
- Tick **Composite on the GPU**, **Render at Maximum Depth**, **Use Maximum Render Quality**.
- Audio AAC 320 kbps, 48 kHz, stereo. Frame size and rate: Match Source (the sequence settings).
- Speed reference (Warsaw Shorts, GPU): 48 s vertical Short ≈ 10 min; 17–20 s Shorts ≈ 4–5 min each. The
  CPU still decodes the 10-bit 4K HEVC originals. Copying the needed originals from the SD card to the internal
  drive before import speeds this up and frees the card.

## Project JSON (`.fcproj`)

- `{"format":"filmcraft.project","schema_version":19,"generator":"FilmCraft 0.21.1","project":{...},"view":{...}}`
- `project.items` is keyed by id string. Media items: `kind.Media.media.File.path` and `kind.Media.info`
  (duration in ticks; `video.width/height/frame_rate{num,den}`). Sequences: `kind.Sequence`.
  `project.root.children` lists `{"Item": id}`; `project.next_id` must exceed every id used.
- **254016000000 ticks per second.** Timeline frame (29.97) = `TPS*1001//30000`. A clip's `source_in` is in
  ticks of its own frame rate: 59.94 fps originals → `round(sec*60000/1001) * (TPS*1001//60000)`.
- Clip item: `id, item (media id), name, start, duration, source_in, speed, enabled, link, effects[...]`.
  Video effects: `motion` (position = canvas px, anchor = source px, scale %), `opacity`, `time_remap`,
  optionally `lumetri` first. Audio effects: `volume` (`level` dB; **set 0**, since the demo template is -14),
  `channel_volume`, `panner`.
- `lumetri` params of interest: `curve_red/green/blue` (`{"Curve": [[x,y],...]}` in 0–1), `curve_luma`,
  `saturation` (100 = neutral), `contrast`, `temperature`, `tint`, `exposure`, `vignette_on`.
- `sequence.settings`: `width, height, frame_rate, max_bit_depth, max_render_quality, preset, working_space`.
- `view.open_sequences` / `active_sequence` choose which sequence tabs open.
- `assets/filmcraft_templates.json` holds clean templates (sequence, tracks, video clip, audio clip, lumetri)
  taken from FilmCraft's demo project, so no demo copy is needed.

## Alternative: DaVinci Resolve

If FilmCraft is unavailable: build FCPXML, import it into Resolve, then Deliver → Individual clips with
**Render at source resolution** (otherwise it upscales from the 1080p timeline), a unique name prefix, and
custom names. Then compose in the cloud. Resolve froze on a corrupt clip: skip damaged files.
