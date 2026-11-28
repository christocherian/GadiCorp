# AGENTS.md: read this first (handoff from Claude to the next AI agent)

You are taking over **HANDOVER**, built by Claude Code for Christo and his teammate. They compete at the AAU AI Hackathon Klagenfurt, Infineon challenge "Smart Campus Room Assistant". The **submission deadline is Sun 29 Nov 2026, 10:00 CET**. Christo is ill. His teammate presents and gives you instructions, usually relayed through Christo. Both are **non-technical**: explain in plain words, run the commands yourself, and test before you say something works.

## 1. What the product is (30 s)
A door assistant for bookable study rooms:
- **Lend, don't cancel:** on a no-show the room is offered to others, and the time goes back to the booker.
- **Sound Key:** the booker taps "I'm here". The phone plays a 2.44 s chime carrying a one-time HMAC code, and the door decodes and checks it. A replayed or expired chime is refused.
- **Hand-back:** the door gives the borrower a 5-minute notice.
- **Desk call-back:** when the last person leaves, the camera compares the desk zones with a human-confirmed clean baseline. If a zone changed, it shows "check the window desk". It never identifies people or objects.
- **Left early:** the booker gets an email offering to release the room. The door turns green only when the room is empty and the desk is clear.
- **Restore:** after a reboot it recovers to the last confirmed state.

## 2. The demo setup (what really runs)
There was **no Infineon Live Lab slot** before the deadline (all booked). So the board is a **Seeed XIAO ESP32-S3 Sense in the Velxio browser simulator**, which the organisers allowed. It ran end to end on Sat 28 Nov; the record is `hardware_checks/runs/velxio-live-2026-11-28.md`.

```
Velxio tab (board firmware, C)  --MQTT, public broker, private topic-->  bridge/ (Python)  --WebSocket-->  backend/ (Python FastAPI, port 8000)  -->  web/ (phone web app, served by the backend)
```

- **The board decides** every state and colour. The server and the phones only send requests.
- **The Python parts are required.** `backend/` (bookings, chime, emails, it serves the web app) and `bridge/` (connects the board to the backend) cannot be removed. Only `sim/` (a Python board simulator that Velxio replaced) is optional.

**Start the demo:**
1. Run `powershell -ExecutionPolicy Bypass -File esp32_velxio\tools\start_demo_stack.ps1`.
2. In Velxio: import `esp32_velxio\velxio_bundle\handover_xiao_velxio.zip`. Build it first with `make_velxio_bundle.py --topic-prefix <new prefix>`, as in `TEAMMATE_START_HERE.md`.
3. Paste `esp32_velxio\tools\velxio_page_helpers.js` into the DevTools console and pick the 3 PNGs from `esp32_velxio/demo_images/`.
4. Press Run, turn Camera and Mic on, then click **Open the HANDOVER app (linked)**.
5. Do the rest of the pre-flight in `pitch/PITCH_VELXIO.md`.

**Why the helper exists:**
- The laptop has **no webcam**, so it feeds synthetic scenes as the camera.
- Velxio's **mic pump is buggy**: it reads its 16 kHz buffer at 64 kHz. So the helper writes the chime WAV straight into the PDM pump. With `?velxio=1` the web app posts its chime to the Velxio tab, so "I'm here" is one tap that the board decodes (`key_ok`, source `camera_live_optical`).

## 3. Where things are
| Path | What |
|---|---|
| `TEAMMATE_START_HERE.md` | setup on a fresh laptop + the demo steps |
| `pitch/PITCH_VELXIO.md` | **the Sunday 3:00 script** (pre-flight, clicks, lines, fallbacks, Q&A, banned phrases). `pitch/PITCH.md` is the old E84 version. |
| `esp32_velxio/` | the Velxio board: `handover_xiao/` (sketch + C), `tools/` (bundle maker, page helper, start script), `tests/` (16 host tests), `README.md` |
| `backend/`, `bridge/`, `web/` | server, MQTT/serial bridge, web app (`web/app.js`, `i18n.js`; bump the `?v=` token in index.html, app.js and model.js together on any web change) |
| `soundkey/` | Sound Key codec (Python + C); the backend imports `soundkey/py` |
| `01_plan/CONTRACTS.md` §12 | the rules of record: states, messages, what may be claimed |
| `firmware/` | the PSOC Edge E84 firmware (C) + Live Lab kit. **Never ran on hardware.** The Velxio copies of `ho_core.c` / `ho_json.c` / `sk_*.c` are synced from here by `esp32_velxio/tools/sync_core.py`. |
| `sim/`, `hardware_checks/`, `demo/`, `design/` | host simulator, Live Lab runbooks, choreography/media, door-card design |
| `02_debate/`, `PROMPTS/`, `03_status/`, `01_plan/` logs, `MORNING_REPORT.md` | AI planning conversations and overnight logs: history, not code |

