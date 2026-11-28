# Morning report for Christo (Sat 28 Nov 2026, written ~03:20)

## The short version
- **The whole HANDOVER software stack is built and passes every test on the laptop**: the board simulator, the board's policy core in C, the Sound Key, the bridge, the backend, the phone web app, and a second board target for Velxio. I re-ran all of it myself between 03:05 and 03:20 (numbers below).
- **Nothing has run on real hardware yet.** No E84 build, no flash, no Velxio run. Your 10:00 Live Lab slot is the first time the board code meets the board, so expect build errors, and treat each error as a result (copy the text, take the fallback, keep the time boxes).
- **The project is a git repository now** (branch `main`, one commit, nothing pushed). Pushing to your private repo `gadicorp` takes 2 commands (below). Git will open the browser once so you can sign in to GitHub.
- About "GitHub is connected, right?": no GitHub tool was used tonight and nothing left this laptop. Git for Windows is installed with Git Credential Manager, so your first push handles the sign-in.

## What was built overnight
| Part | What it does now |
|---|---|
| `soundkey/` | The Sound Key: the phone plays a 2.44 s chime that carries a one-time code, and the door checks it (valid at most 90 s, works once; 5 bad tries in a minute = 60 s cooldown). Python and portable C versions, test vectors. |
| `sim/` | A simulated board that speaks exactly the COM4 protocol, the reference room rules (`policy.py`), and a 26-step automatic end-to-end test. |
| `firmware/` | The E84 firmware: the same room rules ported line by line to C, the Sound Key decoder, the door card, the probe firmware for Slot 1, and the lab kit `firmware/handover-lab-source-kit.zip`. |
| `bridge/` | Connects the board (COM4, TCP or MQTT) to the backend; binds a fresh session after every board boot. Token now in a header, never in the URL. |
| `backend/` | Bookings, roles, the chime WAV for the booker, the no-show and left-early emails with links (GET only shows a page, POST acts), restoring the room after a board reset, live updates. It also serves the web app. |
| `web/` | The phone app with no install: Booker ("I'm here" plays the chime), Borrower, Corridor, Staff, Demo inbox, and a judge drawer with a director panel for the demo. DE/EN. |
| `esp32_velxio/` | Plan B board: the XIAO ESP32-S3 Sense in Velxio with the same C room rules and Sound Key, talking MQTT. |
| `design/`, `demo/` | Door colours and assets; the 3-beat stage script `demo/CHOREOGRAPHY.md`, OBS setup, voice clips. |
| Reviews | A contract review and a security review were run, and the fixer applied the findings (details in `01_plan/OVERNIGHT_LOG.md`, 03:00 lines). |
| Shipping (this step) | Root `.gitignore` and `.gitattributes` (files are stored byte for byte, so the hash checks keep working after a clone), `README.md` for judges and your teammate, this report, the first commit. |

## Real test results (runs I watched, Sat 28 Nov 03:05–03:20, on the final code)
| What | Result |
|---|---|
| `pytest soundkey` | **71 passed** |
| `pytest sim` | **93 passed** |
| `pytest backend` | **158 passed** |
| `pytest bridge` | **49 passed** |
| `pytest esp32_velxio\tests` | **16 passed** |
| `node web\tests\check_web.mjs` | **43 passed, 0 failed** |
| `firmware\host\build.ps1` (C core on the PC) | **HOST BUILD + TESTS PASS**: the sim's 93 tests on the C core passed, Sound Key C path 58 passed, 2014 malformed lines rejected, TCP probe PASS, vendor files intact, no room key in the tree |
| README quick start, exactly as written (sim + backend + bridge), then `web\tests\smoke_stack.py` | bridge bound on the first try; **49/49 checks passed** (no-show email, borrow, refusal, Sound Key ok / replay / expired, desk check, left-early email, magic link, green); the bridge token did not appear in the backend log |
| `sim\run_e2e.py`, 26 steps, Python core | **26/26 steps PASS, 232 checks, 0 rev_mismatch, 178 s** (03:11–03:15) |
| `firmware\tests\run_e2e_c.py`, the same 26 steps, C core | **26/26 steps PASS, 232 checks, 0 rev_mismatch, 179 s** (03:15–03:18) |
| Slot-1 laptop self-check `labtest.py score labtest_10x.wav` | **10/10 decoded, 0 garbled, GO** |
| Lab kit hash | `firmware\handover-lab-source-kit.zip` = `f60a08f8849568f0423fe7329c31e74e98f8e6a193c2fa0944958f3e11df51e2`, matches the `.sha256` file |
| `pytest pitch` | **5 failed, 106 passed.** The pitch files are still from Friday 20:21 (v1.0). Their timeline test sends a v1.0 `sync_policy`, and the v1.2 simulator refuses it (`bad_params`). The pitch script needs a v1.2 refresh; the current stage script is `demo/CHOREOGRAPHY.md`. |

Earlier in the night the integrator and the fixer also saw: C core and Python core give **identical** results on the 26 steps (35/35 request verdicts), and the MQTT smoke for the Velxio target passed 19/19 against the real bridge and backend.

## What works end to end (on the laptop, with the simulated board)
- **No-show:** 14:00, nobody in the room, so the booker gets an email. Nobody answers, so the door turns purple and the room can be lent. A second borrower is refused ("already lent").
- **Squatter / borrower inside, the booker arrives:** "I'm here" plays the chime, the board verifies it, and the occupants get 5 minutes (the board picks the hand-back clip and shows a countdown). Playing the same chime again gives "already used"; an old chime gives "expired".
- **Umbrella:** the last person leaves and the window desk changed, so the door turns coral "check desk". It clears by itself when the desk is clear again (or BTN2).
- **Left early:** the room is empty, so the booker gets an email "release the remaining time?". Release turns the door green, but only with fresh absence and a clear desk.
- **Reset in the middle of a loan:** the board comes back grey, the bridge binds again, the backend restores the loan, the hold, the check-in and the notice, and the old chime is still refused.

