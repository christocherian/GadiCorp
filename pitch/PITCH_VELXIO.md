# HANDOVER: Sunday stage script (Velxio demo, 3:00)

**Use this script on Sunday.** We could not get a Live Lab slot before the Sun 10:00 deadline, so the board in the demo is the **Seeed XIAO ESP32-S3 Sense in the Velxio simulator**. The organisers allowed this on Discord. It runs our real firmware: the same C room rules, the Sound Key decoder and check, the camera logic and the door screen. `PITCH.md` stays as the E84 version for the day a board slot exists.

**Honesty, said once at the start of the demo:** "The board is a simulated ESP32-S3 in Velxio. The camera sees our prepared room pictures, and the phone's chime reaches the simulated microphone over a digital link." The web app labels it as well: **VELXIO-SIM**, **REC SCENE HEURISTIC**.

Everything below was run live on Sat 28 Nov (`hardware_checks/runs/velxio-live-2026-11-28.md`).

**Live webcam option:** paste `esp32_velxio/tools/velxio_webcam_helpers.js` instead of `velxio_page_helpers.js`; the setup rules are in `TEAMMATE_START_HERE.md`. In that case:
- Mira really sits in front of the webcam and leaves a real umbrella on the window desk, instead of the teammate clicking Person / Umbrella / Empty.
- Skip "Scene: recorded": the badge then says LIVE CAM HEURISTIC.
- Change the honesty line to: "The board is a simulated ESP32-S3 in Velxio, and its camera is our laptop webcam."
- If the webcam misbehaves, the panel's Picture buttons switch to the prepared pictures. Then press "Scene: recorded".

## Cast and screen
- **CHRISTO** speaks.
- **TEAMMATE** clicks: the Velxio panel and the app tabs. Christo can do both if needed.
- **Projector:**
  - **left:** the Velxio tab. The door screen (the ILI9341 card) is large, and the small black **HANDOVER demo inputs** panel sits bottom-left.
  - **right:** the linked HANDOVER app tab. Set it to **EN**, so Chrome doesn't auto-translate it.
- "Leon" (the booker) and "Mira" (the borrower) exist only in our story. The door never shows names.

## Pre-flight (T−15 min, about 8 min of work)
1. **Laptop:** `powershell -ExecutionPolicy Bypass -File esp32_velxio\tools\start_demo_stack.ps1`. Two windows open: the backend and the bridge.
2. **Chrome → https://velxio.dev/editor/** (logged in to Velxio):
   1. Import `esp32_velxio\velxio_bundle\handover_xiao_velxio.zip`.
   2. F12 → Console → paste `esp32_velxio\tools\velxio_page_helpers.js`. If Chrome asks, type `allow pasting` first. It prints `HANDOVER helpers loaded`.
   3. In the panel, pick `demo_images\empty.png`, `person.png` and `umbrella.png`.
   4. **Compile**, then **Run**. Turn the board's **Camera** and **Mic** on.
   5. In the panel, click **Open the HANDOVER app (linked)**.
3. **The app tab (gear → director):**
   1. **Szene: Aufnahme / Scene: recorded**: the badge must now read REC SCENE.
   2. Load scenario **hero**.
   3. With the Empty scene, **Capture baseline** (confirmed clean).
   4. Wait until the door turns **purple** (about 35 s).
   5. **Policy clock: keep the time, ×1, Set clock**, so the purple waits for the pitch.
4. **Check:** the door is purple, the footer shows ×1, the badge shows VELXIO-SIM and REC SCENE HEURISTIC, and the bridge window shows `HB` lines.

## The 3:00

