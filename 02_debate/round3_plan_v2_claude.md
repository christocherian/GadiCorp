# PLAN v2 — Claude Code   (Fri 27 Nov ~19:15)

## Changelog (top!)
**Critiques ACCEPTED → what changed**
- *"9-subsystem Frankenstein, feasibility 4.5–5"* (Codex, Antigravity) → **cut to ONE base firmware** (`ml-aihub-deploy-vision`) + 4 small additions. BLE, signing, dynamic power-domain gating and voice recognition become **Tier 2/3 stretch**, never on the critical path.
- *"'Never looks at people' is false; a person detector sees people"* (Codex, Antigravity) → the claim is now: **"Frames never leave the chip's SRAM. Only an integer leaves the board. The desk check runs only after the count reaches 0."** That's local processing and data minimisation, not a "proof".
- *"The power graph is not a privacy proof"* (Codex) → the power graph only shows **measured eco mode** (display off + inference duty-cycle down), with numbers from the CSV. No privacy or HVAC extrapolation.
- *"A scene diff can't name an umbrella"* (Codex) → the board says **"Something was left at the window desk"** (ROI diff = deterministic, honest). Naming the object (COCO class) is Tier 2, and only if a verified model fits.
- *"CAPSENSE/touch can't be operated remotely"* (Codex, Antigravity) → every demo input is **really remotely operable**: the **potentiometer = borrow-duration dial**, **BTN1 = confirm / "I'm still here"**, **BTN2 = speak status (accessibility)**, **webcam → Vision Simulation Display → real camera**, plus the phone page. CAPSENSE is described as the production wall-mount equivalent.
- *"Enclave signing isn't ready-made"* (Codex) → dropped from the core. Tier 3: PSA-crypto signature of the hand-back record, described as "authenticated with a device key", nothing more.
- *"Plan for 1-hour slots, not hardware hours"* (Codex) → the timeline is built around **slot acceptance tests**, with a restore bundle and a recorded run in every slot.
- *"Relay's borrower can get stuck; the owner must opt in"* (Codex self-critique) → loans are **short (15–45 min), owner-opted-in by default policy "lend if I'm >10 min late"**, and the return notice is 5 min. There's no forced eviction, and the board never shows "free" while presence is uncertain.

**Ideas STOLEN (credited)**
- **Room Relay**: lend, don't cancel; the **board is the sole authority**; it refuses stale/duplicate claims, and a reset boots to "needs checking", never "free" ← **Codex**
- Visible hardware-evidence choreography, distance-readable door UI, "corridor signpost" for busy rooms, €245 kit vs ~$1,800 commercial panel+sensor ← **Antigravity** (signpost originally Claude B)
- Real remote inputs (potentiometer dial, BTN1/BTN2) ← **Antigravity's review**
- Last-out call-back, AAU rooms, ABGB §391 lost-property flow ← **Claude** (mine, kept)

