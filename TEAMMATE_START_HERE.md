# Start here (for the teammate presenting on Sunday)

**HANDOVER** is a door assistant for bookable study rooms:
- if nobody shows up, it lends the room instead of cancelling the booking;
- the booker checks in with a one-time sound (the Sound Key);
- the door calls the last person back if a desk changed;
- after a power cut, it recovers to the last confirmed state.

The demo board is a **simulated XIAO ESP32-S3 in Velxio**. There was no Infineon Live Lab slot before the deadline. It ran end to end on Sat 28 Nov.

**Read these two first:**
1. `pitch/PITCH_VELXIO.md`: the 3-minute stage script, with the pre-flight checklist, every click and every line.
2. The top of `MORNING_REPORT.md`: what works, what doesn't, and why.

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

## Every time you demo (about 8 minutes; the full checklist is in `pitch/PITCH_VELXIO.md`)
1. Start the laptop side. Two windows open: "HANDOVER backend" and "HANDOVER bridge".
   ```powershell
   powershell -ExecutionPolicy Bypass -File esp32_velxio\tools\start_demo_stack.ps1
   ```
2. In Chrome, open https://velxio.dev/editor/:
   1. Import the zip (the folder icon above the file list).
   2. Press F12 → Console and paste all of `esp32_velxio\tools\velxio_page_helpers.js`. If Chrome warns you, type `allow pasting`, press Enter and paste again.
   3. In the small black panel, pick `esp32_velxio\demo_images\empty.png`, `person.png` and `umbrella.png`.
   4. Press **Compile** (about 2–3 min the first time), then **Run**, and turn the board's **Camera** and **Mic** buttons on.
   5. Click **Open the HANDOVER app (linked)**.
3. In the app tab, open the gear (director panel):
   1. Press **Scene: recorded**.
   2. Load scenario **hero**.
   3. **Capture baseline**.
   4. Wait for purple.
   5. Set the policy clock to ×1.
4. **Check:** the bridge window prints `HB …` lines about once a second, and the app shows **VELXIO SIM** and **REC SCENE HEURISTIC**.

Practise the 3 minutes at least twice with a timer, and do one run at home tonight.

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
- Be honest on stage: say "a simulated ESP32-S3 in Velxio" and "prepared room pictures". The "Banned phrases" list at the end of `pitch/PITCH_VELXIO.md` says what never to claim.
