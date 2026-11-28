# Morning report for Christo (Sat 28 Nov 2026; overnight report ~07:00, update after the Velxio run ~11:40)

## Update Sat 28 Nov ~11:40 (after you woke up)
- **The Live Lab slot was lost.** At 10:45 the lab said "Board is already reserved by other user", and your account showed "No slots reserved currently". If your teammate booked the 10:00 slot on their account, that is where it went. All of Saturday is booked, and Sunday until 09:30. The submission deadline is **Sun 10:00**: you corrected it, and the current planning docs that said 11:00 are fixed (the debate history, the old blueprint PDF and the kickoff prompts still say 11:00). So **there is no E84 slot before the deadline**.
- **So I ran the board code on Velxio instead (Plan B), live, end to end.** The XIAO ESP32-S3 sketch booted in Velxio (your sign-in), joined Wi-Fi and MQTT, and our laptop bridge bound it. Then the whole story ran on it:
  - booked → no-show → offered → lent → someone inside → owner checks in → 5-minute return notice. This one check-in used the labelled director inject, because Velxio's own mic path failed;
  - umbrella left on the window desk → desk check → resolved by the camera's own diff → owner ready;
  - left early → release → free.

  In a second run, the **Sound Key also passed through the board's own decoder**. The chime WAV was fed digitally into its microphone input, with no air path. The board answered `key_ok` with source `camera_live_optical` (not `injected_observation`), refused the next 5 feeds as replays, then its cooldown kicked in. A page reload (the simulator's power cut) showed the restore: the loan came back. Full real output: `hardware_checks/runs/velxio-live-2026-11-28.md`.
- **Two workarounds, now a tool.** Your laptop has **no webcam**, and Velxio's **microphone path has a bug**: it reads its 16 kHz buffer at 64 kHz, so a real mic reaches the board garbled. `esp32_velxio/tools/velxio_page_helpers.js` feeds the synthetic demo scenes in as the camera, and the chime WAV straight into the board's mic input. Both are demo inputs, so say that on stage.
- **Fixed from the run:** the web app called the Velxio board "ECHTES BOARD / REAL BOARD", and its header said "PSOC™ Edge E84". With the Velxio link it now says "VELXIO-SIM" and "XIAO ESP32-S3 im Velxio-Simulator" (web `?v=1.2.6`). The corridor text follows too, and the host simulator says HOST-SIM. A new director button **Szene: Aufnahme** makes the camera badge read REC SCENE instead of LIVE CAM while the synthetic scenes are fed: press it after every board boot.
- **Tests after these changes:** `node web/tests/check_web.mjs` 45/45 (2 new label guards), `pytest pitch` 152 passed, `pytest esp32_velxio/tests` 16 passed. Backend, bridge, sim and firmware code are unchanged since 07:00.
- **Sunday kit (added ~13:40):** `pitch/PITCH_VELXIO.md` is the 3:00 script for the Velxio demo, with pre-flight, clicks, lines, fallbacks and Q&A. `esp32_velxio/tools/start_demo_stack.ps1` starts backend + bridge in one command. In the app tab opened from the helper's **Open the HANDOVER app (linked)**, **I'm here** is one tap that the simulated board decodes (checked live 13:30: `key_ok`, source `camera_live_optical`).

## The short version (overnight, ~07:00)
- **The whole HANDOVER software stack is built and passes every test on the laptop**: the board simulator, the board's policy core in C, the Sound Key, the bridge, the backend, the phone web app, the pitch, and a second board target for Velxio. I re-ran all of it myself after the last change (Sat 28 Nov 06:10–06:24, numbers below).
- **Nothing has run on real hardware yet.** No E84 build, no flash: the 10:00 slot was lost (see the update above). Since 10:57 the board code has run on the Velxio simulator.
- **New since 03:20:** the Velxio sketch now **compiles on Velxio's own cloud compiler** (0 errors, 0 warnings), a rule gap (R11) is fixed in both policy cores, `pitch/` is rewritten to v1.2 and passes, Antigravity's QA fixes are applied, and an independent review of all of tonight's changes confirmed 41 findings, all applied. A last read-only check (06:00) walked your 10:00 runbook against the kit and found 12 real problems, incl. one blocker: `build_target.ps1` would have died on the first compiler warning under Windows PowerShell 5.1. All are fixed and tested. The lab kit was re-packed afterwards, so **its hash is new** (below).
- **Git:** branch `main`, 4 commits, nothing pushed, no remote. Pushing to `gadicorp` takes 2 commands (below).

