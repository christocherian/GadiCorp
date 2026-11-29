# Start here (for the teammate presenting on Sunday)

**HANDOVER** is a door assistant for bookable study rooms:
- if nobody shows up, it lends the room instead of cancelling the booking;
- the booker checks in with a one-time sound (the Sound Key);
- the door calls the last person back if a desk changed;
- after a power cut, it recovers to the last confirmed state.

The demo board is a **simulated XIAO ESP32-S3 in Velxio**. There was no Infineon Live Lab slot before the deadline. It ran end to end on Sat 28 Nov.

**Read these two first:**
1. `docs/PRESENTATION.md`: the 5-minute presentation, with the pre-flight checklist, every click and every line.
2. `README.md`: what the project is, what runs where, and what is simulated.

Submission deadline: **Sun 29 Nov 10:00**.

---

## What you need on your laptop
- Windows 10/11, with Git, **Python 3.11 or 3.12** (python.org; tick "Add to PATH"), Chrome and internet.
- A free **Velxio** account (https://velxio.dev). Sign in in Chrome; anonymous users get only 3 compiles.
- No webcam and no microphone are needed: the demo feeds prepared room pictures and the chime file.

## One-time setup (about 10 minutes)
In PowerShell:
```powershell
git clone https://github.com/christocherian/GadiCorp.git hackathon
cd hackathon
python -m venv .venv
.\.venv\Scripts\python -m pip install -r backend\requirements.txt -r bridge\requirements.txt
$P = .\.venv\Scripts\python bridge\serial_bridge.py --new-topic-prefix
.\.venv\Scripts\python esp32_velxio\tools\make_velxio_bundle.py --topic-prefix $P
```
The last line writes `esp32_velxio\velxio_bundle\handover_xiao_velxio.zip`. Your private topic name is baked into it. Don't post it anywhere, and don't commit it (git ignores that folder).

## Every time you demo (about 8 minutes; the full checklist is in `docs/PRESENTATION.md`)
1. Start the laptop side. Two windows open: "HANDOVER backend" and "HANDOVER bridge".
   ```powershell
   powershell -ExecutionPolicy Bypass -File esp32_velxio\tools\start_demo_stack.ps1
   ```
2. In Chrome, open https://velxio.dev/editor/:
   1. Import the zip (the folder icon above the file list).
   2. Press F12 → Console and paste all of `esp32_velxio\tools\velxio_webcam_helpers.js`. If Chrome warns you, type `allow pasting`, press Enter and paste again. Click **Allow** when Chrome asks for the camera.
   3. In the small black panel, pick the backup pictures `esp32_velxio\demo_images\empty.png`, `person.png` and `umbrella.png`.
   4. Press **Compile** (about 2–3 min the first time), then **Run**, and turn the board's **Camera** and **Mic** buttons on. Keep the camera view **empty** for the first seconds.
   5. Click **Open the PRESENTER screen (linked)**.
3. On the **presenter screen** (your control screen, not the student app):
   1. **Fresh demo day**: the room is free now.
   2. With the desks empty and clean: **take the reference**.
   3. **Camera = live webcam**, or **prepared pictures** if you use the backup pictures.
   4. Check that **Door voice** says "on". Turn the laptop volume up.
   5. **Open Leon's phone** and **Open Mira's phone**: two phone-sized windows, one per student.
4. **Check:** the bridge window prints `HB …` lines about once a second. The phones' footer says "Door: XIAO ESP32-S3 in the Velxio simulator", and "someone inside" appears when you sit down.

**Screen layout:** Velxio's door screen, Leon's phone and Mira's phone side by side. Keep the presenter screen on your own laptop screen.

Practise the 5 minutes at least twice with a timer, and do one run at home tonight.

## The apps
- **`student.html` = a student's phone.** No settings, no switches: just the live room (green = available, amber = reserved, violet = free to borrow, red = in use, orange = wrap up / check the desk), my booking, today's slots and other rooms. One window per student: `?as=leon` (has a booking) and `?as=mira` (another student).
- **`presenter.html` = your control screen.** It holds the setup buttons, the five scenarios step by step, two "skip the 10-minute wait" buttons, a live log of what the board decided, and the **door voice**: it speaks the board's messages out loud.
- **`/` = the old operator app.** It has the extra tools: inject a chime, the demo inbox, the staff view.

**Checked live on Velxio, Sun 01:33–01:47:**
- **Scenario 1, on time:** book now → I'm here (Sound Key decoded and verified on the board) → "You're in".
- **Scenario 4, leaves early:** he leaves → "I'm leaving early · release" → Available now.
- **Scenario 2, no-show:** book → skip the grace → Free to borrow → Mira borrows → Leon arrives late → Mira: "wrap up within 5:00" → she leaves → "Handed back to you".
- **Scenarios 3 and 5** (walk-in → In use; a forgotten item → spoken desk warning) were checked at 01:05–01:12 with the same board logic.

**Demo booking length:** your new real-time schedule makes the demo booking 15 minutes long. That's too short for the "left early → release → green" ending; it worked with the old 14:00–15:00 booking. Make it about 1 hour, or end the demo at "handed back".

## Live webcam version (your laptop's built-in webcam)
Use `esp32_velxio\tools\velxio_webcam_helpers.js` **instead of** `velxio_page_helpers.js`. Paste only one helper per page.
- **What it does:** your webcam becomes the board's camera, cropped to the 4:3 picture the board expects. The panel shows a preview with the 3 desk zones drawn on it.
- **Backup:** the **Picture: empty / person / umbrella** buttons switch to the prepared pictures (pick the 3 PNGs first). **Webcam** switches back.
- **Camera prompt:** Chrome asks once for camera access. Click **Allow**.

**Set it up so it works:**
1. Put the laptop on a table and don't touch it. Use steady light, with no window behind you.
2. Frame it in the preview: the **desks fill the bottom band** (the orange boxes: window desk on the left, middle, door desk on the right). The person sits **above** that band.
3. Keep the view **empty** when you turn the board's Camera on: the first frames become the empty-room reference. If someone was in view, empty it and **hold BTN2 on the Velxio canvas for 3 s**.
4. In the app's director panel, **Capture baseline** with the desks empty and clean.
5. With the live webcam, **don't** press "Scene: recorded". The badge then honestly says LIVE CAM HEURISTIC. Press it only if you switch to the prepared pictures.
6. **Saying it:** "the door checks the window desk" / "please check the window desk". Never "it detects the umbrella". It only knows that the desk zone changed.

**Tested so far:** the fallback to the pictures, person detection through this helper, and the Sound Key link. **Not tested:** a real webcam, because Christo's laptop has none. Do one full rehearsal on your laptop before the presentation.

## If something goes wrong
| Problem | Fix |
|---|---|
| The bridge window says `no line from the board for 5 s` | Velxio isn't running, or the zip was built with another prefix. Press Run in Velxio. |
| The door stays grey "PRUEFE / CHECKING" | The camera is off. Check the scene PNGs are picked in the panel, then click Camera on the board. |
| "I'm here" doesn't change the door within 2 s | Use the director panel's **Door heard the last chime** (labelled INJECTED), and say so. |
| After a Velxio page reload, nothing works | Velxio forgets the project on reload. Import the zip and paste the helper again. |
| `start_demo_stack.ps1` says port 8000 is busy | Close the old "HANDOVER backend" window and run it again. |

## Rules
- Never commit `.env`, any `sk_room_key.h`, or the `velxio_bundle` folder.
- The public MQTT broker carries **demo data only**. Close both windows after the demo.
- Be honest on stage: say "a simulated ESP32-S3 in Velxio" and "prepared room pictures". The "Banned phrases" list at the end of `docs/PRESENTATION.md` says what never to claim.