**Critiques REJECTED**
- "Drop lost items entirely to stay small" → rejected. The ROI diff reuses the same camera frames and costs ~3–5 h (Codex's own estimate), and it turns a one-act demo into a two-act climax.

## 1. Name + one-liner
**HANDOVER: the room that hands itself over fairly.**
Rooms don't fail because of bookings. They fail at *handovers*: a no-show to the student in the corridor, a late owner to the borrower, the leaving student to their forgotten stuff. **The PSOC Edge board referees every handover in the room: it sees, decides, speaks and shows.**

## 2. Problem focus
All three slide problems, but as **one continuous transaction in one room** (Smart Box 3, AAU library, barrier-free, 4 seats, a real MRBS room):
ghost booking → **lent** (not cancelled) → late owner arrives → **fair hand-back** → borrower leaves → **"Moment! something is still on the desk"** → room returned clean.
Why it wins: the default every team builds is *punitive auto-cancel + dashboard*. We show the **human resolution** of each conflict, decided on the board.

## 3. Hero scenario: live demo script (3 min, demo clock ×20 with a visible "×20" badge)
**Setup on the projector:** the Live Lab page. Big **Cam 2 = the board's 4.3" door display**, Cam 1 = kit + Vision Simulation Display, the board's **speaker audio** audible in the hall, the **3V3 power graph** in a corner. On the right, a phone mock (our PWA) + staff view. **Christo's teammate sits in front of our webcam at a desk with an umbrella. The board's real camera sees this through the Vision Simulation Display.**

1. **0:00 Problem (15 s).** "Smart Box 3 is booked 14:00–15:00 by Leon. It's 14:12. Nobody's there. Mira is standing in the corridor and needs a room for 30 minutes."
2. **0:15 The board notices (20 s).** Webcam shows the empty desk → **real NPU person count = 0** → after the grace period the door display turns **amber, dashed border**: "Booked by Leon · nobody here · **can lend 45 min**". Leon's phone gets: "You're 12 min late. Smart Box 3 is lent until you arrive. [I'm coming in 5] [Release]". *(Board decision, logged on the console with a seq ID.)*
3. **0:35 Mira borrows (25 s).** Mira (on the lab-side controls) **turns the real potentiometer** to "30 min" (the display ring follows live) and **presses BTN1**. The board *accepts* the loan (only the board can), says **"Raum geliehen bis 14:45 / Room lent until 14:45"** through the speaker, the display goes **blue: "Lent to Mira until 14:45 · returns to Leon"**, and the PWA flips. A second "borrow" from a stale phone tab is **refused live** ("already lent").
4. **1:00 Mira studies.** The teammate sits down at the webcam desk → count 1 → "In use". The camera only counts: one integer per second leaves the NPU, frames stay in SRAM.
5. **1:15 Leon arrives early (25 s).** Leon taps "I'm here" on his phone → the **board** starts a fair 5-minute hand-back: the display shows "Leon is here · please hand back by 14:27 · Smart Box 1 is free (20 m, step-free)" (corridor signpost), and the speaker gives a gentle chime + one sentence. Nobody gets kicked out instantly.
6. **1:40 The last-out moment (40 s), the climax.** The teammate stands up and walks out of the webcam frame, **leaving the umbrella on the desk**. Count 1 → 0. The board instantly runs the **desk-zone check** (ROI diff vs the empty baseline taken in step 2) → change in "window desk" zone → **the speaker calls: "Moment! Da liegt noch etwas am Fensterplatz. Something is still on the window desk!"**, the display shows a pictogram of the room with the desk pulsing (an icon, never a photo), and the LED flashes for deaf users. The teammate walks back into frame, grabs the umbrella → re-check → **"All clear, thanks!"**
7. **2:20 Clean hand-back (20 s).** Count 0, desk clean → the board hands the room back: "Welcome Leon · room checked & clean" on the display. Staff view: "1 ghost booking lent (33 min reclaimed) · 1 item saved before it was lost · 0 conflicts".
8. **2:40 Eco + proof (20 s).** No booking follows → eco mode: display dims, inference drops to 1/min → **the 3V3 rail graph visibly drops**, and we show the measured mW (CSV). **BTN2** → the board speaks the room status (accessibility). Close: "One €245 dev kit replaces a ~$1,800 panel+sensor. Everything you saw was decided on this board."

**Fallbacks:** if the live webcam acting fails, an OBS virtual-webcam clip of the same scene (a real AAU room video recorded by the teammate) goes through the same real camera/NPU path. If the phone link is down, the staff/PWA mirror runs on our laptop from the board's UART events.

## 4. Board capability map
| Capability | What we use it for | Why it matters | Demo | Fallback |
|---|---|---|---|---|
| USB camera + **Ethos-U55 NPU** (CM55) | person count, every ~1 s | catches the still student; on-chip = only an integer leaves | **REAL**, live webcam → Vision Sim Display → camera | OBS clip, same path |
| **CM55 Helium / CMSIS-DSP** | desk-zone ROI diff vs empty baseline | deterministic "something was left", no model training | **REAL** | none needed |
| **Room policy state machine on the board** | grace → lend → hand-back → last-out → clean; the sole authority | the website can't fake success; refuses stale claims | **REAL** | — |
| 2.5D GPU + 4.3" MIPI-DSI display | glanceable door UI (colour + border + icon + word), duration ring, pictogram, QR | Cam 2 is what the jury watches; readable from 5 m | **REAL** | simpler text renderer |
| **Speaker** (I2S) + pre-recorded DE/EN clips | lend confirmation, hand-back chime, **last-out call-back**, BTN2 status | the person walking out isn't looking at a screen; blind users | **REAL** (lab audio stream) | LED + display only |
| **Potentiometer (ADC)** | borrow-duration dial 15/30/45 | a real physical control, operable remotely | **REAL** | UART command |
| **USER BTN1 / BTN2 (GPIO)** | confirm / "still here"; speak status | real tactile input, remote | **REAL** | UART command |
| RGB LED | state + flashing alert for deaf users | redundant channel | **REAL** | — |
| Wi-Fi 6 (or COM4 UART) | events/commands ↔ lab-PC bridge ↔ backend/phone | phone ↔ room within ~1 s | **REAL** | UART bridge |
| Low-power modes / duty cycling | eco mode when idle | measured on the 3V3 graph | **REAL** measured | — |
| *Tier 2:* COCO object model on the U55 | name the item ("umbrella") | nicer call-back | only if verified | "something" |
| *Tier 3:* BLE scan · PSA-crypto signed hand-back record · voice commands ("Ok Infineon") | lab-phone "forgotten phone" · authenticated record · hands-free | extra board points | only after core passes | cut |

## 5. User interaction
- **Zero steps** in the normal case: walk in = occupied, walk out = checked + handed back.
- **One step** for any exception: dial + one button at the door, or one tap on the phone.
- **Door display:** 3 distance zones (5 m: colour + border style + one word, FREE / IN USE / LENT / HAND-BACK / ITEM LEFT; 1 m: times, owner initial only, ring, QR; accessibility: icon + text, never colour alone, high contrast).
- **Voice out:** every important event is spoken DE + EN; BTN2 repeats the status on demand.
- **Phone (no install, QR → PWA):** borrower: "borrow / return / I'm leaving"; owner: "I'm coming / I'm here / release"; corridor: "nearest free or lendable room, step-free filter". Screen-reader labels, big targets.
- **Staff view:** live room log (seq IDs from the board), lost-item note with the ABGB §391 hint (items worth more than €10 → Fundamt), reclaimed minutes.
- **Honesty UI:** a small "SIM" badge on any injected input. "Needs checking" (not "free") after a reset or stale data.

## 6. Creativity hooks (3)
1. **Lend, don't cancel** ← Codex: the room negotiates a fair hand-back instead of punishing.
2. **"Moment! Something is still on the desk."**: the room catches the loss *before* it happens, at the exact last-out moment.
3. **The jury watches a real board 'see' a real person leave**, via the Live Lab's own camera relay, and hears it speak. No slideware sensor.

## 7. Architecture
**Firmware (Codex owns `firmware/`).** Base = `mtb-example-psoc-edge-ml-aihub-deploy-vision` (EVAL EPC2, USB camera, U55 person model, display), unmodified boot/security projects.
- CM55: camera → person model → `count` (+ confidence) → **room policy task** → ROI diff (grayscale 160×120, 3 desk zones, baseline captured when the board has seen count 0 for N frames) → UI render → audio clip trigger.
- CM33_NS: ADC potentiometer, BTN1/2 GPIO, UART NDJSON I/O (+ Wi-Fi TCP client if it wins Slot 1) → IPC pipe to CM55 *(or all on CM55 if simpler; Codex decides)*.
- UART protocol (115200, NDJSON, one line per message): board→host `{"t":"evt","seq":17,"room":"SB3","type":"lent","until":"14:45","by":"mira","src":"real"}`; host→board `{"t":"cmd","id":"c42","type":"borrow","dur":30,"who":"mira"}` → board `{"t":"ack","id":"c42","ok":true,"seq":18}`. `sim` commands (`sim count 0`, `sim clock x20`) are marked `"src":"sim"`. **Final shapes go into `01_plan/CONTRACTS.md`.**
**Lab-PC bridge (Claude owns `bridge/`):** a Python script on the Live Lab PC reads COM4 (or a TCP socket from the board's Wi-Fi) ↔ WebSocket (WSS 443) to our backend. If the lab PC has no internet: the bridge runs backend + PWA locally on the lab PC (same code).
**Backend (Claude owns `backend/`):** FastAPI + SQLite: booking fixtures (AAU MRBS rooms), user roles (demo tokens), relays commands to the board, **never invents acks**, serves SSE to the PWA + staff view.
**Web (Antigravity owns `web/`):** PWA (borrower / owner / corridor), staff view, demo-director panel, plus the **door-display visual spec** (`design/`), which Codex implements on the board.
**Simulator (Claude owns `sim/`):** a host program that speaks the exact board NDJSON protocol, so web/backend/bridge are developed and tested with zero board time.
**Privacy:** no frame ever leaves SRAM; no image is shown; only counts/zone flags/events leave the board; no names on public screens; demo users are fictional.
**Cost/energy:** €245 kit per room; LLM-free; measured mW in eco mode.

## 8. Work split (strict folder ownership)
| Agent | Owns | Delivers |
|---|---|---|
| **Codex** | `firmware/` | base build, policy state machine, ROI diff, UI rendering per spec, audio clips, ADC/BTN, UART (+Wi-Fi), eco mode, slot acceptance scripts |
| **Antigravity** | `web/`, `design/`, `demo/` | PWA + staff view + director panel; door-UI pixel spec 800×480; OBS scene + recorded room clip; demo choreography; backup video |
| **Claude** | `01_plan/`, `bridge/`, `backend/`, `sim/`, `pitch/` | CONTRACTS.md (first, within 30 min of freeze), simulator, bridge, backend, integration tests, pitch + Q&A |
| **Christo + teammate** | — | Live Lab slots, ModusToolbox local install, record the room video, act in the demo, present |

## 9. Feasibility by Sun 11:00 (slot-based)
- **Slot 1 (Fri ~21:30):** flash an unmodified `ml-aihub-deploy-vision`; webcam → person detected on the display? COM4 read by a Python script? `wifi_connect` + TCP to the PC? Does the lab PC have internet? Note the power baseline. **Gate: if the webcam path fails → OBS clip; if COM4 can't be scripted → Wi-Fi TCP; if neither → stop and re-plan.**
- **Overnight:** firmware built LOCALLY (needs local ModusToolbox) against sim inputs; backend/bridge/sim/PWA against the simulator.
- **Slot 2 (Sat AM):** policy + display + UART end-to-end with the real count.
- **Slot 3 (Sat PM):** ROI diff + audio + pot/BTN; **record a full run**.
- **Slot 4 (Sat eve):** polish, eco measurement, rehearsal recording.
- **Slot 5 (Sun AM):** final rehearsal + **backup video before 10:00**.
- **Cut order:** Tier 3 → Tier 2 → audio (keep LED + display) → Wi-Fi (keep UART) → phone link (keep staff mirror). **Never cut:** the real camera count, the board-decided lend/hand-back, the last-out desk check.

## 10. Self-score + top risks
Self (not counted): **C 8.5 · UI 8.5 · Board 8.5 · F 7** → (25.5) × 0.85 = **21.7**.
Risks: (1) Webcam → Vision Sim Display → camera image quality is too poor for a reliable ROI diff → use a high-contrast object + a fixed desk framing + tuned thresholds, plus the OBS clip. (2) The audio path doesn't coexist with the vision example → LED + display call-back, audio as a separate small integration. (3) Scarce slots / another team holds the board → book every slot now, and record runs early.