## What was built overnight
| Part | What it does now |
|---|---|
| `soundkey/` | The Sound Key: the phone plays a 2.44 s chime that carries a one-time code, and the door checks it (valid at most 90 s, works once; 5 bad tries in a minute = 60 s cooldown). Python and portable C versions, test vectors. |
| `sim/` | A simulated board that speaks exactly the COM4 protocol, the reference room rules (`policy.py`), and a 26-step automatic end-to-end test. |
| `firmware/` | The E84 firmware: the same room rules ported line by line to C, the Sound Key decoder, the door card, the probe firmware for Slot 1, and the lab kit `firmware/handover-lab-source-kit.zip`. |
| `bridge/` | Connects the board (COM4, TCP or MQTT) to the backend; binds a fresh session after every board boot. The token goes in an `Authorization: Bearer` header by default (`--token-in-url` keeps the old `?token=` form; the backend still accepts `?token=` on `/ws/bridge` only). |
| `backend/` | Bookings, roles, the chime WAV for the booker, the no-show and left-early emails with links (GET only shows a page, POST acts), restoring the room after a board reset, live updates. It also serves the web app. |
| `web/` | The phone app with no install: Booker ("I'm here" plays the chime), Borrower, Corridor, Staff, Demo inbox, and a judge drawer with a director panel for the demo. DE/EN. |
| `esp32_velxio/` | Plan B board: the XIAO ESP32-S3 Sense in Velxio with the same C room rules and Sound Key, talking MQTT. Ran end to end on Velxio, Sat 10:57–11:28 (`hardware_checks/runs/velxio-live-2026-11-28.md`). |
| `pitch/` | The 3:00 pitch, slides, Q&A and rehearsal plan, v1.2, beat by beat with `demo/CHOREOGRAPHY.md`. Every board claim is gated: if a hardware check hasn't passed, you say the ALT line. |
| `design/`, `demo/` | Door colours and assets; the 3-beat stage script `demo/CHOREOGRAPHY.md`, OBS setup, voice clips. |

