# CODEX_HANDOFF.md: everything you need to keep working on HANDOVER

You are joining a hackathon project that was built by another AI (Claude). This file is your full briefing. Read it completely before you change anything. Then read `AGENTS.md`, `README.md`, `TEAMMATE_START_HERE.md` and `docs/PRESENTATION.md`.

The people you work for are **non-technical**:
- Explain in plain words.
- Run commands yourself.
- **Test before you say something works.**

---

## 1. The hackathon
- **Event:** AAU AI Hackathon Klagenfurt 2026, Infineon challenge 01 "Smart Campus Room Assistant".
- **Deadline:** **Sun 29 Nov 2026, 10:00 CET.**
- **Deliverables:** a 5-minute presentation, a board recording (a 1-minute demo video), and git repo access (github.com/christocherian/GadiCorp, private, branch `main`).
- **Judging:** 6 parts × 5 points = 30, averaged over 3 judges. A tie is decided by the Interaction score.
  - Creativity: **01 Problem** (specific users, a well-argued need), **02 Idea** (an approach they did not expect).
  - Interaction: **03 Ease of use** (intuitive, clear feedback, handles mistakes), **04 Working scenario** (runs end to end on the board).
  - Board: **05 Capabilities** (several working together, each with a clear role), **06 On-board logic** (the board senses and decides itself).
- **Rules:**
  - Teams on the Velxio simulator (XIAO ESP32-S3 Sense) are scored on the same scale as teams on the real Infineon PSOC Edge E84.
  - Simulated signals are allowed, but **the presentation must say what is simulated and what runs on external services.**
  - "We score what you demonstrate."
  - No E84 Live Lab slot was free before the deadline, so **the Velxio demo is the product.**

## 2. The product (HANDOVER)
A door assistant for bookable study rooms:
1. **Lend, don't cancel.** On a no-show the room is offered, and another student borrows it. The booking stays the booker's.
2. **Sound Key check-in.**
   - The booker taps "I'm here", and the phone plays a 2.44 s chime carrying a one-time HMAC-signed code.
   - The board decodes it and checks it. A replay is refused, and so is an expired code (about 60 s).
   - **Authenticated, NOT encrypted.** Never say "encrypted" or "proof of identity".
3. **Polite hand-back.** The door, not a person, tells the borrower to wrap up within 5 minutes.
4. **Desk call-back.**
   - When the last person leaves, the camera compares the desk zones (bottom quarter: window / middle / door) with a clean reference a person took.
   - If a zone changed, the door says "Moment! Please check the window desk before you go."
   - It **never names or detects objects**: say "the window desk changed".
5. **Green only when true:** the room is empty and the desks are clear. While unsure it stays grey, never green.
6. **Recovers to the last confirmed state** after a board restart.

## 3. Architecture (what runs where)
```
Velxio browser tab: XIAO ESP32-S3 firmware (C)   <--MQTT, broker.hivemq.com, private 16-hex topic-->   bridge/ (Python)
                                                                                                          |
                                                                                    WebSocket /ws/bridge  v
web/ (student.html, presenter.html, index.html)  <--HTTP + SSE-->  backend/ (Python FastAPI, 127.0.0.1:8000)
```
- **The board is the authority.** It decides every state (`esp32_velxio/handover_xiao/ho_core.c`). The apps and the backend only send requests ("actions"), and the board answers with an ack or a refusal.
- **What is simulated** (say it on stage):
  - the board is Velxio;
  - the camera is the laptop webcam, or prepared pictures;
  - the chime reaches the simulated microphone **digitally** (Velxio has no air path);
  - the presence and desk logic is a change **heuristic** (no NPU on this board).
- **Runs locally:** the server, on the laptop. No cloud, no LLM. Emails go to a demo inbox only.
- **Door voice:** `web/presenter.js` speaks the board's `audio` events with the browser's offline system voice (`speechSynthesis`, `localService` voices).

