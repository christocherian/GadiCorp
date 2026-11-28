# Slot 1 runbook: Sat 28 Nov 2026, 10:00–11:00 CET, Infineon Live Lab (booked, operator: Christo)

Matches BLUEPRINT §14 / PDF p.15. **Every step is NOT VERIFIED ON HARDWARE**: nothing in this kit has run on a PSOC Edge yet. The C policy core and the Sound Key decoder pass on the host (see `firmware/reports/QUALIFICATION.md`); the board-only code (`ho_board.c`, `ho_pdm.c`) has only been compiled against stub headers. Expect build errors and keep the time boxes.

**Roles:** Christo = operator (login, Plug In, buttons, webcam, browser audio). Claude/Codex = co-pilot on the call, reading the output with you.
**Rules for the whole hour:** one program on COM4 at a time · never change BOOT SW, QSPI/OSPI, extended boot or security provisioning to fix a build · a build error is a result: copy the full error text, then fall back · tag every log and video with the **build ID** the board prints at boot.

Record as you go in `hardware_checks\runs\slot1-results.md` (template at the end).

---
## Before 10:00 (laptop, ~10 min)
1. Check the kit: `Get-FileHash firmware\handover-lab-source-kit.zip -Algorithm SHA256` must equal `firmware\handover-lab-source-kit.sha256`.
2. Have ready: the webcam scene (empty desk + a bright umbrella), OBS with locked exposure (or the plain webcam), this page, and the chime WAVs in `hardware_checks\slot1_audio\` (labtest_10x.wav = 10 different chimes, 39.9 s; chime_TESTKEY_booking7.wav = 1 chime, 2.44 s; both PUBLIC test key, expected payloads in that folder's README).
3. Self-check on the laptop (must print `10/10 decoded ... GO`):
```powershell
cd C:\Users\chris\Desktop\hackathon
.venv\Scripts\python soundkey\py\labtest.py score hardware_checks\slot1_audio\labtest_10x.wav
```

---
## Minute 0–8 · identify the target, boot log (Christo) · in parallel: start the probe build (co-pilot)
**A. Board (Christo):** log in → psoc-edge-e84 → **Plug In** → wait for **Ready**. Open Tera Term → Serial → **COM4**, Setup → Serial port → **115200, 8N1, no flow control**. File → Log… → `C:\Users\<you>\Desktop\slot1_boot.log`. Press **RESET** (XRES) in the Live Lab controls. Wait 10 s.
Write down: the kit label in Cam 1 / the boot log (**expected KIT_PSE84_EVAL_EPC2**; if it says EPC4, stop and tell the co-pilot: every build below then needs `-Target KIT_PSE84_EVAL_EPC4`), the BOOT SW position, the camera model/VID:PID if printed, what image is currently on the board.
Pass: boot log saved.

**B. Lab PC, second PowerShell window (co-pilot dictates; does not need the board):**
```powershell
# 1. unpack the kit (upload handover-lab-source-kit.zip through the Live Lab file upload first)
$K = "$HOME\Desktop\handover"
Expand-Archive -Force "$HOME\Downloads\handover-lab-source-kit.zip" $K      # adjust to where the upload landed
Set-Location $K
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force   # this window only; Windows' default 'Restricted' refuses the .ps1 tools
New-Item -ItemType Directory -Force "$K\hardware_checks\runs" | Out-Null      # for slot1-results.md (probe.py creates it only later)
python --version                                      # 3.8+ for everything (bridge: requirements.txt needs 3.11+, else requirements-oldpython.txt)
python -m pip install pyserial                        # optional: the kit carries pyserial 3.5 next to probe.py and serial_bridge.py (works offline)

# 2. find the lab's stock ml-aihub-deploy-vision project (has proj_cm55\source\inference_task.c)
Get-ChildItem C:\Users -Recurse -Depth 6 -Directory -Filter proj_cm55 -ErrorAction SilentlyContinue |
  Where-Object { Test-Path "$($_.FullName)\source\inference_task.c" } | ForEach-Object { $_.Parent.FullName }