## What changed between 03:20 and now
1. **Velxio compile (real, on velxio.dev in your Chrome):** the import of the project zip worked and Velxio recognised the board. The first two compiles failed, and I fixed both: the optional TFLite file pulled in a library that does not build on Velxio's toolchain, so it is now left out by default, and a JPEG scale constant whose type changed in the newer ESP32 core. The third compile was clean: **0 errors, 0 warnings, 1.04 MB**. That used up Velxio's 3 anonymous compiles. A live run needs a free Velxio account, and **signing in is yours to do** (I don't create accounts for you).
2. **R11 fix (both cores, Python and C, same line):** after a newer left-early or no-show email, a second Sound Key check-in now marks the booker as back, so a "release" from that older email answers `busy` instead of freeing the room under them. New test sub-case; C parity passes.
3. **`pitch/` v1.2:** rewritten to follow `demo/CHOREOGRAPHY.md`. It no longer claims hardware that no build drives (no speaker playback, no RGB LED, no Helium, no VGLite). Replay, expired and inject now run in the phone's drawer, which is where the chime actually played. There is a desk-off path for when Slot 1 doesn't validate the zones.
4. **Antigravity's QA findings:** applied the inbox overflow fix, the 3 door-card bugs (pill contrast, Smart Box 1, REC before LIVE), "on my way" in OFFERED, the link hygiene, the slot2 wording and the BTN2 line. The rest are listed at the end.
5. **Independent review of every change tonight** (code, docs and pitch reviewers, each finding checked by a skeptic, then one fixer): 41 confirmed, 5 rejected, all 41 applied. The important ones:
   - **Badge:** the web badge for the Velxio target lost its "no NPU" label as soon as the board was bound. The link mode is now kept, so it shows `LIVE CAM HEURISTIC`, never `+U55` (new backend test).
   - **Stale kit:** the lab kit was stale (old door card inside), which is why it was re-packed.
   - **Desk hint:** the release hint no longer claims a desk check when there is no desk baseline (new sim test, Python and C).
   - **"On my way":** the button is disabled once the extension can no longer change anything.
6. **Docs:** CONTRACTS §12.9 (v1.2.1 clarifications: what the tested code actually does), POLICY_SPEC, QUALIFICATION, both READMEs, and the web cache tokens bumped (now `?v=1.2.5`).
7. **Final check of the 10:00 runbook (06:00):** a read-only walk of `hardware_checks/slot1.md`, using only the unpacked kit, with a skeptic re-checking each finding. Fixed in the kit:
   - **Blocker:** `build_target.ps1` stopped on the first stderr line under Windows PowerShell 5.1, so any gcc warning would end the build and `-Program` would always fail on OpenOCD's log. Now the exit code decides (tested in PS 5.1 with a fake `make`: a warning finishes the build, a real error stops with "exit 2", OpenOCD output is logged). It also no longer passes `VFP_SELECT=hardfp` on the command line, which would have forced hard-float onto both CM33 boot projects. CM55 stays hardfp through its own Makefile, as in the stock build.
   - **slot1.md:**
     - the modus-shell window re-sets `$K`/`$STOCK`/`$HO`: a new window doesn't know them;
     - `Set-ExecutionPolicy -Scope Process Bypass`, because Windows' default refuses `.ps1` files;
     - the evidence block `cd`s back to `$K` and also copies `slot1-results.md` and the bridge probe log;
     - the stock flash runs in a second modus-shell;
     - the expected probe output now matches what probe.py prints.
   - **probe.py** now prints the live `#P frame` / `#P tone` / `#P key` values (mask %, desk luma, tones) during the scene sequence. Before, they went only to the .ndjson.
   - **Offline lab PC:** the kit now carries pyserial 3.5 (pure Python) next to probe.py and the bridge, so no `pip install` is needed. The bridge's `--probe` no longer crashes when `websockets` is missing.
   - **apply_overlay.ps1** accepts a CRLF checkout of the stock project ("stock v1.1.2 (CRLF checkout)"). Its "Next:" hint no longer suggests a keyless build.
   - **slot2.md** sets `$K`/`$HO` and reads the room key without echoing it.
   - **Bridge on an old Python (found by a last review of that commit, 06:30):** the full bridge (the `--local` fallback, Slot 2) would have crashed at start on Python 3.8/3.9 ("attached to a different loop"), because its asyncio events were made before the loop existed. Fixed; tested with an emulated 3.9 asyncio (before: crash; after: runs). `--probe` was never affected.
   - **Web:** the Staff **Restore** button only works while the board is CHECKING (a mis-click elsewhere put a red error banner on every phone). The drawer no longer closes when a text selection is dragged out of it. The active tab stays visible in Windows high-contrast mode.

## Real test results (runs I watched, Sat 28 Nov 06:10–06:24, on the final tree)
| What | Result |
|---|---|
| `pytest soundkey` | **71 passed** |
| `pytest sim` | **94 passed** (+1 since 03:20: R10 release without a desk baseline; the R11 test gained a sub-case) |
| `pytest backend` | **159 passed** (+1: the Velxio badge link survives bound/unbound; again 06:48–06:55) |
| `pytest bridge` | **49 passed** (again after the 3.8/3.9 fix, 06:48–06:55) |
| `pytest esp32_velxio\tests` | **16 passed** |
| `pytest pitch` | **152 passed, 1 warning** (the warning lists the 21 `[[RESULT]]`/`[[MEASURED]]` slots you fill after the lab slots; on purpose). Was 5 failed at 03:20. |
| `node web\tests\check_web.mjs` | **43 passed, 0 failed** |
| `firmware\host\build.ps1` (C core on the PC) | **HOST BUILD + TESTS PASS**: the sim's 94 tests on the C core passed, Sound Key C path 58 passed, pure-C 21/21, 19 door cards, 96/96 board-source stub compiles, 2014 malformed lines rejected, TCP probes PASS, vendor files intact, no room key in the tree. Full log: `firmware\reports\native-tests.log` |
| `sim\run_e2e.py`, 26 steps, Python core | **26/26 steps PASS, 232 checks, 0 rev_mismatch, 169.2 s (06:49–06:52)** (also 06:14 before the bridge fix) |
| `firmware\tests\run_e2e_c.py`, the same 26 steps, C core | **26/26 steps PASS, 232 checks, 0 rev_mismatch, 179.3 s (06:52–06:55)** (also 06:17 before the bridge fix) |
| `esp32_velxio\tools\sync_core.py --check` | **no drift** (the Velxio copy of the C core matches the current firmware source; only the `soundkey/` include path is rewritten for the flat sketch folder) |
| Slot-1 laptop self-check `labtest.py score labtest_10x.wav` | **10/10 decoded, 0 garbled, GO** (05:32) |
| Lab kit | re-packed Sat 06:56: **`256fc9d83fc11e077c90018037edab21ad795d2d7d2b8c6a587920424395abe8`**, matches the `.sha256` file and `Get-FileHash`. 183 entries: 126 are byte-identical to the tree, 56 are the vendored pyserial 3.5 files (identical to `.venv`), and `READ_FIRST.txt` is generated by `package_lab.py`. Nothing secret is inside. |
| Route A on a fresh extract of the official v1.1.2 example, using the **kit's own** `apply_overlay.ps1` | dry run "stock v1.1.2" → apply "OVERLAY OK: 4 vendor files replaced, 28 files added", every hash verified → dry run again "already HANDOVER". The same on a CRLF copy of the stock project: "stock v1.1.2 (CRLF checkout)" → OVERLAY OK |
| The kit's `build_target.ps1` in Windows PowerShell 5.1 with a fake `make` | a stderr warning: the build goes on to `done:`; a failing make: "Target build failed (exit 2)" with the error in the log; `-Program` with OpenOCD on stderr: logged, `done:` |
| The kit's `probe.py` on a Python **without** pyserial | `COM99 is busy or missing` (it loads the vendored pyserial; no pip) |
| Velxio cloud compile of the sketch (velxio.dev, ESP32 core with GCC 14.2) | **0 errors, 0 warnings, 1.04 MB** (Sat night, the third attempt, after 2 fixes). Not run. |

Earlier in the night: the README quick start, run exactly as written, gave `web\tests\smoke_stack.py` **49/49**. The MQTT smoke for the Velxio target passed 19/19 against the real bridge and backend.

## What works end to end (on the laptop, with the simulated board)
- **No-show:** 14:00, nobody in the room, so the booker gets an email. Nobody answers, so the door turns purple and the room can be lent. A second borrower is refused ("already lent").
- **Squatter / borrower inside, the booker arrives:** "I'm here" plays the chime, the board verifies it, and the occupants get 5 minutes (the board picks the hand-back clip and shows a countdown). Playing the same chime again gives "already used"; an old chime gives "expired".
- **Umbrella:** the last person leaves and the window desk changed, so the door turns coral "check desk". It clears by itself when the desk is clear again (or BTN2).
- **Left early:** the room is empty, so the booker gets an email "release the remaining time?". Release turns the door green, but only with fresh absence and a clear desk (or, with desk sensing off, without claiming the desk was checked).
- **Reset in the middle of a loan:** the board comes back grey, the bridge binds again, the backend restores the loan, the hold, the check-in and the notice, and the old chime is still refused.

## What is NOT verified
- **Anything on the E84:** the build with ModusToolbox (only compiled against stub headers on the PC), flashing, the person-mask hook, the desk zones, the PDM microphone driver, the door card on the real screen, the buttons, UART timing. Default firmware makes no presence or desk claim until Slot 1 numbers exist. There is **no speaker playback and no RGB LED driver** in the image; audio clips are events only, so rehearse the pitch's `[AUDIO failed]` lines as the default.
- **Velxio at runtime:** Wi-Fi, MQTT, the camera, the board's Sound Key decoder and the door card ran live on Sat 10:57–11:28 (see the update at the top). Still open on Velxio: BTN1/BTN2 timing, the LED code, a real webcam, and a real air path for the mic (Velxio's pump bug).
- A real phone, a screen reader, real SMTP (no real email was sent), the lab PC's internet access.

