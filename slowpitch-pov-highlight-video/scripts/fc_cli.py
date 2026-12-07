"""Prepare the PC side of the final: one folder to commit, one PowerShell script to run with filmcraft-cli.

  python3 fc_cli.py --project Warsaw_Final --win-dir 'C:\\Users\\JustasPranauskis\\Videos\\Warsaw_Final' \
      --assets assets/ EDIT1.json [EDIT2.json ...]          -> pc/  (commit to <win-dir>\\_build\\)

pc/ holds the edit files, lumetri_fit.json, fc_build.py + common.py + the templates, import.jsonl and
build.ps1. Commit it (with the render.py assets, which go to <win-dir>\\) and run on the PC:

  powershell -ExecutionPolicy Bypass -File <win-dir>\\_build\\build.ps1

build.ps1, step by step (stops on the first error):
 1. Checks D:\\DCIM\\DJI_001 is there and every 4K original the edits use exists on it.
 2. Free space on C:: if it holds originals + estimated exports + 5 GB, copies the originals to
    <win-dir>\\source\\ (faster decode, frees the card) and imports from there; otherwise imports from D:
    and says so. Exports always go to <win-dir> on C:.
 3. filmcraft-cli: new project + import of originals and assets (import.jsonl) -> <Project>.fcproj,
    then media.status: fails if anything is offline.
 4. python fc_build.py -> <Project>_EDIT.fcproj and <Project>_EDIT_export.ps1 (one H.265 NVENC export
    per sequence), then `inspect project` lists the sequences with their durations.
Then run <Project>_EDIT_export.ps1 (blocks per sequence; tell the user the ETA before starting).
"""
import argparse, json, os, shutil
from common import load, clip_name

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--project', required=True); ap.add_argument('--win-dir', required=True)
ap.add_argument('--card', default=r'D:\DCIM\DJI_001'); ap.add_argument('--assets', required=True)
ap.add_argument('--out', default='pc'); ap.add_argument('edits', nargs='+')
a = ap.parse_args()

edits = [load(f) for f in a.edits]; wd = a.win_dir.rstrip('\\'); os.makedirs(os.path.join(a.out, 'scripts'), exist_ok=True)
os.makedirs(os.path.join(a.out, 'assets'), exist_ok=True)
originals = sorted({clip_name(e, it['clip']) + '.MP4' for e in edits for it in e['timeline'] if 'clip' in it})
layers = sorted(f for f in os.listdir(a.assets) if f.endswith(('.mp4', '.wav')))
est = sum(e['duration'] * (80 if e['format'] == 'short' else 100) / 8 * 1e6 for e in edits)   # bytes at max bitrate

for f in a.edits:
    shutil.copy(f, a.out)
shutil.copy(os.path.join(edits[0]['_dir'], 'lumetri_fit.json'), a.out)
for f in ('fc_build.py', 'common.py'):
    shutil.copy(os.path.join(HERE, f), os.path.join(a.out, 'scripts'))
shutil.copy(os.path.join(HERE, '..', 'assets', 'filmcraft_templates.json'), os.path.join(a.out, 'assets'))

ps_list = lambda xs: '@(' + ', '.join(f'"{x}"' for x in xs) + ')'
ed = ' '.join(f'"$b\\{os.path.basename(f)}"' for f in a.edits)
ps = rf'''$ErrorActionPreference = "Stop"
$cli  = "C:\Program Files\ArtCraft\FilmCraft\filmcraft-cli.exe"
$dir  = "{wd}"; $b = "$dir\_build"; $card = "{a.card}"; $name = "{a.project}"
$orig = {ps_list(originals)}
$layers = {ps_list(layers)}
$exportEst = {int(est)}

# 1. card and originals
if (-not (Test-Path $card)) {{ throw "SD card folder $card not found: insert the card" }}
$missing = $orig | Where-Object {{ -not (Test-Path (Join-Path $card $_)) }}
if ($missing) {{ throw "missing on the card: $missing" }}
$missingL = $layers | Where-Object {{ -not (Test-Path (Join-Path $dir $_)) }}
if ($missingL) {{ throw "missing asset layers in ${{dir}}: $missingL (commit them first)" }}

# 2. space on C: -> copy originals off the card if they fit with the exports and 5 GB to spare
$origBytes = ($orig | ForEach-Object {{ (Get-Item (Join-Path $card $_)).Length }} | Measure-Object -Sum).Sum
$free = (Get-PSDrive C).Free
$needGB = [math]::Round(($origBytes + $exportEst + 5GB) / 1GB, 1); $freeGB = [math]::Round($free / 1GB, 1)
if ($free -gt $origBytes + $exportEst + 5GB) {{
  Write-Host "C: has $freeGB GB free, needs $needGB GB: copying $($orig.Count) originals to $dir\source"
  New-Item -ItemType Directory -Force "$dir\source" | Out-Null
  foreach ($f in $orig) {{ if (-not (Test-Path "$dir\source\$f")) {{ Copy-Item (Join-Path $card $f) "$dir\source\$f" }} }}
  $src = "$dir\source"
}} else {{
  Write-Warning "C: has only $freeGB GB free (needs $needGB GB): importing straight from the card; keep it in until the export ends"
  $src = $card
}}

# 3. project + import (one file.import per <= 8 files)
$paths = @($orig | ForEach-Object {{ Join-Path $src $_ }}) + @($layers | ForEach-Object {{ Join-Path $dir $_ }})
$lines = @('{{"id":"file.newProject","params":{{"name":"' + $name + '"}}}}')
for ($i = 0; $i -lt $paths.Count; $i += 8) {{
  $chunk = $paths[$i..([math]::Min($i + 7, $paths.Count - 1))]
  $lines += (@{{ id = "file.import"; params = @{{ paths = @($chunk) }} }} | ConvertTo-Json -Compress -Depth 5)
}}
[IO.File]::WriteAllLines("$b\import.jsonl", [string[]]$lines)   # UTF-8 without BOM: filmcraft-cli rejects a BOM
& $cli --save-as "$dir\$name.fcproj" run "$b\import.jsonl"
if ($LASTEXITCODE) {{ throw "import failed" }}
$st = & $cli --project "$dir\$name.fcproj" --compact exec media.status | ConvertFrom-Json
$off = $st | Where-Object {{ $_.status -eq "offline" }}
if ($off) {{ throw "offline media: $($off.name)" }}
Write-Host "imported $($st.Count) items (expected $($paths.Count))"

# 4. sequences + export script
python "$b\scripts\fc_build.py" --project "$dir\$name.fcproj" --out "$dir\${{name}}_EDIT.fcproj" --win-dir $dir {ed}
if ($LASTEXITCODE) {{ throw "fc_build failed" }}
& $cli --project "$dir\${{name}}_EDIT.fcproj" --compact inspect project
Write-Host "next: powershell -ExecutionPolicy Bypass -File `"$dir\${{name}}_EDIT_export.ps1`""
'''
open(os.path.join(a.out, 'build.ps1'), 'w', newline='\r\n').write(ps)
print('wrote', a.out, '-> commit to', wd + '\\_build\\', len(originals), 'originals,', len(layers), 'layers,',
      f'~{est / 1e9:.1f} GB of exports')
