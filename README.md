# HANDOVER: a door-side host for shared campus rooms

**AAU AI Hackathon 2026, Infineon challenge "Smart Campus Room Assistant".** Team: Christo (captain, Live Lab operator, presenter) and teammate (demo actor, co-presenter). Code written mostly by AI agents (Claude, Codex, Antigravity) under the plan in `01_plan/`.

HANDOVER runs on one Infineon **PSOC Edge E84** board per room. The board **sees** whether people are in the monitored desk zone (camera + Ethos-U55 person mask, on the chip), **hears an authenticated check-in** from the booker's phone (the *Sound Key*: a one-time acoustic code, decoded and HMAC-checked on the board), **decides** with an on-board state machine, and **shows and says** the result on the 4.3" door screen and the speaker. The campus side handles bookings, phones and emails. **The board is the only authority: phones and the server can only ask.**

> **Honesty first.** As of Sat 28 Nov 03:00 nothing in this repository has run on an E84 or in Velxio. All results below come from the Python simulator, the same C policy core compiled for the PC (TinyCC), and the real bridge + backend + web app on a laptop. The first hardware test is Live Lab Slot 1 (Sat 10:00, `hardware_checks/slot1.md`). See [Honesty notes](#honesty-notes).

## What problem it solves

| Problem | Who | What HANDOVER does |
|---|---|---|
| **Squatting**: I booked the room, someone is inside | the booker | His logged-in phone plays a one-time chime. The door verifies it and politely asks the people inside to wrap up within 5 minutes, with a countdown. Nobody has to argue. |
| **Ghost booking**: booked, nobody comes | a student in the corridor | No one in the room after the start: an email to the booker ("on my way / cancel"). No answer: the door turns purple ("unclaimed") and the time can be **lent**, never cancelled behind the booker's back. |
| **Left early**: the booker leaves at 14:40 of 15:00 | other students | Empty room for 10 policy-minutes: desk check, then an email "release the remaining 20 min?". Release turns the door green, but only with fresh absence and a clear desk. |
| **Lost items** | whoever forgets something | When the last person leaves and the window desk changed: "Moment! Please check the window desk!" and a coral screen. |
| **Finding a free room** | everyone | Door colours (always colour + border pattern + DE/EN word) and a phone page with no app install. |

Door colours: green FREE, yellow STARTING SOON, red OCCUPIED, purple UNCLAIMED, grey CHECKING (never "free" without fresh sensor data), amber stripes PLEASE RESOLVE, coral pulse CHECK DESK.

## Architecture

```mermaid
flowchart LR
  subgraph BOARD["Room door board: the only authority"]
    CAM["USB camera"] --> NPU["Ethos-U55 person mask<br/>binary presence"]
    CAM --> DESK["Desk-zone diff<br/>(person pixels excluded)"]
    MIC["PDM mic"] --> SKD["Sound Key decoder<br/>+ HMAC-SHA256 verify"]
    BTN["BTN1 still here<br/>BTN2 desk checked / status"]
    NPU --> POL["Policy core ho_core.c<br/>(state machine)"]
    DESK --> POL
    SKD --> POL
    BTN --> POL
    POL --> CARD["4.3 inch door card"]
    POL --> SPK["Speaker clips DE/EN"]
  end

  subgraph STANDINS["Board stand-ins used for development"]
    SIM["sim/server.py<br/>Python reference policy"]
    CSIM["firmware/host/c_sim_server.py<br/>same C core on the PC"]
    XIAO["esp32_velxio/<br/>XIAO ESP32-S3 Sense in Velxio"]
  end

  POL <-->|"NDJSON over UART COM4"| BR["bridge/serial_bridge.py<br/>session binding, relays frames"]
  SIM <-->|"TCP 7001"| BR
  CSIM <-->|"TCP 7001"| BR
  XIAO <-->|"MQTT prefix/up, prefix/down"| BR
  BR <-->|"WebSocket /ws/bridge<br/>Authorization: Bearer"| BE["backend/ FastAPI<br/>bookings, roles, ids/revisions,<br/>chime WAV, email, auto-restore"]
  BE <-->|"HTTP + SSE"| WEB["web/ phone app (PWA)<br/>Booker, Borrower, Corridor,<br/>Staff, Demo inbox, Judge drawer"]
  BE --> MAIL["Demo inbox<br/>(SMTP optional, off by default)"]
```

Why this split: everything that must be trustworthy and real-time (sensing, verification, decisions, feedback at the door) runs on the board. Everything about people and calendars (bookings, emails, phones) runs on the campus server. The wire protocol between them is `01_plan/CONTRACTS.md` (§12 v1.2 normative rules win over everything else).

## Folder map

| Folder | What is in it |
|---|---|
| `00_challenge_brief/` | Challenge text, judging criteria, board facts, examples digest, official Discord info (incl. the Velxio update). The 700 MB Infineon docs (`infineon_docs/`) are **not in git**: the download link is in `DISCORD_INFO.md`. |
| `01_plan/` | **Read first:** `BLUEPRINT.md` (§0 = v1.2 corrections), `CONTRACTS.md` (the protocol; §12 wins), `V1_1_DELTA.md`. Also `PLAN.md` (v1.0), `HUMAN_ROLES.md`, `OVERNIGHT_LOG.md` (what every agent did overnight). |
| `soundkey/` | Sound Key library: Python reference (`py/codec.py`, CLIs, lab test) and portable C99 (`c/`, no malloc), test vectors. |
| `sim/` | Board simulator over TCP + the reference policy `policy.py` (`POLICY_SPEC.md` = the same as a state x event table), hero scenario, `run_e2e.py` (26-step end-to-end run), `E2E.md`. |
| `bridge/` | `serial_bridge.py`: board (COM4 / TCP / MQTT) to backend relay, per-boot session binding, `--probe` internet check. |
| `backend/` | FastAPI backend: booking store, role tokens, command ids + revisions, Sound Key chime WAVs, emails + magic links, auto-restore after a board reset, SSE, serves `web/` at `/`. |
| `web/` | Zero-build phone web app: Booker ("I'm here" plays the chime), Borrower, Corridor, Staff, Demo inbox, judge drawer + director panel. DE/EN. |
| `firmware/` | E84 firmware: our CM55 code in `app/proj_cm55/source/handover/` on top of Infineon's `ml-aihub-deploy-vision` v1.1.2; host build + tests (`host/`, `tests/`); `handover-lab-source-kit.zip` for the Live Lab PC. |
| `esp32_velxio/` | Second target: Seeed XIAO ESP32-S3 Sense in the Velxio browser simulator (Arduino sketch, same C core, MQTT). |
| `hardware_checks/` | Live Lab runbooks `slot1.md` / `slot2.md`, `probe.py` (COM4 tool), test chimes, probe logs. |
| `design/` | Door-card spec, colour table (WCAG contrast checked), generated RGB565 assets + previews. |
| `demo/` | Stage choreography (3 beats), OBS setup, voice clips, backup video. |
| `pitch/` | Pitch script, Q&A, slides, rehearsal checklist, a claims linter. |
| `02_debate/`, `03_status/`, `PROMPTS/` | Planning history between the AI agents, status files, agent prompts. |

## Quick start: the whole demo stack on a laptop (PowerShell)

Needs Python 3.11+ (tested 3.12.10) and, for the web checks, Node (tested 24). From the repository root:

```powershell
# once
python -m venv .venv          # Python 3.11+
.\.venv\Scripts\python -m pip install -r backend\requirements.txt -r bridge\requirements-dev.txt -r sim\requirements.txt
```

Then three terminals, all in the repository root. The token is a local dev value (any 16+ characters, the same on both sides). `SOUNDKEY_DEV=1` uses the **public** Sound Key test key, which is also what the simulator uses when no key is set.

```powershell
# Terminal 1: the simulated board (NDJSON on 127.0.0.1:7001, room/hardware control on 127.0.0.1:7002)
.\.venv\Scripts\python -m sim.server

# Terminal 2: the backend on :8000, which also serves the web app
$env:BRIDGE_TOKEN = 'local-dev-bridge-token-0123456789'; $env:SOUNDKEY_DEV = '1'
.\.venv\Scripts\python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000 --no-access-log --timeout-graceful-shutdown 2

# Terminal 3: the bridge (board -> backend). On the Live Lab PC use --serial COM4 instead of --tcp ...
$env:BRIDGE_TOKEN = 'local-dev-bridge-token-0123456789'
.\.venv\Scripts\python bridge\serial_bridge.py --tcp 127.0.0.1:7001 --local
```

The bridge should print `board is UNBOUND ... sending bind_session once`, then `board BOUND boot=...`. Open:

| View | URL |
|---|---|
| Booker | http://127.0.0.1:8000/?view=booker&lang=en |
| Borrower | http://127.0.0.1:8000/?view=borrower&lang=en |
| Demo inbox | http://127.0.0.1:8000/?view=inbox&lang=en |
| Corridor | http://127.0.0.1:8000/?view=corridor&lang=en |
| Staff | http://127.0.0.1:8000/?view=staff&lang=en |

`&lang=de` for German. The judge drawer (gear icon) holds the live board numbers and the **director panel**: load the `hero` scenario (tick "reset_scenario first"), set the policy clock (x1 / x20), capture the desk baseline, Sound Key replay / expired chimes. The 3-beat stage script is `demo/CHOREOGRAPHY.md`. The simulator's own console (terminal 1, type `help`) moves the "people": `p` person, `n` nobody, `desk window`, `clear`, `b1`, `reset`.

Shortcuts:
```powershell
.\.venv\Scripts\python -m sim.scenarios.hero --spawn --pace 0.5     # the hero flow as a printed transcript, own sim in-process
.\.venv\Scripts\python -m sim.run_e2e                               # starts sim + backend + bridge itself, 26 steps, stops everything (~3 min)
.\.venv\Scripts\python web\tests\smoke_stack.py --base http://127.0.0.1:8000 --ctl 127.0.0.1:7002   # against the 3 terminals above
```

Settings for a real demo (fixed role tokens, real room key, LAN/TLS, `DEMO_MODE`) are in `backend/README.md` and `backend/.env.example`. **Never commit `.env` or `sk_room_key.h`** (both are git-ignored).

## Board paths

### Infineon Live Lab (PSOC Edge E84, the main target)
The jury sees the board through the Live Lab (door screen on Cam 2, our webcam via the Vision Simulation Display, UART console, power graph). The build runs on the Live Lab PC (ModusToolbox): upload `firmware/handover-lab-source-kit.zip` (check it against `firmware/handover-lab-source-kit.sha256`), overlay our files onto a copy of the lab's stock vision project with `firmware/tools/apply_overlay.ps1`, build with `firmware/build_target.ps1`. Step by step, with pass criteria and fallbacks: **`hardware_checks/slot1.md`** (Slot 1: target ID, stock vision, probe firmware, audio path, internet check) and `hardware_checks/slot2.md` (on-board Sound Key, stale sensing, two borrowers, power cycle). On the lab PC the bridge runs `--serial COM4 --local` (close Tera Term first: one COM4 owner).

### Velxio: Seeed XIAO ESP32-S3 Sense (allowed by the organisers on Discord, Fri 19:48)
A second board that plays the same role with the same C policy core and Sound Key decoder, in the free browser simulator https://velxio.dev/xiao-esp32s3-sense-simulator/. It reaches the bridge through a public MQTT broker (Velxio has internet but no localhost). In short:
```powershell
$P = .\.venv\Scripts\python bridge\serial_bridge.py --new-topic-prefix            # random 16-hex topic prefix, keep it private
.\.venv\Scripts\python esp32_velxio\tools\make_velxio_bundle.py --topic-prefix $P  # -> esp32_velxio\velxio_bundle\handover_xiao_velxio.zip
# backend as in the quick start, then:
$env:BRIDGE_TOKEN = 'local-dev-bridge-token-0123456789'
.\.venv\Scripts\python bridge\serial_bridge.py --mqtt broker.hivemq.com:1883 --allow-public-broker --topic-prefix $P --local
```
Then import the zip in Velxio, feed the camera with `esp32_velxio\demo_images\*.png` or the webcam, turn the mic on, Run. Exact steps, wiring and troubleshooting: `esp32_velxio/README.md` §2–§3. Honest scope: no NPU on this target (presence is a change-detection heuristic, labelled `"algorithm":"heuristic","npu":false`), no speaker (clip words on the card), a public broker (demo data only). The `.ino` compiles on Velxio's cloud toolchain (Sat 28 Nov: 0 errors, 0 warnings, `esp32_velxio/README.md` §5); it has not run there yet, and Velxio's anonymous 3-compile limit is used up, so sign in first.

## Tests

From the repository root:
```powershell
.\.venv\Scripts\python -m pytest soundkey -q
.\.venv\Scripts\python -m pytest sim -q
.\.venv\Scripts\python -m pytest backend -q
.\.venv\Scripts\python -m pytest bridge -q
.\.venv\Scripts\python -m pytest esp32_velxio\tests -q
.\.venv\Scripts\python -m pytest pitch -q
node web\tests\check_web.mjs
.\firmware\host\build.ps1                       # C core: own tests, the sim suite on the C core, Sound Key C path, cards, stub compiles
.\.venv\Scripts\python -m sim.run_e2e           # 26-step end to end, Python core
.\.venv\Scripts\python firmware\tests\run_e2e_c.py   # the same 26 steps with the C core as the board
```
The C tests need TinyCC in `firmware\tools\tcc\`. It is **not in git** (`firmware/.gitignore`); `firmware/README.md` names the official release and its SHA256. Without it the Sound Key C harness tests are skipped and `build.ps1` stops.

Last real results are in `MORNING_REPORT.md` (Sat 28 Nov) and, per component, in each folder's README and `sim/E2E.md`. `pytest pitch` passes since `pitch/` moved to v1.2 (it warns about the unfilled [[RESULT]]/[[MEASURED]] placeholders on purpose).

## Honesty notes

- **No hardware evidence yet.** No E84 build, flash or run; no Velxio run; the PDM mic driver, the mask hook, the desk zones, the door card on the DSI panel and the buttons are unverified on a board. The firmware default build makes **no** presence or desk claims (`HO_MASK_VALIDATED=0`, `HO_DESK_ENABLED=0`) until Slot 1 numbers exist.
- **Simulator frames say `"source":"simulator"`**, and the web app shows where every number came from. Injected observations and injected Sound Key codes are labelled as injected.
- **Sound Key** is an authenticated acoustic check-in, not encryption and not identity proof: identity comes from the booking account (only the booker's phone can fetch the chime), proximity from the board hearing a fresh, unused code. Sound can be relayed live; we say so. Codes are valid at most 90 s and work once.
- **Presence** means "a person in the camera's monitored desk zone", not a head count. The desk check says "something changed on the window desk, please check", never "you forgot X". Unknown is never shown as free.
- **Privacy:** our firmware exports no camera imagery over its message channel. The stock Infineon example used in Slot 1 does show the camera image on the board's screen, and the Live Lab streams are Infineon's.
- **Recovery** after a reset restores the last board-acknowledged state the backend logged; changes in the last ~1 s before a power cut can be lost. The desk baseline is not restored (staff get a notice).
- **Emails** go to the demo inbox; real SMTP only with the team's own credentials, off by default. No real email was sent during development.
- Known open items: `sim/E2E.md` §6 and the "next decisions" in `MORNING_REPORT.md`.

## Key documents
`01_plan/BLUEPRINT.md` · `01_plan/CONTRACTS.md` · `sim/POLICY_SPEC.md` · `sim/E2E.md` · `soundkey/README.md` · `backend/README.md` · `bridge/README.md` · `firmware/README.md` · `esp32_velxio/README.md` · `hardware_checks/slot1.md` · `demo/CHOREOGRAPHY.md` · `pitch/PITCH.md`