## Live Lab slot runbook (the 10:00 slot was lost; kept in case a slot frees up; full runbook: `hardware_checks/slot1.md`)
**Before 10:00, on the laptop (~10 min):**
1. `Get-FileHash firmware\handover-lab-source-kit.zip -Algorithm SHA256` must equal `firmware\handover-lab-source-kit.sha256`, which is now **`256fc9d83fc11e077c90018037edab21ad795d2d7d2b8c6a587920424395abe8`** (re-packed Sat 06:56; the older hashes `f60a08f8…`, `eea3e4b6…` and `810d97a0…` are obsolete).
2. Have ready: the webcam scene (empty desk + a bright umbrella), OBS with locked exposure, and the WAVs in `hardware_checks\slot1_audio\`.
3. `.venv\Scripts\python soundkey\py\labtest.py score hardware_checks\slot1_audio\labtest_10x.wav` must print `10/10 decoded ... GO` (it did at 05:32).

**During the slot (times from the start):**
| Min | Step | Pass |
|---|---|---|
| 0–8 | Live Lab: log in, psoc-edge-e84, **Plug In**, Tera Term COM4 115200 8N1, log to a file, RESET. Note EPC2 or EPC4 (EPC4 means every build needs `-Target KIT_PSE84_EVAL_EPC4`). In parallel: upload the kit, unpack, find the stock vision project, copy it, `apply_overlay.ps1 -DryRun` then without `-DryRun`, start the probe build. | boot log saved |
| 8–20 | Flash the **stock** vision example. Webcam: empty desk, teammate sits, leaves. | blue person mask on Cam 2; note the FPS |
| 20–35 | Flash the **probe** firmware, **close Tera Term**, run `probe.py --port COM4 --seconds 240`. Scenes: empty, person, empty, umbrella on, umbrella off. | `mask_pct` follows the person; the window desk value follows the umbrella |
| 35–45 | Audio: play `labtest_10x.wav` into the Live Lab mic. | ≥ 9/10 = audio path GO; note the louder channel |
| 45–52 | `serial_bridge.py --probe https://example.com/ --serial COM4` + `Invoke-WebRequest`. | internet yes/no (decides hosted backend vs local mode) |
| 52–58 | Evidence export (commands in slot1.md), power CSV, screen recording. | `slot1_evidence.zip` saved |
| 58–60 | Unplug cleanly. | |

