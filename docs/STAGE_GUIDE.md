# HANDOVER: stage guide (5 minutes, final version dcb75cc)

## The story in one sentence
"A booked study room sits empty while students search for a room. HANDOVER is a door that lends the unused time instead of cancelling, checks the booker in with a one-time sound from their phone, hands the room back politely, and reminds you of what you left on the desk."

## Roles
- **Speaker:** talks the whole time and faces the judges.
- **Operator:** clicks the presenter screen and the phones, and is the person on the webcam. If you are alone, you do both. Then sit in front of the webcam yourself, and click while you talk.

## 20 minutes before (on the laptop you present with)
1. Start the laptop side: `powershell -ExecutionPolicy Bypass -File esp32_velxio\tools\start_demo_stack.ps1`. Two windows open; leave them open.
2. In Chrome, on velxio.dev/editor (logged in):
   1. Import the zip.
   2. F12 → Console → paste `esp32_velxio\tools\velxio_webcam_helpers.js` (type `allow pasting` if asked; Allow the camera).
   3. Pick the 3 backup PNGs.
   4. Compile, Run, Camera on, Mic on.
   5. Click **Open the PRESENTER screen (linked)**.
3. **Webcam:**
   - The laptop stands on a table and doesn't move, with steady light.
   - The desks are in the **bottom band** of the preview (orange boxes, left = window desk), and the person sits above it.
   - Have a bottle, wallet or umbrella ready.
4. **Presenter screen:**
   1. **Camera = live webcam.**
   2. With the desks empty and clean: **take the reference**.
   3. Door voice on, volume up.
   4. **Open Leon's phone** and **Open Mira's phone**.
5. **Screen layout for the projector:** Velxio door card, Leon's phone and Mira's phone side by side. Keep the presenter screen on the laptop, off the projector if you can.
6. **Velxio stops a free run after about 1 hour.** Press Run again less than an hour before you present.

## 2 minutes before you go on
**Presenter → Fresh demo day.** It creates Leon's booking **now, for 45 real minutes**, so don't press it earlier. Leon's phone shows **"Your room is ready"** (amber).
- Check that the presenter header shows a door state, not DISCONNECTED, and that the log updates.

## The 5 minutes
| Time | Say | Do |
|---|---|---|
| 0:00–0:35 | **Problem (01).** "Every afternoon in our library, group rooms show *booked* but are empty: the booker is late or never comes. Students who need a room walk past it. Today the system can only wait, or cancel and take the room away from the booker. And the last person out often forgets something on the desk." | nothing; look at the judges |
| 0:35–1:05 | **Idea (02).** "HANDOVER is a door that *lends* unused time instead of cancelling it. The booker checks in with a one-time sound from their phone, the door hands the room back politely, and it reminds you of what you left." | point at the door card |
| 1:05–1:30 | "Leon booked this room from now. He's late." | Leon's phone shows "Your room is ready". Presenter: **Skip the 10-min grace** ("we fast-forward the 10-minute grace period"; it takes about a minute, so keep talking). |
| 1:30–1:55 | "Nobody came, so the door offers the time. Mira needs a room: one tap." | Mira's phone, **Free to borrow** (violet): **Borrow 15 min**. Only when her phone says **"Yours for now"** does the operator **sit in front of the webcam** (someone walking in before that closes the offer): In use. |
| 1:55–2:30 | "Leon arrives. He doesn't knock: his phone plays a one-time sound, and the door checks it itself." | Leon's phone: **I'm here**. Leon: "You're in / checked in". Mira's phone: orange **"wrap up within 5:00"**. The voice says "The booking holder has arrived…" |
| 2:30–3:05 | "Mira packs up and leaves, but she forgets her bottle." | Mira: **I've left the room**. The operator **puts the item on the left desk and walks out of view**: **CHECK DESK**, and the voice says "Moment! Please check the window desk before you go." |
| 3:05–3:25 | "She comes back, takes it. The room goes back to Leon." | The operator steps in, takes the item, leaves: "No change detected…", Leon's phone **Handed back to you**. |
| 3:25–3:45 | "Leon finishes early: one tap gives the rest back to everyone." | The operator stays out of view. Leon: **I'm leaving early · release**: green "Available now", or yellow if the next booking starts within 15 minutes. |
| 3:45–4:25 | **Board (05, 06).** "The board did all of this itself: its camera watched who is in the room and the desks, its microphone decoded the Sound Key and checked the signature, its screen showed the door card, its buttons confirm, and Wi-Fi connects it to the campus app. The phones can only ask; the board decides." | point at the presenter log: "these are the board's own decisions" |
| 4:25–5:00 | **Honest close.** "To be clear about what is simulated: the board is a XIAO ESP32-S3 in the Velxio simulator, running our real firmware. The camera is this laptop's webcam, and the phone's sound reaches the simulated microphone digitally. Our server runs on this laptop; no cloud. The code is in our repository. Thank you." | — |

The **1-minute board recording** is a separate deliverable. Record the same story beforehand (Win + Alt + R) and submit it. On stage, show it only if the live demo fails.

## If something goes wrong (stay calm, say it, keep going)
| Problem | Do | Say |
|---|---|---|
| Header says **DISCONNECTED** / phones say "Door disconnected" | wait 10 s (the helper reconnects); if not, Velxio → Run | "The simulator lost its network for a moment; the door never shows free while unsure." |
| "I'm here" isn't heard (the phone says "didn't hear it") | tap **I'm here** again; or operator app `/` → gear → "Door heard the last chime" (shows INJECTED) | "We hand the board the same code, labelled as injected. Same check." |
| No CHECK DESK after leaving the item | you were still in view, or no reference: step fully out of view and wait 5 s | "The door only checks once the room is empty." |
| Webcam picture bad | Velxio panel: **Picture: empty / person / umbrella**; Presenter: **Camera = prepared pictures** | "We switch to prepared room pictures; same board logic." |
| Velxio dead | play the 1-minute recording | "This is our recorded run on the same board." |
| The booking ran out (45 min) | Presenter: **Fresh demo day** again | — |

## Q&A, short answers
- **"Is it encrypted?"** "No. It's authenticated: a one-time code signed with a room key. A recording doesn't help, because each code works once and expires within a minute. You saw it check."
- **"Does the camera recognise people or objects?"** "No. It compares zones with an empty-room reference: 'someone is in the room' and 'this desk changed'. No faces, no names, and our firmware sends no images."
- **"Is this a real board?"** "A simulated XIAO ESP32-S3 in Velxio, which the organisers allow, running our real C firmware. We also wrote the rules for the Infineon E84, but no Live Lab slot was free before the deadline."
- **"What if the booker can't play sound?"** "'Check in without sound' works too, and it is marked as no presence proof."
- **"Why not just auto-cancel?"** "Then the booker loses the room. We lend the unused time and give it back with a notice."
- **"Privacy?"** "No names on the door, and only states and flags leave the board. A real deployment needs a data-protection assessment first."

## Tips
- **Rehearse the whole thing twice with a timer** on the presenting laptop. It's the only way to know the webcam framing and the timing.
- **Say what the judges should look at** ("watch the door card", "listen"), and pause for the voice.
- **Don't apologise for the simulator.** Say it once, clearly, at the end. The rubric scores both boards on the same scale.
- **Tie-breaks go to interaction quality:** show how little the students have to do, and how they always know what's happening.
- **Never say:** "encrypted", "proof of identity", "detects the umbrella", "real board" or "E84" for this demo, or any number you haven't measured.