## What is NOT verified
- **Anything on the E84:** the build with ModusToolbox (only compiled against stub headers on the PC), flashing, the person-mask hook, the desk zones, the PDM microphone driver, the door card on the real screen, the buttons, UART timing, the speaker. Default firmware makes no presence or desk claim until Slot 1 numbers exist.
- **Velxio:** the `.ino` was never compiled (no ESP32 toolchain here) and Velxio itself was never opened. The import format, board name and grayscale camera are educated guesses with fallbacks in `esp32_velxio/README.md`.
- A real phone, a screen reader, real SMTP (no real email was sent), the lab PC's internet access.

## Your 10:00 slot (full runbook: `hardware_checks/slot1.md`; keep it open)
**Before 10:00, on the laptop (~10 min):**
1. `Get-FileHash firmware\handover-lab-source-kit.zip -Algorithm SHA256` must equal `firmware\handover-lab-source-kit.sha256` (it did at 03:05).
2. Have ready: the webcam scene (empty desk + a bright umbrella), OBS with locked exposure, and the WAVs in `hardware_checks\slot1_audio\`.
3. `.venv\Scripts\python soundkey\py\labtest.py score hardware_checks\slot1_audio\labtest_10x.wav` must print `10/10 decoded ... GO` (it did at 03:13).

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

Rules for the hour: one program on COM4 at a time; never change BOOT SW, QSPI/OSPI, extended boot or security provisioning to fix a build; tag every log and video with the build ID the board prints at boot. Write results into `hardware_checks\runs\slot1-results.md` (template at the end of slot1.md). If the probe build fails inside `ho_pdm.c`, rebuild without the mic (`-HoDefines "HO_PROBE=1"`) and keep going.

## Push to your private GitHub repo `gadicorp`
In PowerShell (replace `<YOUR-USER>` with your GitHub user name):
```powershell
cd C:\Users\chris\Desktop\hackathon
git config user.name "<your name>"                 # optional: your name on future commits (this repo only)
git config user.email "<your GitHub email>"        # optional; GitHub's noreply address works too
git remote add origin https://github.com/<YOUR-USER>/gadicorp.git
git push -u origin main
```
Git Credential Manager opens the browser once to authorise; after that pushes just work.
- If GitHub rejects the push because you created `gadicorp` with a README or licence: `git pull origin main --allow-unrelated-histories`, keep both, then `git push -u origin main`.
- The first push is about 38 MB (the biggest files are the lab kit and three firmware release zips, 6.5–6.8 MB each; nothing is over 50 MB).
- Your teammate must accept the collaborator invite (GitHub email or notification) before the repo shows up for them.
- **Not in git on purpose:** `.env` files, `sk_room_key.h` (the secret room key), `.venv\`, the 700 MB Infineon docs, `backend\data\`, logs, build outputs, and TinyCC (`firmware\tools\tcc\`; a fresh clone needs it for the C tests, see `firmware/README.md`). A secret scan of every committed file found only placeholders, the documented local dev token and the public Sound Key test key.

## Decisions needed from you (and the team)
1. **After Slot 1:** the decision table at the end of `hardware_checks/slot1.md` (mask works or the labelled fallback; desk zones; audio GO or the phone-tap fallback; internet yes/no).
2. **Book Slot 2 (Sat afternoon) and Slot 3 (Sun 08:00–09:00).** Both are still unbooked. Slot 2 is where the on-board Sound Key (check-in, replay, expired) has to pass before we can say "verified on the chip" on stage.
3. **Plan B board:** should someone try the Velxio target today (`esp32_velxio/README.md` §2–§3, about 30 min)? Nothing there has run yet.
4. **Pitch refresh:** `pitch/` is still v1.0 (its timeline test fails 5 of 111 against the v1.2 rules). It needs to follow `demo/CHOREOGRAPHY.md` (v1.2, 3 beats).
5. **Choreography bookmarks:** `?session=s-mira` / `s-guest2` in `demo/CHOREOGRAPHY.md` are now ignored (each browser tab gets a random session since the security fix). Use two separate tabs or browsers for the two borrowers.
6. **Contract calls left open by the reviews:** (a) may the door turn green when no desk baseline exists (the default firmware and the Velxio target have no desk check, so a strict rule means they never show green)? (b) should CRC errors count toward the Sound Key cooldown? (c) fix a found corner case in both cores: after a newer left-early email, a second key check-in does not mark the booker as back, so a later "release" from that email is still accepted.
7. **German voice lines:** 10 DE lines need a human voice (`demo/audio/RECORDING_SCRIPT.md`).
8. Small known items: demo booking id 7 is reused by every demo reset (an old chime can read "already used" instead of "expired" for ~2 min after a restore, rehearsals only); the desk baseline is not restored after a reset (staff get a notice); `firmware/reports/QUALIFICATION.md` still quotes older test counts; the web badge says "LIVE CAM+U55" also for the Velxio target, which has no NPU.

Where to read more: `README.md` (overview + quick start), `01_plan/OVERNIGHT_LOG.md` (every agent's own notes), `sim/E2E.md` (the full end-to-end output and open issues).