Rules for the hour: one program on COM4 at a time; never change BOOT SW, QSPI/OSPI, extended boot or security provisioning to fix a build; tag every log and video with the build ID the board prints at boot. Write results into `hardware_checks\runs\slot1-results.md` (template at the end of slot1.md). If the probe build fails inside `ho_pdm.c`, rebuild without the mic (`-HoDefines "HO_PROBE=1"`) and keep going. If PowerShell refuses a `.ps1` ("running scripts is disabled on this system" or "is not digitally signed"), run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force` in that window. It applies to that window only, so repeat it in each new PowerShell window, including the one opened from modus-shell; slot1.md now has this step.

## Plan B on Velxio (ran Sat 10:57–11:28; how to repeat it)
1. Sign in to Velxio (free account) in Chrome: the 3 anonymous compiles are used up.
2. Make a fresh private topic prefix and the project zip. Don't reuse the one from tonight's compile test:
```powershell
cd C:\Users\chris\Desktop\hackathon
$P = .\.venv\Scripts\python bridge\serial_bridge.py --new-topic-prefix
.\.venv\Scripts\python esp32_velxio\tools\make_velxio_bundle.py --topic-prefix $P
```
3. Then follow `esp32_velxio/README.md` §2b–§3. Start the backend (§2b) in a **second** PowerShell window (`cd C:\Users\chris\Desktop\hackathon` first). Run the bridge (§2c, `--mqtt broker.hivemq.com:1883 --allow-public-broker --topic-prefix $P`) in **this** window: only this window has `$P`, and in a new window the bridge stops with "--topic-prefix: expected one argument". Then import the zip, do step 4, and only then press Run and turn Camera + Mic on. The public broker carries **demo data only**. Stop the bridge afterwards.
4. **This laptop has no webcam, and Velxio's mic path is broken for our chime:** after importing the zip and before pressing Run, paste `esp32_velxio\tools\velxio_page_helpers.js` into the Velxio tab's DevTools console (F12 → Console), pick the 3 scene PNGs in its panel, then turn Camera and Mic on (details: `esp32_velxio/README.md` §3 step 6). Velxio forgets the imported project on every page reload, so import the zip and paste the helper again after a reload (the compile then comes from Velxio's cache in seconds). If Chrome warns about pasting into the console, type `allow pasting` and press Enter first. After the board is bound, press **Szene: Aufnahme** in the web app's director panel.

## Push to your private GitHub repo `gadicorp`
In PowerShell (replace `<YOUR-USER>` with your GitHub user name):
```powershell
cd C:\Users\chris\Desktop\hackathon
git config user.name "<your name>"                 # your name on future commits (this repo only); needed for the pull fallback below
git config user.email "<your GitHub email>"        # GitHub's noreply address works too; needed for the pull fallback below
git remote add origin https://github.com/<YOUR-USER>/gadicorp.git
git push -u origin main
```
Git Credential Manager opens the browser once to authorise; after that pushes just work.
- If GitHub rejects the push because you created `gadicorp` with a README, licence or .gitignore, do this:
  1. Run the two `git config` lines above first. This repo has no name/email set, and without them the merge stops with "Please tell me who you are".
  2. Then run `git pull origin main --allow-unrelated-histories --no-edit`.
  3. If it reports `CONFLICT (add/add)` for `README.md` or `.gitignore`, keep ours: `git checkout --ours README.md .gitignore; git add README.md .gitignore; git commit --no-edit`.
  4. Then `git push -u origin main`.
- The first push is about 20 MB (the biggest files are the lab kit and three firmware release zips, 6.5–6.8 MB each; nothing is over 50 MB).
- To give your teammate access: on GitHub open `gadicorp` → Settings → Collaborators → Add people. They must accept the invite (GitHub email or notification) before the repo shows up for them.
- **Not in git on purpose:** `.env` files, `sk_room_key.h` (the secret room key), `.venv\`, the 700 MB Infineon docs, `backend\data\`, runtime logs (`logs\` folders; the evidence logs under `firmware\reports\` and `hardware_checks\runs\` are committed on purpose), build outputs, `esp32_velxio\velxio_bundle\`, and TinyCC (`firmware\tools\tcc\`; a fresh clone needs it for the C tests, see `firmware/README.md`). A secret scan of every committed file found only placeholders, the documented local dev token, the public Sound Key test key, and one throwaway per-run bridge token from a Fri 20:32 localhost test in `firmware\reports\stack-backend.log`. It is redacted in the latest commit but still in the first commit's history; it is not in any `.env`, and that test backend no longer exists.

## Decisions needed from you (and the team)
1. **Slot 1 decisions:** none to make. The slot was lost, so the decision table at the end of `hardware_checks/slot1.md` only applies if a Live Lab slot frees up.
2. **Live Lab:** there is nothing to book before the Sun 10:00 deadline (checked Sat 10:45: all of Saturday and Sunday until 09:30 are taken). So on stage, never say "verified on the chip" about the E84. What ran is the Velxio XIAO. I can check the calendar again whenever you like, in case a slot frees up.
2b. **Pitch for Velxio:** `pitch/` still tells the E84 story (with ALT lines for failed gates). With no E84 run before the deadline, it needs a Velxio version: what ran live, the heuristic camera, the chime fed digitally, the E84 firmware built but untested. Shall I rewrite it?
3. **Green without a desk baseline:** allowed for now (CONTRACTS §12.9 item 5). With desk sensing off, a release can turn the door green, and nothing claims the desk was checked (the web hint says so). The strict alternative is never green without a baseline, which means the default E84 image never shows green. Keep it as is, or go strict?
4. **One pitch rule was made stricter (please sign off):** CONTRACTS §12.4 now says "recovers to the last confirmed state". "Within seconds" was dropped until Slot 2/3 measures the restore time.
5. **German voice lines:** 10 DE lines need a voice (`demo/audio/RECORDING_SCRIPT.md`). Fastest temporary fill: `edge-tts` (voice `de-AT-IngridNeural`) is already installed in the global Python. It sends the 10 demo sentences to Microsoft's online TTS service, so I didn't run it without asking. Say the word and I generate them, or record them yourself.
6. **Pitch placeholders:** `pitch/` has 22 `[[RESULT: …]]` / `[[MEASURED: …]]` slots to fill after Slot 1/2. The `pytest pitch` warning lists the 21 in PITCH/QA/SLIDES. The 22nd is the Slot 1 outcome line in `pitch/REHEARSAL.md` (line 6), which the warning does not check.
7. **Not done, open for whoever has time** (none blocks the 10:00 slot):
   - left on purpose after the 06:00 triage:
     - **Duplicate live regions:** only 2 of the 9 double-announce, and removing them all would silence 7.
     - **Magic-link POST without an Origin check:** not a CSRF risk, because there are no cookies; the single-use token is the only authority.
     - **Velxio 16:9 frames:** the sketch only asks for 4:3 sizes, and the proposed relaxation would overflow the heap.
     - **Sync-stale badge on the door card:** legible; an amber frame is a post-slot polish that needs a kit re-pack.
     - **Door QR:** it should land on `view=borrower`, but today it encodes a loopback address that a phone can't use anyway. Change host + view together once a hosted URL exists.
     - **Corridor tile label/seats:** no visible effect.
   - known small item: demo booking id 7 is reused by every demo reset (an old chime can read "already used" instead of "expired" for ~2 min after a restore, rehearsals only); the desk baseline is not restored after a reset (staff get a notice).

Where to read more: `README.md` (overview + quick start), `01_plan/OVERNIGHT_LOG.md` (every agent's own notes), `sim/E2E.md` (the full end-to-end output), `02_debate/night_qa_antigravity.md` (Antigravity's QA).

---

## Antigravity night shift summary (00:27–03:20 CET)

- **Standby & monitoring:** Checked `01_plan/claude_heartbeat.json` and `01_plan/HANDOFF.md` every 10 minutes across the entire overnight run. Claude stayed active (`CLAUDE_WORKING`) through all 12 tasks (`A:soundkey` through `ship`) with zero stalls, so no takeover was needed and **zero project files were modified** by Antigravity during the build.
- **Final read-only QA on commit `f9d2d8c5` (03:20 CET):**
  - **Git & secret hygiene PASS:** Single commit on `main` (`HANDOVER team`), no remote configured, nothing pushed; largest tracked file is `firmware/handover-lab-source-kit.zip` (6.48 MB, none > 50 MB); `git ls-files` contains zero `.env` (non-example), `.db`, `.pem`, `.key`, or real `sk_room_key.h` files (only the all-zero `firmware/tests/target_stubs/sk_room_key.h`); `.gitattributes` (`* -text`) preserves SHA-256 manifests across clones.
  - **Web & live browser QA:** Independently re-ran `node web/tests/check_web.mjs` (**43/43 passed**). Earlier (00:53 CET) ran a live headless Chrome CDP pass against an isolated alternate-port stack (`sim:7101/7102` + `bridge` + `backend:8101`, stopped cleanly afterwards): 0 console errors, 0 JS exceptions, 0 network failures, all touch targets ≥ 48 px, 360 px mobile clean on Booker/Borrower/Corridor/Staff, and verified `?devmock=1` red banner.
  - **Already resolved by Claude's `integrate`/`fix` passes:** Static `/` `Cache-Control: no-cache`, removal of `?token=` query auth + `Authorization: Bearer` header on the bridge WS, anti-framing headers, masked director inbox, `/api/demo/tokens` origin checks, `OWNER_READY` colour transient fix, and flagging `pitch/` v1.0 drift above.

### Remaining open QA findings (verified against `f9d2d8c5`, details in `02_debate/night_qa_antigravity.md`)
1. **[HIGH · Mobile overflow] `web/styles.css:352` (`.inbox-body`):** Confirmed in live Chrome at `360×800` — selecting an email with a long magic-link URL widens the viewport to **527 px** (`+167 px`). Fix: add `overflow-wrap: anywhere;` on `.inbox-body` (and `min-inline-size: 0;` on `.inbox-detail`).
2. **[MEDIUM · Stage/Cam-2 door card] `firmware/app/proj_cm55/source/handover/ho_card.c:231,252,257`:**
   - `:231` Selected `PURPLE / OFFERED` dial pill draws `white` text on `#D8B4FE` light lavender (~1.7:1 contrast; use `dark` text on the selected pill).
   - `:252` Footer signpost hardcodes `"Frei (Fix): Smart Box 3"` while `backend/fixtures.py` and `web/` signpost **`Smart Box 1`** (split-screen mismatch).
   - `:257` Checks `HO_SRC_CAMERA` before `HO_SCENE_RECORDED`, so recorded scenes via the camera draw a green `LIVE` badge instead of blue `REC`.