## 4. Files (repo after the cleanup; old material is in git history, tag `tested-velxio-sat28`)
| Path | What |
|---|---|
| `esp32_velxio/handover_xiao/` | board firmware: `handover_xiao.ino` (Wi-Fi/MQTT, camera task, PDM mic task, ILI9341 door card, buttons, LED), `ho_core.c/.h` (room rules state machine), `ho_json.*`, `hx_vision.c` (camera heuristic), `hx_audio.c` + `sk_*.c` (Sound Key decoder + HMAC), `hx_card.c` (door card), `hx_app.c` (glue), `hx_config.h` (topic prefix, broker, pins) |
| `esp32_velxio/tools/make_velxio_bundle.py` | builds `esp32_velxio/velxio_bundle/handover_xiao_velxio.zip` for Velxio's importer (`--topic-prefix <16 hex>`). **That folder is gitignored, because it holds the private prefix.** |
| `esp32_velxio/tools/start_demo_stack.ps1` | starts backend + bridge in two windows (reads the prefix from the bundle, makes a fresh `BRIDGE_TOKEN`) |
| `esp32_velxio/tools/velxio_webcam_helpers.js` | **paste into the Velxio tab's DevTools console**: webcam (4:3 crop) or prepared pictures as the camera, a silent mic stand-in, the chime feed into the board's PDM pump, and the "Open the PRESENTER screen (linked)" button |
| `esp32_velxio/tools/velxio_page_helpers.js` | the older pictures-only helper |
| `esp32_velxio/demo_images/` | prepared scenes: empty.png, person.png, umbrella.png |
| `esp32_velxio/tests/` | 16 host tests (the C code compiled for the PC with TinyCC/gcc) |
| `backend/` | FastAPI: `app.py` (routes), `hub.py` (board link), `campus.py` (bookings, emails, scenarios, restore), `bookings.py`, `protocol.py` (allowed actions and params: **add new params here**), `mail.py`, tests in `backend/tests/` |
| `bridge/serial_bridge.py` | board link (MQTT / serial / TCP), binds a fresh session after each boot |
| `web/student.html/.js/.css` | **the student's phone app**: one window per student, `?as=leon` (holds the booking account) or `?as=mira` (another student) |
| `web/presenter.html/.js` | **the presenter's control screen**: setup, the five scenarios, "skip the 10-min wait" helpers, live log, door voice, chime relay to Velxio |
| `web/index.html` + `app.js` + `i18n.js` + `api.js` + `model.js` | the full operator app (director tools, demo inbox, staff view). `api.js` is the shared API client |
| `soundkey/` | Sound Key codec (Python + C) + test vectors; the backend imports `soundkey/py` |
| `docs/CONTRACTS.md` | the message contract (frames, actions, rules R1–R13) |
| `docs/PRESENTATION.md` | the 5-minute plan mapped to the rubric |
| `docs/velxio-live-run-2026-11-28.md` | the record of a real live run |

