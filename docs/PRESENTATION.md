# HANDOVER: the presentation (5 minutes, with a 1-minute video)

The judges score six parts, 5 points each (see the rubric). Every block below names the part it is for. They score **what we demonstrate**, and they want us to say **what is simulated**.

## Before you start (15 min, see `TEAMMATE_START_HERE.md`)
1. Start the laptop side: `powershell -ExecutionPolicy Bypass -File esp32_velxio\tools\start_demo_stack.ps1`.
2. Velxio:
   1. Import the zip.
   2. Paste `velxio_webcam_helpers.js` and click **Allow** for the camera.
   3. Pick the 3 backup pictures.
   4. Compile, Run, Camera on, Mic on.
   5. Click **Open the PRESENTER screen (linked)**.
3. Presenter screen:
   1. **Fresh demo day**.
   2. With the desks empty and clean: **take the reference**.
   3. **Camera = live webcam**.
   4. Check that **Door voice** says "on".
   5. **Open Leon's phone**, **Open Mira's phone**.
4. **Screen layout:** Velxio door card, Leon's phone and Mira's phone side by side. Keep the presenter screen on your own screen. Laptop volume up.
5. **Camera:** fixed and still. The desks fill the bottom band of the preview, and the person sits above it.

## The 5 minutes
| Time | What you do / say | Part |
|---|---|---|
| 0:00–0:40 | **The problem.** "At the library a group room shows *booked*, but it's empty: the booker is late or never comes. Students walk past an empty room. Booking systems can only cancel, and then the booker loses the room. And the last person out often leaves something on the desk." | 01 Problem |
| 0:40–1:10 | **The idea.** "HANDOVER is a door that *lends* the unused time instead of cancelling, checks the booker in with a one-time sound from their phone, hands the room back politely, and calls you back to your desk." | 02 Idea |
| 1:10–2:10 | **The 1-minute video** (recorded before): the booking story on the board. Nobody comes, the room is offered, Mira borrows it, Leon taps "I'm here", the door asks Mira to wrap up, she leaves, it's handed back. | 04 Working scenario |
| 2:10–3:30 | **Live, the scenarios** (step lists on the presenter screen). **1 · On time:** Leon taps *Book now*, then *I'm here*: the board decodes the sound, "You're in". **4 · Leaves early:** he gets up, taps *I'm leaving early*: green, *Available now*. **2 · No-show:** Leon books, presenter *Skip the 10-min grace*: violet *Free to borrow* on Mira's phone; she borrows and sits; Leon arrives late, *I'm here*: Mira's phone "wrap up within 5:00"; she leaves: "Handed back to you". **5 · Forgotten item** (if time): someone leaves an umbrella on the left desk: the door says "Moment! Please check the window desk". | 03 Ease of use, 04 |
| 3:30–4:20 | **The board.** "The board does the work: its camera watches the zones, its microphone decodes the Sound Key and checks the code, its screen shows the door card, its buttons confirm, and Wi-Fi talks to the campus app. The board decides every colour; the phones and the server can only ask." | 05 Capabilities, 06 On-board logic |
| 4:20–5:00 | **Honest close.** "The board is a simulated XIAO ESP32-S3 in Velxio, running our real firmware. The camera is our laptop webcam, and the phone's sound reaches the simulated microphone digitally. The server runs on this laptop, and there are no cloud services. The code is in our git repository." Then thank them. | required statement |

## If something goes wrong
| Problem | Do | Say |
|---|---|---|
| The webcam picture is bad (light, angle) | in the Velxio panel, click **Picture: empty / person / umbrella**; app → **Camera: prepared pictures** | "We switch to prepared room pictures, same board logic." |
| No CHECK DESK after leaving the umbrella | someone was still in view, or no clean reference: ☰ → **Desk is clean** with empty desks, then repeat | "It needs the clean desk reference first." |
| "I'm here" isn't heard (2 s) | operator app (`/`, gear) → **Door heard the last chime** (labelled INJECTED) | "We hand the board the same code, logged as injected. Same check." |
| Grey CHECKING (restart) | wait up to 30 s for it to come back | "That's a restart. Never green, and it recovers to the last confirmed state." |
| Velxio is dead | play the video, then show `docs/velxio-live-run-2026-11-28.md` | "This is our run, with the real logs." |

## Q&A, short answers
- **Real board?** "A simulated ESP32-S3 in Velxio, which the organisers allow. Real C firmware. We also wrote the rules for the Infineon E84, but no Live Lab slot was free before the deadline."
- **Does the camera recognise people or things?** "No. It compares zones with an empty-room reference: 'someone in the zone' and 'a desk changed'. No faces, no names, no images sent by our firmware."
- **Can someone replay the sound?** "No. Each code works once and expires within a minute."
- **No sound possible?** "'I'm here, but I can't play sound' works too, and it's marked as no presence proof."
- **Privacy?** "No names on the door; the board sends only states and flags. A real deployment needs a data-protection assessment first."

## Banned phrases
Never say: "encrypted"; "proof of identity"; "it detects the umbrella / wallet / phone" (say "the window desk changed"); a head count; "real board" or "E84" for this demo; a number we haven't measured.