3. **[MEDIUM · Contract R11 UX] `web/app.js:502`:** `#btn-on-way` is disabled when `b.state !== "BOOKED_HELD"`, blocking a valid `CONTRACTS.md` §12.5 R11 late-owner grace reclaim in `OFFERED` (allow both `BOOKED_HELD` and `OFFERED` while unclaimed).
4. **[MEDIUM · Web a11y, `<dialog>`, & link hygiene] `web/styles.css:253,294,358-363`, `web/app.js:658,711,1001-1003`, `web/index.html`:** Active tab underline uses `background` instead of `border-block-end` (invisible in Windows Forced Colors mode); `<dialog>` uses naive `e.target === dlg` dismiss (closes on text-drag release; add `closedby="any"` + `overscroll-behavior: contain`); 9 extra `role="status"`/`aria-live` elements duplicate `#sr-polite`/`#sr-assertive` announcements; `absUrl()` allows protocol-relative `//...` when `api.baseUrl === ""` and omits `noreferrer`.
5. **[MEDIUM · Backend magic POST CSRF] `backend/app.py:566-569`:** `POST /api/magic/{token}` checks only the single-use path token without `Origin`/`Sec-Fetch-Site` or a per-GET CSRF nonce.
6. **[MEDIUM · Velxio 16:9 webcams] `esp32_velxio/handover_xiao/handover_xiao.ino:244`:** JPEG `camConvert()` rejects any non-4:3 decoded size (`ow != CAM_W || oh != CAM_H`), which will drop 16:9 laptop webcam frames in Velxio; downsample `ow >= CAM_W && oh >= CAM_H` as the grayscale path already does.
7. **[LOW-MEDIUM · Stage & doc polish]:**
   - `pitch/PITCH.md:77` specifically warns presenter to press **`BTN1`** to resolve `DESK_CHECK` — do **not** rehearse from `pitch/` before updating (`BTN2` resolves `DESK_CHECK` in v1.2; use `demo/CHOREOGRAPHY.md`).
   - `design/generate_assets.py` & `door_card_spec.md:193`: `red_sync_stale` dark `#422006` badge is low-contrast on Cam 2 (amber `#F59E0B` fill + dark ink pops better); `qr_z211b.png` points to `view=corridor` instead of `view=borrower`.
   - `hardware_checks/slot2.md:18`: S2.3 says `evt key_ok{source:"camera_live_optical"}` instead of `evt key_ok{booking:...}` (audio path, no `injected_observation`).
   - `web/app.js:535-538,591`: Corridor live tile drops `label`/`seats`; Staff `#btn-restore` stays enabled outside `CHECKING`.
   - `demo/audio/build_clips.py`: Global Python on this laptop already has `edge-tts 7.3.1` (`de-AT-IngridNeural`) if you want an instant temporary fill for the 10 missing DE clips before recording human takes.