```
Pick the one that is the vision example (folder name contains `deploy-vision` / `Deploy_Vision`). Then **copy it** (the stock project stays untouched for 8–20) and overlay ours onto the copy:
```powershell
$STOCK = "<paste the path from above>"
$HO = "$(Split-Path $STOCK)\Handover"                 # same workspace folder, so ..\mtb_shared still resolves
robocopy $STOCK $HO /E /XD build /NFL /NDL /NJH /NJS  # copy without the old build output
.\firmware\tools\apply_overlay.ps1 -Target $HO -DryRun   # all 4 lines must say "stock v1.1.2"
.\firmware\tools\apply_overlay.ps1 -Target $HO           # must print "OVERLAY OK: 4 vendor files replaced, 28 files added" (ignore its "Next:" hint; build with the commands below)
```
If the dry run says `DIFFERENT` for a file, the lab has another example version: do **not** use `-Force` blindly; tell the co-pilot (fallback: route B, Project Creator, below).

Start the **probe build** now (takes minutes; it runs while 8–20 happens). Open the **ModusToolbox shell** (Start → "modus-shell", or the ModusToolbox Eclipse terminal) so `make` is on PATH, type `powershell -ExecutionPolicy Bypass` in it and set the variables again (a new window does not know `$K`/`$STOCK`/`$HO`; use this window for every later build_target.ps1 / probe.py step):
```powershell
$K = "$HOME\Desktop\handover"; $STOCK = "<paste the stock path again>"; $HO = "$(Split-Path $STOCK)\Handover"
Set-Location $K; Get-Command make                     # must resolve to ...\modus-shell\bin\make.exe
.\firmware\build_target.ps1 -ProjectPath $HO -RoomKey test -HoDefines "HO_PROBE=1 HO_AUDIO_PDM=1" *> "$K\probe_build.log"
Select-String -Path "$K\probe_build.log" -Pattern "build_id=|error|hex:|done:" | Select-Object -First 40
```
- `-RoomKey test` puts the PUBLIC test key on the image (labelled `-TESTKEY` in the build ID): only for the lab; it lets the probe's on-board verify (Slot 2) and the test chimes line up. Never use it for a real room.
- **If the build fails inside `ho_pdm.c`** (PDM symbols/IRQ on CM55 unverified): rebuild without the mic and keep going, the audio test then uses the fallback at 35–45:
```powershell
.\firmware\build_target.ps1 -ProjectPath $HO -RoomKey test -HoDefines "HO_PROBE=1" *> "$K\probe_build_nopdm.log"
```
- **If the build fails elsewhere:** copy the first error block into the results file. Fallback = route B or no probe image (go on with the stock image for 8–20, then audio fallback).

Route B (only if A is impossible and the PC has internet): ModusToolbox **Project Creator** → BSP **KIT_PSE84_EVAL_EPC2** → *Browse for application* → `$K\firmware\app` → create in a new workspace folder → then `build_target.ps1 -ProjectPath <created folder>`. `make getlibs` needs GitHub access.

---
## Minute 8–20 · flash the stock ml-aihub-deploy-vision (Christo + Codex)
Use the lab's own route for the stock example (Live Lab "Deploy Vision" demo if offered, or in a SECOND modus-shell -> `powershell`, since the first one is busy with the probe build; there first `$STOCK = "<stock path>"`):
```powershell
make -C "$STOCK" program TOOLCHAIN=GCC_ARM CONFIG=Debug          # the untouched stock project
```
Webcam (Vision Simulation Display): **empty desk (10 s) → teammate sits (10 s) → leaves (10 s)**. Watch Cam 2.
Pass: the blue person mask appears and disappears on Cam 2. Note the FPS shown on screen (or count frames in the log) and the inference time. Save the Tera Term log.

---
## Minute 20–35 · flash the probe firmware, mask + desk zones (Christo + Codex)
```powershell
.\firmware\build_target.ps1 -ProjectPath $HO -RoomKey test -HoDefines "HO_PROBE=1 HO_AUDIO_PDM=1" -Program *> "$K\probe_program.log"
Select-String -Path "$K\probe_program.log" -Pattern "build_id=|done:|error" | Select-Object -First 20
```
(Use the same `-HoDefines` that built successfully.) **Close Tera Term now** (File → Exit; `Get-Process ttermpro -ErrorAction SilentlyContinue` must print nothing). Then start the probe and press **RESET** within the first 5 s so the boot line is captured:
```powershell
python hardware_checks\probe.py --port COM4 --seconds 240
```
Expected at boot: `# HANDOVER build=HO-…-probe-audio_pdm-have_room_key-TESTKEY contract=v1.2 mask_validated=0 desk=0 pdm=1 probe=1 demo=1 key_fp=…` (key_fp=e5bc96ea = the PUBLIC test key), then `  evt boot {}`, a `CHECKING … presence=unknown frame=… mask=None …` line every second (`"boot":"unbound"` is only in the .ndjson; `mask=None` is correct while mask_validated=0), and `  #P frame …` / `  #P tone …` lines (max 1/s each; every `#P key`).
Scene sequence (call it out loud, ~20 s each, so the log can be split): **empty → person sits → empty → umbrella on the window desk → umbrella off → light change if possible (lamp on/off)**.
At the end the probe prints its summary. Pass (all three):
- `probe frames: N … fps; frame_id … (monotonic: True)`, with N > 0;
- `mask_pct` max clearly > 0 with the person and ≈ 0 when empty (the summary shows min/max; scroll the log for the per-scene values);
- one desk zone (`desk window`) moves clearly with the umbrella while the other two stay within noise.
The policy still says `presence=unknown` (`mask_validated=0`): that is correct and intended. The numbers decide whether `HO_MASK_VALIDATED=1`, `HO_MASK_MIN_PIXELS`, `HO_DESK_THRESHOLD` and the desk rows `HO_DESK_Y0/Y1` get set for Slot 2. Note them in the results file.

