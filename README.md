# HANDOVER: a door that lends rooms instead of losing them

**AAU AI Hackathon Klagenfurt 2026 · Infineon challenge "Smart Campus Room Assistant"**

## The problem
At the library, a student needs a group room. The booking calendar says "booked", but the room is empty: the booker is late or never comes. Today's systems can only wait, or cancel the booking and take the room away from the booker. Meanwhile the last person to leave often forgets something on a desk.

## The idea
A door assistant on the room's board that:
1. **Lends instead of cancels.** If nobody arrives, the unclaimed time is offered. A student borrows it with one tap, and the room still belongs to the booker.
2. **Checks the booker in by sound (Sound Key).** "I'm here" in the app plays a 2.4 s chime with a one-time code. The door decodes it with its microphone and checks it. A recording is refused (each code works once and expires).
3. **Hands the room back politely.** The door, not a person, tells the people inside to wrap up within 5 minutes.
4. **Calls you back to your desk.** When the last person leaves, the camera compares the desks with a clean reference. If a desk zone changed, the door says "Please check the window desk before you go". It never identifies people or objects.
5. **Turns green only when it is true:** the room is empty and the desks are clear.

## What runs where (what is simulated)
| Part | Runs on | Notes |
|---|---|---|
| Door firmware (C): room rules, camera logic, Sound Key decoder + HMAC check, door screen, buttons, LED | **Seeed XIAO ESP32-S3 Sense in the Velxio simulator** (`esp32_velxio/`) | The board senses and decides by itself. A heuristic compares camera zones with an empty-room reference; there is no NPU on this board. |
| Camera input | laptop webcam, or prepared room pictures | fed into the simulated camera (`esp32_velxio/tools/velxio_webcam_helpers.js`) |
| Microphone input | the app's chime, handed digitally to the simulated microphone | Velxio has no air path |
| Board ↔ laptop | Wi-Fi + MQTT over a public broker (demo data only) → `bridge/` | |
| Bookings, chimes, emails, apps | `backend/` (Python, on the laptop) + `web/` | no cloud services, no LLM; emails go to a demo inbox |
| Door voice | the laptop speaker | the board sends which message to say; the presenter screen speaks it with an offline system voice |

## Board capabilities used
**Camera** (presence and desk zones), **microphone** (Sound Key), **screen** (door card with colour, pattern and DE/EN words), **buttons** (BTN1 "still here", BTN2 "desk checked"), **LED** (colour code), **Wi-Fi/MQTT** (link to the campus app).

## Try it
`TEAMMATE_START_HERE.md` has the one-time setup (about 10 min) and the demo steps (about 8 min). The presentation script is `docs/PRESENTATION.md`. The record of a full live run on Velxio is `docs/velxio-live-run-2026-11-28.md`.

**Apps** (served by the backend at `http://127.0.0.1:8000`):
- `/student.html`: the student's phone app (live room status, book, check in with the Sound Key, borrow, leave). `?as=mira` = a second student.
- `/presenter.html`: the presenter's control screen (setup, the five demo scenarios, the door voice). Open it from the Velxio helper so the phones' check-in sound reaches the board.
- `/`: the full operator app (staff view, demo inbox, director tools).

## Repository
| Folder | What |
|---|---|
| `esp32_velxio/` | the board: Arduino sketch + portable C (`ho_core.c` room rules, `hx_vision.c` camera, `hx_audio.c` + `sk_*.c` Sound Key, `hx_card.c` door screen), Velxio helpers, host tests |
| `backend/` | FastAPI server: bookings, roles, Sound Key chimes, emails, restore after a board restart |
| `bridge/` | connects the board (MQTT, serial or TCP) to the backend; binds a fresh session after every board boot |
| `web/` | the student app and the operator app |
| `soundkey/` | the Sound Key codec (Python + C) with test vectors |
| `docs/` | message contract (`CONTRACTS.md`), presentation script, live-run record |
| `presentation/` | the 3 problem slides + the board recording as slide 4 (PowerPoint with the videos built in, PDF copy), and the 1-minute board recording on its own |

## Tests
```powershell
node web\tests\check_web.mjs                       # 46 checks
.\.venv\Scripts\python -m pytest backend -q        # 159
.\.venv\Scripts\python -m pytest bridge -q         # 49
.\.venv\Scripts\python -m pytest soundkey -q       # 71
```
- **Board tests:** the 16 host tests of the board firmware need a C compiler. From Git Bash, with TinyCC or gcc as `CC`, run `.venv/Scripts/python -m pytest esp32_velxio/tests -q`.

## Limits (said in the presentation too)
- The board is simulated (Velxio). An Infineon PSOC Edge E84 version of the same rules was written, but no Live Lab slot was free before the deadline. It lives in git history (tag `tested-velxio-sat28`).
- The camera logic is a change heuristic, not a person detector.
- Bookings are demo data, and the public MQTT broker carries demo data only.
