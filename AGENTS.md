# AGENTS.md: for the next AI agent working on this repo

**Read first:** `README.md` (what it is), `TEAMMATE_START_HERE.md` (setup + demo steps), `docs/PRESENTATION.md` (stage script).

The team is **non-technical**:
- Explain in plain words.
- Run the commands yourself.
- Test before you say something works.

## The hackathon (rules that matter)
- **Event:** AAU AI Hackathon Klagenfurt, Infineon challenge 01 "Smart Campus Room Assistant".
- **Deadline:** Sun 29 Nov 2026, 10:00 CET.
- **Deliverables:** a 5-minute presentation, a board recording (a 1-minute video of the demo), and access to this git repo.
- **Judging:** 6 parts × 5 points = 30, averaged over 3 judges. A tie is decided by the Interaction score.
  - Creativity: 01 Problem (specific users, well-argued need), 02 Idea (unexpected approach).
  - Interaction: 03 Ease of use (intuitive, clear feedback, handles mistakes), 04 Working scenario (runs end to end on the board).
  - Board: 05 Capabilities (several working together, each with a clear role), 06 On-board logic (the board senses and decides itself).
- **Velxio = same scale.** XIAO ESP32-S3 Velxio teams are scored on the same scale as E84 teams. Simulated signals, cloud services and LLM APIs are allowed, but the presentation must say what is simulated and what runs externally. "We score what you demonstrate."
- **No E84 Live Lab slot was available, so the Velxio demo is the product.** Christo is ill; his teammate presents. Both are non-technical: do the work and explain it simply.
- **The five demo scenarios** are on `web/presenter.html`:
  1. booked, arrives on time;
  2. no-show → someone borrows → late booker → hand-back;
  3. free room → walk-in or book;
  4. checked in, leaves early → release;
  5. forgotten item → spoken desk warning.

## How it runs
```
Velxio tab (board firmware, C)  --MQTT, public broker, private topic-->  bridge/  --WebSocket-->  backend/ (port 8000)  -->  web/
```
- `esp32_velxio\tools\start_demo_stack.ps1` starts the backend and the bridge.
- In Velxio: import `esp32_velxio\velxio_bundle\handover_xiao_velxio.zip`. Build it first with `make_velxio_bundle.py --topic-prefix <new prefix>`; that folder is gitignored, because it holds the private prefix.
- Paste `esp32_velxio\tools\velxio_webcam_helpers.js` into the DevTools console: live webcam or the prepared pictures, plus "Open the STUDENT app (linked)".
- **The board decides every state.** The apps only send requests.
- **The door voice** is the student app speaking the board's `audio` events.

## Rules
- **Honesty:**
  - Say "simulated ESP32-S3 in Velxio". Never "real board" or "E84".
  - The board never names objects: say "the window desk changed", never "umbrella detected".
  - No "encrypted" and no "proof of identity" for the Sound Key.
- **Secrets:** never commit `.env`, `sk_room_key.h`, `esp32_velxio/velxio_bundle/` or a `BRIDGE_TOKEN`.
- **Line endings:** many files are CRLF (`.gitattributes` is `* -text`). Keep each file's line endings.
- **Git:**
  - Remote `origin` = github.com/christocherian/GadiCorp, branch `main`.
  - Commit as `git -c user.name="HANDOVER team" -c user.email="" commit ...`.
  - The teammate also pushes: fetch and rebase before pushing, and don't revert his work.
- **Tests:** after every change, run the list in `README.md`. All were green on Sun 29 Nov ~01:15.

## State (Sun 29 Nov ~01:50)
- **Apps:**
  - `web/student.html` = one student's phone (`?as=leon` / `?as=mira`).
  - `web/presenter.html` = the presenter's control screen: setup, five scenarios, door voice, and the chime relay to Velxio. Open it from the webcam helper.
- **Board fix:** a release from the booker's app sends `fresh: true`, so it is allowed after a re-check-in (R11 still blocks old email links). It is in `ho_core.c` and `backend/protocol.py`.
- **Checked live:** scenarios 1, 2 and 4 through the phones, 01:33–01:47.

## Earlier state (Sun 29 Nov ~01:15)
- **Checked live on Velxio:**
  - the walk-in: someone sits → OCCUPIED → leaves an umbrella → CHECK DESK + spoken "check the window desk" → taken → FREE + "no change detected";
  - the booking story in the student app: offered → borrow → "I'm here" (Sound Key decoded on the board) → wrap-up warning → desk check → handed back;
  - booking from the calendar.
- **Not tested:** a real webcam (Christo's laptop has none). Do one rehearsal on the presenter's laptop.
- **The real-time hero booking** (Fresh demo day) lasts 45 minutes since Sun 29 Nov ~08:50; 15 left only ~3 minutes after the grace skip. The student app's "Start live demo" starts at the current time with the fixed 14:00 hero booking, so the room is free for the walk-in.
- **Removed on Sun 01:15 as junk:** planning notes, AI conversations, the E84 firmware and Live Lab kit, the Python host simulator and the E84 pitch. All of it is in git history; tag `tested-velxio-sat28` = the last version before the cleanup and the teammate's calendar commits.