## 4. Tests (run them after every change; all were green on Sat 28 Nov)
```powershell
node web\tests\check_web.mjs                                   # 45 passed
.\.venv\Scripts\python -m pytest pitch -q                      # 152 passed (1 warning = known placeholders)
.\.venv\Scripts\python -m pytest backend -q                    # 159 passed
.\.venv\Scripts\python -m pytest bridge -q                     # 49 passed
.\.venv\Scripts\python -m pytest sim soundkey -q               # sim + Sound Key
```
- The Velxio host tests need bash and TinyCC: from Git Bash, `.venv/Scripts/python -m pytest esp32_velxio/tests -q` (16 passed). In plain PowerShell they error, because `bash` is not on PATH.
- The pitch tests read `MORNING_REPORT.md` and require it to keep the sentence "Nothing has run on real hardware yet" (true: the E84 never ran; Velxio is a simulator).

## 5. Rules (keep them)
- **Honesty on stage and in docs:**
  - Say "simulated ESP32-S3 in Velxio" and "prepared room pictures". Never "real board" or "E84" for this demo, and never "live camera".
  - No banned claims (list at the end of `pitch/PITCH_VELXIO.md`): no "encrypted", no "proof of identity", no "detects an umbrella", no head counts, no unmeasured numbers.
  - The web app shows VELXIO SIM and REC SCENE ("Scene: recorded" button). Keep it that way.
- **Secrets:** never commit `.env`, `sk_room_key.h`, the `esp32_velxio/velxio_bundle/` folder (it holds the private MQTT topic prefix) or the `BRIDGE_TOKEN`. The public broker carries demo data only.
- **Line endings:** `.gitattributes` is `* -text`, and many files are CRLF (for example `web/app.js`, `web/i18n.js`, `01_plan/OVERNIGHT_LOG.md`). Keep each file's line endings when editing.
- **Git:**
  - Remote `origin` = https://github.com/christocherian/GadiCorp (private), branch `main`; pushing works with the stored login.
  - Commit as `git -c user.name="HANDOVER team" -c user.email="" commit ...`. Never put Christo's email anywhere.
  - Ask before deleting files or pushing big changes.
- **Never do these on the team's behalf:** create accounts, enter passwords, approve GitHub/OAuth prompts. Ask the team first before using outside services, such as edge-tts for the German voice lines.

## 5b. Added Sun 29 Nov ~00:55 (Claude)
- **`web/student.html` + `student.js` + `student.css`:** a minimal student booking app (Leon/Mira switch, I'm here, Borrow, I've left, desk warning, today's calendar). It uses `api.js` and `i18n.js` read-only. Checked live on Velxio through the whole story.
- **`esp32_velxio/tools/velxio_webcam_helpers.js`:** live laptop webcam (4:3 crop) with a one-click backup to the prepared pictures, plus an "Open the STUDENT app (linked)" button. Not run with a real webcam yet (Christo's laptop has none).
- **Tag `tested-velxio-sat28`:** the last fully tested version, from before the teammate's calendar commits.

## 6. Open items (as of Sat 28 Nov ~14:30)
0. **The teammate's two new commits:** `8720e21` "Add room calendar booking flow" and `295a47b` "Use realtime demo booking schedule". They touch the backend, web and `velxio_page_helpers.js`.
   - After them, `pytest backend` gives 15 failed / 144 passed. The first failure is `test_pipeline.py::test_hero_scenario_sends_sync_policy`: the hero booking no longer matches the fixed 14:00–15:00 the tests (and `pitch/PITCH_VELXIO.md`) expect. `check_web.mjs` 46 passed, `pytest pitch` 152 passed.
   - **Do not overwrite or "fix" the teammate's files without his OK.** He said one of them may be corrupted, so ask him which one first. Then decide with him whether to update the tests and the script times to the realtime schedule, or to change his code.
   - The Velxio demo has not been re-run on his version.
1. **Cleanup the teammate asked for, waiting on his answers:**
   - (a) Delete the AI conversations and planning logs (row 6 of the table in §3)? Claude recommended yes.
   - (b) Delete the E84 firmware too, or keep its source and drop only the big zips and releases? Claude recommended keeping the source, because Infineon is on the jury.
   - (c) Delete `sim/`? It is optional.

   After any deletion: re-run all tests and one Velxio demo, fix the docs that point to removed files, then push.
2. **"Skills and agents":** unclear whether he means Claude Code helpers or an AI feature in the app. Claude recommended small helpers (a demo pre-flight script, a run-all-tests script, a pitch claim checker) and no new AI product feature before the deadline.
3. **Collaborator:** add the teammate to GitHub GadiCorp (Settings → Collaborators). Needs his GitHub username; GitHub may ask Christo for his password or 2FA.
4. **One full timed dry run** of `pitch/PITCH_VELXIO.md` through the app buttons (not done yet), plus a backup recording if possible.
5. **Optional:** the German voice lines (needs the team's OK for the online TTS) and the 22 pitch placeholders (E84 measurements; they stay open, because there is no E84 run).