## 5. How to run the demo (Windows, PowerShell, repo root)
1. **One time:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python -m pip install -r backend\requirements.txt -r bridge\requirements.txt
   ```
2. **One time (new private topic):**
   ```powershell
   $P = .\.venv\Scripts\python bridge\serial_bridge.py --new-topic-prefix
   .\.venv\Scripts\python esp32_velxio\tools\make_velxio_bundle.py --topic-prefix $P
   ```
3. **Each demo:**
   ```powershell
   powershell -ExecutionPolicy Bypass -File esp32_velxio\tools\start_demo_stack.ps1
   ```
4. **In Chrome**, on https://velxio.dev/editor/ (logged in):
   1. Import the zip.
   2. F12 → Console → paste `velxio_webcam_helpers.js` (type `allow pasting` if asked; Allow the camera).
   3. Pick the 3 backup PNGs.
   4. **Compile, Run.** Turn the board's **Camera** and **Mic** on.
   5. Click **Open the PRESENTER screen (linked)**.
5. **On the presenter screen:**
   1. Fresh demo day.
   2. Desks are empty → take the reference.
   3. Camera = live webcam (or prepared pictures).
   4. Door voice on.
   5. Open Leon's phone, then Mira's phone.

## 6. The five demo scenarios (all checked live on Velxio, Sun 29 Nov 01:05–01:47)
1. **On time:** Leon "Book now" → "I'm here" → the board verifies the sound → "You're in".
2. **No-show → borrow:** Leon books without checking in. Presenter "Skip the 10-min grace" (×20 clock until OFFERED, then ×1) → Mira "Free to borrow" → Borrow → she sits. Leon arrives late, "I'm here" → Mira "wrap up within 5:00" → she taps "I've left" and leaves → Leon "Handed back to you".
3. **Free room:** "Available now" → a walk-in sits → "In use", or a student books on the spot.
4. **Leaves early:** after 1, he leaves (camera empty) → "I'm leaving early · release" → green. Or presenter "Skip 10 min" → the board notices → asks him to release.
5. **Forgotten item:** someone sits, puts an item on the left desk, leaves → CHECK DESK + spoken warning → takes it → free + "No change detected".

## 7. How to make common changes safely
- **Text, colours or layout in the student app:** edit `web/student.css/.js/.html`, then bump `?v=N` on the `<link>`/`<script>` in `student.html` (browsers cache modules). Keep it a real student's view: no personas or settings on the phone.
- **Presenter helpers / scenario steps:** `web/presenter.html/.js` (bump `presenter.js?v=N`).
- **A new action parameter:** add it in `backend/protocol.py` (the `_SPECS` entry `optional={...}` + the validator in `_V`) **and** handle it in the board's `ho_core.c`. Then **restart the backend** (a running server keeps the old code), rebuild the bundle, re-import and recompile in Velxio (~2.5 min).
- **Board logic (`ho_core.c`, `hx_*.c`):**
  1. Change the code.
  2. Run `esp32_velxio/tests` from Git Bash.
  3. Rebuild the bundle with the **same** prefix (read it from `esp32_velxio/velxio_bundle/files/hx_config.h`).
  4. In Velxio: reload, import, paste the helper, Compile, Run.
- **The operator app (`index.html`/`app.js`/`model.js`):** bump the shared `?v=` token in all three files together (`web/tests/check_web.mjs` checks it).
- **Anything:** run all tests after the change (§9).

## 8. Gotchas (each one cost time already)
- **Line endings:** `.gitattributes` is `* -text`, and many files are **CRLF** (`web/app.js`, `web/i18n.js`, `backend/tests/test_pipeline.py`, …). Keep each file's line endings when editing.
- **Encoding on Windows PowerShell 5.1:** `Get-Content`/`Set-Content` without UTF-8 turns `·`, `…`, `→`, emoji into mojibake (`Â·`). Use `[IO.File]::ReadAllText(path, [Text.Encoding]::UTF8)` and `WriteAllText` with `New-Object Text.UTF8Encoding($false)`, or edit with the editor.
- **Velxio:**
  - It forgets the imported project on every page reload: import the zip and paste the helper again. A reload also restarts the board (it rebinds and restores).
  - Free runs stop after about 1 hour: press Run again.
  - Velxio's own Mic path is broken for this sketch (the pump reads its 16 kHz buffer at 64 kHz). Only the helper's direct PDM feed works.
- **The chime path:** the phone window posts the chime to its opener (the presenter); the presenter relays it to its opener (the Velxio tab, `https://velxio.dev`). So **open the presenter from the Velxio helper, and the phones from the presenter.** Otherwise "I'm here" isn't heard (fallback: operator app → "Door heard the last chime", labelled INJECTED).
- **A backend restart resets the in-memory demo** (bookings, tokens). Reload the phone and presenter pages after it.
- **The hero scenario:**
  - Without `policy_time` it starts a 45-minute booking at the current time (the teammate's real-time mode).
  - The presenter's "Fresh demo day" passes `policy_time = now`, so the fixed 14:00 hero booking is in the future and the room is free.
  - The backend tests pin `policy_time: "14:00"`.
- **Rule R11:**
  - After a no-show email, a check-in sets "reclaimed", and an old email "release" link is then refused (busy).
  - The app's release sends `{"fresh": true}`, which the board allows. Keep that distinction.
- **Release (R10):** it frees the room only after a fresh absence and a clear desk, so the camera must show the room empty.
- **The clean-desk reference** must be taken with empty, clean desks before any desk check can happen. After a board reboot it is lost (`desk: no_baseline`).
- **The webcam:** it must stand still with steady light. Desks fill the bottom quarter of the view, and people sit above it. The first frames after the camera starts become the empty-room reference; to recalibrate, hold BTN2 on the Velxio canvas for 3 s.

## 9. Tests (all green on Sun 29 Nov ~01:50)
```powershell
node web\tests\check_web.mjs                          # 46 passed
.\.venv\Scripts\python -m pytest backend -q           # 159 passed
.\.venv\Scripts\python -m pytest bridge -q            # 49 passed
.\.venv\Scripts\python -m pytest soundkey -q          # 71 passed
```
- **Board tests** (Git Bash; needs TinyCC or gcc as `CC`): `.venv/Scripts/python -m pytest esp32_velxio/tests -q` (16 passed).

## 10. Rules (do not break)
- **Honesty:**
  - Say "simulated ESP32-S3 in Velxio", and "prepared pictures" when they are used.
  - Never claim the real board or the E84 for this demo, never "live camera" for pictures, no head counts, no unmeasured numbers.
- **Secrets:** never commit `.env`, `sk_room_key.h`, `esp32_velxio/velxio_bundle/`, a `BRIDGE_TOKEN`, or the topic prefix. The public MQTT broker carries **demo data only**.
- **Privacy:** no names on the door. The board sends states and flags, never images. Don't put Christo's email anywhere.
- **Git:**
  - `git fetch` and rebase before pushing.
  - Don't revert other people's work.
  - Commit as `git -c user.name="HANDOVER team" -c user.email="" commit ...`.
  - Ask before deleting files.
- **Safety:** don't create accounts, enter passwords, approve OAuth or log-in prompts, or send anything to outside services without the team's explicit OK.

## 11. Open items
- **Real webcam:** never tested (the dev laptop has none). Do one full rehearsal on the presenter's laptop: framing, light, the "Desk is clean" reference, and scenario 5.
- **The 1-minute board recording:** record the screen (Win+Alt+R) while running scenario 2 or the full flow. Label it as the Velxio simulator.
- **Rehearse the 5 minutes** with `docs/PRESENTATION.md`.
- **Optional:** German voice lines; a smoother look on the presenter screen; more rooms with live data (today only Z.2.11b is live; the other rooms are labelled demo data).