---
## Minute 35–45 · audio path: the test chime 10× into the Live Lab mic (Christo + Claude)
Probe still running (restart it if it ended: `python hardware_checks\probe.py --port COM4 --seconds 120`). In the Live Lab tab use the browser → lab-speaker path (the same as Infineon's voice demo). Play **`labtest_10x.wav`** once (39.9 s) at normal volume, no OS audio enhancements. If that is not possible, play `chime_TESTKEY_booking7.wav` 10 times.
Pass (from the probe summary):
- `distinct labtest chimes matched: ≥ 9/10 -> AUDIO PATH GO` (the on-board decoder already decoded them), **or** at least `0->4->8 preamble ladders seen: ≥ 18` (each chime has 2 copies) = clean tone sequences.
- `mic level rms: left(ch2) … right(ch3) …`: note which channel is louder = **mic 1** (`HO_PDM_MIC` 0 = left, 1 = right for Slot 2).
If `tone lines: none` (PDM did not start, or the no-PDM image is flashed): **fallback**, weaker evidence: flash the lab's stock **PDM-PCM** example and play the WAV: its volume bars must jump with each chime (proves sound reaches the mics, not the tones). Write down which one you did. Sound Key GO itself needs the on-board decode + verify incl. replay and expired (Slot 2).

---
## Minute 45–52 · close Tera Term, bridge `--probe`, internet check (Christo + Claude)
COM4 must be free (close Tera Term; stop probe.py with Ctrl+C if still running).
```powershell
Set-Location $K\bridge
python -m pip install -r requirements.txt               # Python >= 3.11 (else requirements-oldpython.txt); offline: see bridge\README.md
python serial_bridge.py --probe https://example.com/ --serial COM4
Invoke-WebRequest https://example.com/ -UseBasicParsing | Select-Object StatusCode
```
If we have a hosted backend URL by then, probe that instead: `python serial_bridge.py --probe https://<backend-host>/api/health --backend wss://<backend-host>/ws/bridge --serial COM4` (the token is typed by Christo, never pasted into files).
Pass: the probe prints `reachable … YES` or `NO`, plus the board heartbeats it heard on COM4 (read only, it never binds). Internet **yes** → hosted backend + jury race. **No** → local mode on the lab PC (`--local`).

---
## Minute 52–58 · evidence export (all)
```powershell
Set-Location $K; $E = "$K\hardware_checks\slot1"; New-Item -ItemType Directory -Force $E | Out-Null
Copy-Item "$K\hardware_checks\runs\*.ndjson", "$K\hardware_checks\runs\slot1-results.md", "$K\*.log", "$K\bridge\logs\*.log", "$HOME\Desktop\slot1_boot.log" $E -ErrorAction SilentlyContinue
Copy-Item "$K\firmware\reports\target_*.log" $E -ErrorAction SilentlyContinue
Get-ChildItem -Path "$HO" -Recurse -Filter *.hex -File | Where-Object LastWriteTime -gt (Get-Date).AddHours(-1) | Copy-Item -Destination $E
Get-ChildItem $E | Get-FileHash -Algorithm SHA256 | Format-Table -AutoSize | Out-File "$E\SHA256SUMS.txt"
python hardware_checks\probe.py --summary (Get-ChildItem $K\hardware_checks\runs\*.ndjson | Sort-Object LastWriteTime | Select-Object -Last 1).FullName | Tee-Object "$E\probe_summary.txt"
Compress-Archive -Force $E "$HOME\Desktop\slot1_evidence.zip"
```
Also: stop the screen recording (Cam 1 + Cam 2 + console), download the **power CSV** once (1V8 + 3V3 graphs: idle vs inference), and get `slot1_evidence.zip` off the lab PC (Live Lab file download if offered; else copy `probe_summary.txt` text through the remote clipboard). Pass: evidence saved.

## Minute 58–60 · unplug cleanly (Christo)
Leave the board on the stock image if time allows (`make -C "$STOCK" program …`), otherwise just **Unplug** in the Live Lab UI.

---
## Decision tree right after the slot (post in the STATUS files within 1 h)
| Result | Then |
|---|---|
| mask_pct toggles with the person, ≈ 0 when empty, frame_id advances | set `HO_MASK_VALIDATED=1` + measured `HO_MASK_MIN_PIXELS`, `sensor_ttl_ms = max(5000, 4 × frame period)` for Slot 2 |
| mask stays 0 / never clears | Face-ID detection count fallback or **labelled** injection (`set_source_mode injected_observation`) |
| window zone moves with the umbrella only | `HO_DESK_ENABLED=1`, `HO_DESK_THRESHOLD` = between noise and the umbrella step |
| ≥ 9/10 decoded on the board | on-board Sound Key is real: Slot 2 = check-in + replay + expired with fresh backend chimes |
| tones seen but < 9/10 decoded | more volume / the single chime; check `ovr` (overruns) and the louder channel |
| no tones | phone-tap fallback (`owner_arrived`, "no presence proof") + the host decoder demo |
| internet yes / no | hosted backend + jury race / local mode on the lab PC |
Then book Slot 2 (Sat afternoon) and Slot 3 (Sun 08:00–09:00).

## Results template (`hardware_checks\runs\slot1-results.md`)
```
Slot 1, Sat 28 Nov 2026, start hh:mm, end hh:mm, operator Christo
Kit: KIT_PSE84_EVAL_EPC_  BOOT SW: ___  camera: ___  image before: ___
Stock vision: mask on Cam 2 yes/no, FPS ___, inference ms ___
Probe build: route A/B, HO_DEFINES ___, build ID ___, build OK yes/no (first error: ___)
Probe frames: fps ___, mask_pct empty ___ / person ___, desk window empty ___ / umbrella ___, center ___, door ___
Audio: labtest matched __/10, ladders __, louder channel L/R (rms __/__), overruns __, fallback used yes/no
Internet from lab PC: yes/no (HTTPS ms ___), bridge probe heard heartbeats yes/no
Evidence: slot1_evidence.zip sha256 ___ ; power CSV yes/no ; video yes/no
Failed gates + reason: ___
```