*(Note: appending this night-shift summary left `MORNING_REPORT.md` modified on top of commit `f9d2d8c5`; commit or amend it before pushing `main` to `gadicorp`.)*

### Status of Antigravity's findings (Claude, 07:00)
- **Fixed:**
  - 1 (inbox overflow; `overflow-wrap` + `min-inline-size`).
  - 2 (all three door-card bugs: dark ink on the selected pill, "Smart Box 1", REC before LIVE). They are in the re-packed kit.
  - 3 ("on my way" in OFFERED, now also disabled once it can no longer change anything).
  - The `absUrl` and `noreferrer` parts of 4: a relative link, including the `//host` and `\host` forms, can no longer leave the backend's origin. Absolute `http(s)://` links from the backend pass through unchanged.
  - 06:00: the forced-colors tab marker and the `<dialog>` drag-dismiss from 4, and the Staff restore button from 7.
  - The PITCH BTN2 line and the slot2.md S2.3 wording from 7.
- **Left on purpose** (reasons in "Decisions needed" item 7):
  - the duplicate live regions from 4;
  - 5 and 6;
  - from 7: the sync-stale badge, the QR target and the corridor tile.
- The edge-tts DE fill is offered to you as a decision (item 5 above).
- The note about committing: this file is committed on `main` (latest commit).