| Time | Who / click | What the jury sees |
|---|---|---|
| 0:00–0:20 | Christo: the problem | the purple door "free to borrow" |
| 0:20–0:35 | Teammate: **Borrower tab → Borrow**, then panel **Person** | red BELEGT / OCCUPIED, "Lent until …" |
| 0:35–0:55 | Teammate: **Booker tab → I'm here** | the chime plays; the card shows the booking holder is back and a 5:00 countdown; the phone says "Verified …" |
| 0:55–1:05 | Teammate: drawer → **Play the last chime again** | SCHON BENUTZT / ALREADY USED |
| 1:05–1:35 | Teammate: Borrower **I've left**, then panel **Umbrella** | coral TISCH PRUEFEN / CHECK DESK, the window desk lit |
| 1:35–1:50 | Teammate: panel **Person** (~5 s), then **Empty** | red "Handed back", booking protected |
| 1:50–2:20 | Teammate: drawer → Policy clock **14:30, ×20, Set clock** | footer ×20; after ~30 s the left-early email arrives |
| 2:20–2:30 | Teammate: **Demo inbox → Release → confirm** | green FREI / FREE |
| 2:30–3:00 | Christo + teammate: the close | (don't point at the door: it may turn yellow for the next booking) |

### 0:00–0:20 · The problem
> **CHRISTO:** "Every campus has this. A group room is booked, nobody comes, and a student who needs a room walks past an empty one. Booking systems can only cancel. HANDOVER is a door assistant that lends the unused time instead, and gives it back."

### 0:20–0:35 · Lent, not cancelled
> **CHRISTO:** "Leon booked this room from two to three and he's late. The door saw nobody came, so it offered the time. Mira borrows it with one tap. The door shows exactly when it goes back to Leon."
*(Honesty line, once:)* "The board is a simulated ESP32-S3 in Velxio, running our firmware; the camera sees our prepared room pictures."

### 0:35–0:55 · The Sound Key
> **CHRISTO:** "Leon arrives. He doesn't knock and he doesn't argue. He taps 'I'm here', and his phone plays a one-time code."
*(Wait for the card to change, about 2 s.)*
> **CHRISTO:** "The board decoded that sound and checked the code itself. Mira gets five minutes to wrap up. Nobody has the awkward conversation."

### 0:55–1:05 · Used once
> **CHRISTO:** "Someone recorded it? Worthless. Each code works once, and an old one expires."

### 1:05–1:50 · The desk call-back
> **CHRISTO:** "Mira leaves." *(Teammate: I've left, then Umbrella. Wait for coral.)* "The board doesn't know it's an umbrella. It knows the window desk changed since a person confirmed it clean, and it calls her back at the one moment that matters: as she leaves." *(Teammate: Person, then Empty.)* "She takes it, the desk is clear, and the room is handed back to Leon."

### 1:50–2:30 · Leaving early
> **CHRISTO:** "Leon leaves at half past. Watch the clock: times twenty, so ten minutes take thirty seconds. While we wait: every colour you saw was decided by the board at the door. The phones and the server can only ask; the board answers. The camera never says who, only whether someone is in the camera's zone and whether a desk changed."
*(The email arrives.)* "The room asks Leon instead of guessing." *(Release → confirm.)* "Free, and only because the zone is empty and the desk is clear."

### 2:30–3:00 · The close (one line per jury criterion)
> **CHRISTO:** "Creativity: lend, don't cancel. A one-time sound as the check-in. A desk call-back at the door."
> **TEAMMATE:** "User interaction: nothing to do when things go right, one tap when they don't. The door handles the awkward part."
> **CHRISTO:** "Use of the board: our C firmware on the ESP32-S3 made every decision, with its camera, its microphone and the code check, and its screen. The same rules are written for the PSOC Edge E84; running them there is our next step. Our firmware sends no images. Thank you."

## If something goes wrong
| Problem | Do | Say |
|---|---|---|
| The card does not change after "I'm here" (2 s) | drawer → **Door heard the last chime** (inject, labelled INJECTED) | "The simulator missed the sound, so we hand it the same code, logged as injected. Same check." |
| No coral after Umbrella (5 s) | the Borrower tab's **Desk checked** | "One tap confirms the desk." |
| Grey PRUEFE / CHECKING (board restart) | wait for the bind (≤ 30 s) | "That's a restart. Grey, never green, and it comes back to the last confirmed state." |
| Velxio is dead | show the run record `hardware_checks/runs/velxio-live-2026-11-28.md` and the web app | "This is our run from Saturday, with the real logs." |

## Q&A, short answers
- **"Is this a real board?"** "A simulated ESP32-S3 in Velxio, which the organisers allowed. The firmware is real C: room rules, Sound Key decoder, HMAC check, camera logic and screen. The E84 version is built but untested, because no Live Lab slot was free before the deadline."
- **"Does the camera recognise people or things?"** "No. It compares zones with an empty-room reference: 'someone is in the zone' and 'this desk changed'. No faces, no names, no images sent by our firmware."
- **"Can I replay the sound?"** "No. A code lasts about half a minute to a minute and works once. You saw the replay refused."
- **"What if the booker can't play sound?"** "'I'm here without sound' works too, and it is marked as no presence proof."
- **"Why not just auto-cancel no-shows like other room panels?"** "Then the booker loses the room. We lend the unused time and give it back with a notice."
- **"Privacy?"** "No names on the door, and our firmware sends only states and flags, no images. A real deployment needs a data-protection assessment first."

## Banned phrases
Never say: "encrypted", "proof of identity", that the board detects an umbrella or any object, a head count, "real board" or "E84" for this demo, "live camera" for the prepared pictures, or any number we haven't measured.
