# HANDOVER: BLUEPRINT (final plan · architecture · build blueprint)
**Owner:** Claude. **Status: v1.2 DRAFT for the team review (Fri 27 Nov ~22:20). It includes the corrections from the external blueprint review (see §0).** This is the single document to read. It merges the 3-AI frozen plan v1.0 (`PLAN.md`), the contract (`CONTRACTS.md` v1.0.2 + §11) and the v1.1 amendment requested by Christo + his teammate (`V1_1_DELTA.md`). **Building is paused** until this blueprint is agreed. The board slot is **Sat 28 Nov, 10:00–11:00**.

---
## 0. v1.2 corrections (these supersede any conflicting text below; the normative rules are CONTRACTS §12)
1. **Sound Key = an authenticated acoustic check-in**, not encryption and not identity/presence *proof*. **Identity** comes from the booking account (only the logged-in booker's phone can fetch the chime). **Proximity** comes from the board (a valid, current, unused code was heard at the door). Sound can be relayed, and we say so.
2. **Validity ≤ 90 s** (windows w−1…w+1 of 30 s), single use. Replay → "already used". Older → "code expired". **5 failed attempts/min → 60-s cooldown.** Clock sync every 60 s; Sound Key is disabled if the clock is stale for more than 5 min. Playback = **2.44 s** (2 × 1.12 s + 0.2 s gap). **PDM mic 1** only. **The 33rd bit is a pad that must be 0.**
3. **Trust model:** the UART/lab-LAN link to the board is unauthenticated and physically local, so the trust boundary is the bridge host. The session nonce = freshness, not encryption. Email links: **GET shows a confirmation page, POST acts**, single-use, owner-scoped.
4. **Recovery:** restores the **last board-acked state the backend logged** (claimed, loan, hold, notice, last key window). The desk alert re-runs. Pending requests fail. **Changes in the last ≤ 1 s before a power cut can be lost.** The pitch says "recovers to the last confirmed state", not "no lost state".
5. **Room rules made explicit** (CONTRACTS §12.5):
   - no lending during grace (max 20 min with "on my way");
   - loans never cross the booking end;
   - the owner arriving shortens a loan to ≤ 5 min;
   - unknown/occupied at the end of a hand-back → amber "please resolve";
   - **GREEN only with fresh absence + a clear desk** (person → red, unknown → grey);
   - one email of each type per booking, and "Keep" stops further emails;
   - sync stale for more than 5 min → no new offers/loans.
6. **Buttons:** **BTN1 = "still here" everywhere** (never resolves the desk). **BTN2 = "desk checked" in CHECK DESK**, otherwise spoken status. An unleased hold is cleared by staff, the end of the booking, or 60 min of fresh absence with no booking (logged).
7. **Sensing claims scoped:** presence = *in the camera's monitored desk zone*. The desk check = *"something changed on the window desk, please check"*, never "forgotten". Inconclusive → no claim, never green.
8. **Privacy scoped:** **our project firmware exports no camera imagery over its message channel.** The stock Infineon example used only for the Slot-1 test shows the camera image on the board's screen. The Live Lab's own webcams/streams are operated by Infineon. Check-ins are linkable to a booker in the backend, so a data map + DPIA is needed before any deployment. The "Face-ID" fallback = **face detection count only, no identification**, test-only.
9. **Legal corrected:** Austrian found property: items clearly important to the owner (keys, documents) are reported regardless of value. A desk flag only becomes a found-property record after a **human confirms** it. Works council (ArbVG §96(1) Z3 / §96a): consent is needed if the system could monitor staff in ways that affect human dignity or process staff data; assess the actual placement.
10. **Claims qualified:**
    - **Cost:** a €245 evaluation kit for the prototype, compared with vendor list prices (Logitech Tap Scheduler ≈ $999–1,299 + Spot ≈ $499); a production BOM is not yet estimated.
    - **Power:** only measured Live Lab numbers.
    - **Utilisation:** "better use of existing rooms", not "fewer rooms".
    - **Readability:** colour + pattern readable across a corridor; words at ~2 m on a 4.3" panel. A production panel would be larger.
11. **One demo timeline:** Leon leaves at **14:30** → 10 policy-min vacancy → **14:40** email "release the remaining 20 min?". **The demo clock is ×20** for booking times, grace, vacancy, loans and notices. **Real time** for sensor windows, Sound Key windows and command timeouts.
12. **Runbook fixes:**
    - confirm the lab target (EPC2 per the Infineon example) before the slot;
    - **close Tera Term before starting the bridge** (one COM4 owner);
    - every log/video is tagged with the **firmware build ID** printed at boot;
    - the Slot-1 audio test proves **the signal path**, while **Sound Key GO** needs on-board decode + verify, including a replay and an expired rejection (Slot 2);
    - Slot 2 adds on-board gates for stale sensing, concurrent borrowing and reset recovery.
13. **Pixel format:** 16-bit 5-6-5 with red in the high bits (VGLite enum `VG_LITE_BGR565`; our header is named `*_rgb565.h`).
14. **Slots:** Slot 1 (Sat 28 Nov 10:00–11:00 CET) was **lost**: at 10:45 the board was reserved by another user, and our account had no reservation. Slots 2 and 3 are **not available**: the Live Lab is booked until Sun 09:30, and submission is Sun 10:00. The board code ran on the Velxio simulator instead (`hardware_checks/runs/velxio-live-2026-11-28.md`).

---
## 1. The product in one paragraph
**HANDOVER** is a door-side room host for shared study rooms, built on one Infineon **PSOC™ Edge E84** board per room. It **sees** whether people are in the room (camera + Ethos-U55 NPU, on-chip), **hears an authenticated check-in** from the booker's phone (Sound Key: a one-time acoustic code, decoded and HMAC-checked on the board), **decides** fairly (an on-board state machine), and **speaks and shows** the outcome (speaker + 4.3" door screen, colour-coded). The campus side handles bookings, phones and emails. **The board is the only authority:** phones and the server can only ask.

## 2. Problems → who suffers → what HANDOVER does
| # | Problem | Person | HANDOVER's answer |
|---|---|---|---|
| P1 | **Squatting.** I booked 14–15, I arrive, someone's inside, and I have to argue | the booker (Leon) | **Sound Key:** Leon's logged-in phone plays a one-time code that the door verifies (an authenticated acoustic check-in). The **room** politely announces the hand-back with a countdown, so Leon never confronts anyone |
| P2 | **Ghost booking.** It's booked but nobody comes | a student in the corridor (Mira) | Camera: nobody → **email** to the booker ("keep or cancel?") → no answer → **PURPLE "unclaimed"** → **lent** to Mira (not cancelled; the booker keeps priority) |
| P3 | **Left early.** The booker leaves at 14:40, so the room is wasted until 15:00 | other students | The camera notices the empty room → **desk check** → **email** "release the remaining 20 min?" → yes → **GREEN** |
| P4 | **Lost items** | whoever leaves something | At the moment the last person leaves: *"Moment! Please check the window desk!"* |
| P5 | **Finding a free room** | everyone | Door colours + phone page (no app): free / soon / occupied / unclaimed + signpost to a nearby free room |

## 3. The door colours (the teammate's scheme; always colour + border pattern + words, DE/EN)
| Colour | Word | Meaning |
|---|---|---|
| 🟢 GREEN | FREI · FREE | free, bookable |
| 🟡 YELLOW | BALD BELEGT · STARTING SOON | a booking starts within 15 min, or it started and we're waiting for the booker (grace) |
| 🔴 RED | BELEGT · OCCUPIED | the booker checked in (Sound Key), a person is present, or the room is lent (+ countdown during hand-back) |
| 🟣 PURPLE | NICHT ABGEHOLT · UNCLAIMED | booked, but the booker didn't show (or left early) and the room is empty, so it can be borrowed |
| ⚪ GREY | PRÜFE · CHECKING | just booted / no fresh sensor data (never "free") |
| 🟠 AMBER stripes | KLÄREN · PLEASE RESOLVE | an unclear hand-back, so a human decides |
| 🔶 CORAL pulse | TISCH PRÜFEN · CHECK DESK | something was left on a desk |

## 4. The scenarios, end to end
**S1, the booker shows up (empty room).** YELLOW → Leon taps "I'm here" → the chime → the board verifies → "Welcome" → RED (claimed).
**S1b, the booker shows up, someone is inside (squatter or borrower).** RED/PURPLE-lent → Leon's chime → verified → the speaker says *"The booking holder for 14:00 has arrived. Please wrap up within 5 minutes. Thank you!"* → a countdown on the screen → the occupant leaves → **desk check** → RED (Leon).
**S2, no-show (the teammate's spec).** 14:00, nobody and no chime → YELLOW + an **email** to the booker *"[I'm on my way +10 min] [Cancel booking]"* → cancel → **GREEN**. On my way → grace +10 min. No answer by 14:10 → **PURPLE** → Mira borrows (the knob sets the duration; a tap or a scan) → RED "lent · returns to the booking holder".
**S3, left early (the teammate's spec).** A claimed booking. Leon leaves at 14:30, and the room is empty for 10 policy-min → the desk check (call-back if needed) → at 14:40 an **email** *"Release the remaining 20 min? [Release] [Keep]"* → release → **GREEN** (only with fresh absence + a clear desk).
**S4, lost item.** Any last-out moment with a changed desk zone → the spoken call-back + coral screen + LED → the person comes back → "No change detected" (auto) → the previous colour.
**S5, fake attempts.** A replayed/recorded chime → *"code expired"* (time-limited, single-use). A second phone trying to borrow → *"already lent"*. A stale web page → refused.

## 5. Architecture
```
   ROOM DOOR  ─ Infineon PSOC Edge E84 (KIT_PSE84_EVAL) ─────────────────────────────────────────────
   │ USB camera ─► Ethos-U55 NPU: YOLACT person mask ─► "person: yes/no" (binary, on-chip, no image out) │
   │                        └─► desk-zone diff (ignores the person pixels) ─► "something left?"         │
   │ PDM mics  ─► Sound Key decoder (Goertzel, Helium) ─► HMAC-SHA256 verify ─► "real booker here?"     │
   │ BTN1 "still here" · BTN2 "speak status" · pot "duration"                                           │
   │ Cortex-M55: ROOM POLICY (state machine, the only authority) ─► VGLite door card (4.3", colours)    │
   │                                                           └─► speaker clips (DE/EN) · RGB LED      │
   │ Cortex-M33: secure boot (stock) · watchdog                                                         │
   └── UART COM4 NDJSON (or Wi-Fi TCP) ──────────────────────────────────────────────────────────────
              │  (in the Infineon Live Lab: the lab PC)
        BRIDGE (Python): session binding (fresh 128-bit nonce per boot), relays frames unchanged
              │  WebSocket (WSS)
        BACKEND (FastAPI): bookings · roles · ids/revisions · Sound Key codes + chime WAV · email
                           (demo inbox; real SMTP optional) · auto-restore after a reset · SSE live updates
              │  HTTPS + SSE (serves the web app at "/")
        PHONE WEB APP (no install): Booker "I'm here" (plays the chime) · Borrower · Corridor
                           (free rooms) · Staff · Judge drawer (live NPU numbers) · Demo inbox
```
**Why this split:** everything that must be trustworthy and real-time (sensing, verification, decisions, feedback at the door) runs **on the board**. Everything about *people and calendars* (bookings, emails, phones) runs on the campus server. That's the honest real-world split.

## 6. Firmware blueprint (Codex owns `firmware/`)
- **Base:** `mtb-example-psoc-edge-ml-aihub-deploy-vision` v1.1.2 (EVAL EPC2, GCC Debug or LLVM, BOOT SW ON). The boot/security projects are untouched.
- **CM55 tasks:**
  1. **camera + inference** (stock), keeping the stock YUYV conversion/semaphore path;
  2. **presence adapter**: reads `mask_buffer` after `ml_pipeline_post_process()` (stride/format from the struct, cache-safe; verified in the slot), binary presence + frame_id + real-time TTL;
  3. **desk check**: 3 zones, luma+edge diff vs a human-confirmed baseline, person pixels excluded, 2-frame debounce;
  4. **audio**: PDM-PCM 16 kHz from mic 1 → a ring buffer → the **Sound Key decoder** (portable C from `soundkey/`) → HMAC verify (hardware crypto via PSA if easy, portable SHA-256 otherwise); muted during own playback;
  5. **policy task** (a port of `sim/POLICY_SPEC.md`), the only state owner;
  6. **door card renderer** (VGLite/ifx_gui_render, Antigravity's assets);
  7. **audio out**: TLV320DAC3100 via I2S, a single I2C owner on CM55;
  8. **UART NDJSON** (one writer); BTN1/BTN2 IRQ; pot ADC;
  9. **watchdog** (Tier 2).
- **Fallbacks:** the mask hook fails → Face-ID detection count (labelled) → recorded frames on the board → injected observation (labelled). The audio path fails → the phone tap "I'm here" (labelled "no presence proof").

## 7. Sound Key (exact spec in CONTRACTS §11.4)
- The phone plays a **~1.1 s melody** (9 tones, 1.0–2.6 kHz, 80 ms notes, sent twice).
- It carries 32 bits: a 4-bit booking tag, a **20-bit one-time code** = `HMAC-SHA256(room key, "room|booking|30-s window")`, and a CRC-8.
- The board accepts the current window ±1 (≈90 s), **each code only once**. Older codes give "expired".
- The room key is shared only by the campus server and the board (a demo key from `.env`, never committed).
- **Why it matters:** identity *and* physical presence without face recognition, NFC or extra hardware, and the room handles the awkward conversation.
- **Honest limits:** sound can be relayed live by someone colluding at the door (mitigation in production: short windows + a camera presence cross-check). It's a demo-grade key system, not certified access control.

## 8. Campus side (Claude owns `bridge/` `backend/` `sim/` `soundkey/` `pitch/`; Antigravity owns `web/` `design/` `demo/`)
- **Already built + tested (v1.0 scope):** the simulator (reference policy, 49 tests), the backend (74 tests), the bridge (21 tests), and a full simulated hero run (17/17).
- **To add after this blueprint is agreed:** the v1.0.2 fixes, the Sound Key library (C + Python, test vectors), chime WAV serving, email + demo inbox + magic links, colour/claimed fields, auto-restore, and the web app hosted by the backend.

## 9. Board capability analysis (what the E84 EVAL can do, and what we use)
| Capability | Used? | For | Why it matters | Demo |
|---|---|---|---|---|
| **Ethos-U55 NPU + Cortex-M55** | ✅ core | person segmentation → presence | real AI, on-chip, milliwatts, no image leaves | real (the webcam via the lab's Vision Simulation Display) |
| **Helium DSP on CM55** | ✅ core | desk diff + **Sound Key decoding** | cheap maths where AI isn't needed | real |
| **USB camera** | ✅ core | room view | the only remote-usable vision input | real |
| **PDM mic 1** (the board has more mics; one is used) | ✅ 1B | **hearing the Sound Key** | identity without biometrics | real (the browser → lab speaker → mics path) |
| **Speaker + codec (I2S)** | ✅ core | the spoken hand-back, call-back, welcome | the person walking out isn't looking at a screen | real (heard via the lab mic) |
| **2.5D GPU + 4.3" MIPI-DSI display** | ✅ core | colour door card | Cam 2 shows it to the jury | real |
| **Crypto accelerator / PSA (Edge Protect)** | ✅ 1B | HMAC-SHA256 verify of the key | security is Infineon's core message | real, if the PSA API fits easily in the image; else portable C (stated honestly) |
| **Secure boot (Edge Protect Cat.4)** | ✅ stock | trusted firmware start | — | real (unchanged) |
| **BTN1 / BTN2 / potentiometer** | ✅ core / Tier 2 | "still here", spoken status, duration | real physical controls, remote-operable | real |
| **RGB LED** | ✅ core | state + alert flash | deaf / hard-of-hearing users | real |
| **UART (KitProg3) / Wi-Fi 6** | ✅ core | the link to the campus side | — | real |
| **Watchdog / low-power modes** | ✅ Tier 2 | crash recovery ("pull the plug"), eco | stability + Infineon's low-power story | real if built |
| **Power monitor (Live Lab)** | Tier 2 | measured eco mode | only measured claims | real if measured |
| Bluetooth LE | ❌ | — | no scanning example; the judges' phones are far from the lab | — |
| IMU / magnetometer | ❌ | — | the board is bolted in a rack, so no meaningful motion | — |
| CAPSENSE / touch | ❌ | — | can't be pressed remotely | — |
| Radar / RFID / NFC / CO₂ | ❌ not on this board | — | pitch line: "a product would add XENSIV radar for presence" | — |

**Extra features considered (ranked, if time allows after the core):**
1. **"Pull the plug" stability egg** (below).
2. **BTN2 spoken room status** for blind users (cheap).
3. **The jury borrow race**: judges scan the QR with their own phones and race to borrow. It needs lab-PC internet + a public URL. **Ask on Discord.**
4. **A measured eco beat** on the power graph.
5. **Knock → the room answers** (mics). Only if everything else is recorded.

## 10. Easter egg (decision: YES, as Tier 2, built only after the core + Sound Key are recorded on the board)
**"Pull the plug."** In Q&A, Christo clicks the Live Lab's real **Power Cycle**. The board reboots → safe CHECKING (grey) → the bridge re-binds with a fresh session nonce → the backend **restores the last confirmed state** (booking, loan, hold, notice) → the right colour returns (restore time: measured in Slot 2/3).
- It proves *stable*: watchdog, no stale command survives, recovery to the last confirmed state (changes in the last ≤ 1 s before the cut may be lost, and we say so).
- **Cost:** about 2.5 h total, plus 2 min of board time.
- If it isn't ready, the plan doesn't need it.

## 11. Security & privacy
- **Images:** our project firmware exports no camera imagery over its message channel and never shows it on the door card. The Slot-1 stock example *does* show the camera image (test only), and the Live Lab streams are Infineon's.
- **Identity:** no names on the door, no face recognition (no biometrics → GDPR Art. 9 not triggered; EU AI Act emotion ban irrelevant). The Sound Key gives possession-based identity.
- **Protocol:** board authority, a per-boot session nonce, request ids + revisions (no replay, no double booking), real-time sensor TTL (unknown ≠ empty), a human override button, timers never evict.
- **Email:** a demo inbox by default; real SMTP only with Christo's own credentials.

## 12. The 3-minute demo (v1.1)
1. **"Someone's in my room"** (60 s).
   - 14:00. The room is 🔴, lent to Mira.
   - Leon taps "I'm here" → **chime** → the board: *"The booking holder for 14:00 has arrived. Please wrap up within 5 minutes."* + countdown.
   - A replayed old chime → *"code expired"*.
2. **"The umbrella"** (50 s). Mira (the teammate on the webcam) leaves, forgetting the umbrella → *"Moment! Please check the window desk!"* → she comes back → *"No change detected"* → 🔴 Leon.
3. **"Left early"** (40 s). Leon leaves at 14:30 (demo clock ×20; the 10-min vacancy = 30 real s) → the desk is clear → the **demo inbox** shows *"Release the remaining 20 min?"* → [Release] → 🟢 FREE.
4. **Close** (30 s). The three criteria in one line each + *"Every decision you saw ran on the board: the camera and NPU, the microphones and crypto, the speaker and the screen."*
5. **Q&A egg:** pull the plug.

## 13. Build tiers (order is law)
- **Tier 1, core (`core.hex`, recorded first):** presence, policy, door card with colours, BTN1, UART, the desk-check auto-resolve + speaker clips.
- **Tier 1B:** the Sound Key (mics + decoder + verify), email flows (host-only), the pot dial.
- **Tier 2:** the "pull the plug" egg, BTN2 status, eco, the jury race (if there's internet).
- **Never:** radar/RFID/NFC claims, BLE, LVGL, voice commands, head counts, object names, CO₂ claims.

## 14. Tomorrow's board slot, Sat 10:00–11:00: the runbook
**Prepare before 10:00 (overnight/morning):**
- (a) ModusToolbox installed and a **local build** of the stock vision example plus Codex's *probe* firmware (it prints `mask_pct` + 3 desk-zone values + Sound Key tone energies as NDJSON on COM4).
- (b) The bridge `--probe` script on a USB-free upload bundle.
- (c) A 10× test-chime WAV, a staged desk + bright umbrella in front of the webcam, and OBS with locked exposure.
- (d) This runbook printed.

| Min | Who | Step | Pass criterion |
|---|---|---|---|
| 0–8 | Christo | log in → Plug In → wait for Ready → Tera Term COM4 115200, RESET, save the boot log; note EPC2/EPC4, BOOT SW, camera VID/PID | the boot log is captured |
| 8–20 | Christo + Codex | flash the **stock** `ml-aihub-deploy-vision` → webcam: empty desk / teammate sits / leaves (via the Vision Simulation Display) | the blue person mask appears/disappears on Cam 2; note the FPS |
| 20–35 | Christo + Codex | flash the **probe firmware** → repeat person/empty + the umbrella on/off | `mask_pct` toggles cleanly; the window-zone value changes with the umbrella; frame_id advances |
| 35–45 | Christo + Claude | **audio path:** play the test chime 10× into the Live Lab mic input; the probe prints the tone energies | ≥ 9/10 clean tone sequences → **audio path GO**. Sound Key GO needs on-board decode + verify in Slot 2 |
| 45–52 | Christo + Claude | **close Tera Term first** (one COM4 owner); on the lab PC: `python bridge\serial_bridge.py --probe <url>` and Invoke-WebRequest | internet yes/no → decides the jury race + the hosted backend |
| 52–58 | all | screen-record everything, download the power CSV once (idle vs inference), export logs | saved to `hardware_checks/slot1/` |
| 58–60 | Christo | unplug cleanly | — |
**Decision rules right after the slot:** the mask hook works → full plan. It fails → the Face-ID fallback or a labelled injection. Audio works → Sound Key is real. It fails → the phone-tap fallback + a host demo. Internet yes → the jury race + hosted backend. No → the local mode on the lab PC.

## 15. Timeline to the Sun 10:00 submission
| When | What |
|---|---|
| Fri 22:00 | blueprint agreed (Codex + Antigravity review) → building resumes |
| Fri night | Tier 1 firmware (built locally), the probe firmware, the Sound Key library + tests, the v1.1 host features, the web app; humans sleep by 01:30 |
| Sat 10:00 | Slot 1: **lost**. 10:48–11:30: the live run on Velxio instead |
| Sat 11–16 | integrate the Velxio results (no Slot 2 available) |
| Sat ~16–18 | (not available) **Slot 2:** flash `core.hex` → record Backup Video #1 → flash the 1B image (Sound Key) → record Backup Video #2 |
| Sat evening | rehearsals ×3, Q&A drill, Tier 2 if green |
| Sun, before 10:00 | final rehearsal + final recording on Velxio (no Slot 3 available) **before 10:00** |
| Sun 10:00 | submit (presentation time: to confirm) |

## 16. Who does what
- **Codex:** firmware + probe firmware + slot checklists.
- **Antigravity:** the door-card colours/assets, the web app (booker chime player, inbox, judge drawer), the demo media + choreography, the voice clips.
- **Claude:** blueprint/contracts, the Sound Key library, backend/bridge/sim, pitch + Q&A, slot co-pilot.
- **Christo:** slots (operator), Discord, registration, the presenter.
- **Teammate:** the webcam actor (Mira), the voice recordings, co-presenter.

## 17. Top risks → mitigations
1. **The mask hook doesn't work through the optical path** → test first in Slot 1; fallbacks.
2. **The audio path mangles the chime** → test in Slot 1; robust modulation; the tap fallback.
3. **Board time** → book Slot 2/3 now; record every success.
4. **ModusToolbox not installed** → finish tonight. Without it there's no local build, and Slot 1 is wasted on compiling.
5. **Demo complexity** → 3 beats only; everything else in Q&A.
6. **Lab-PC internet unknown** → ask on Discord; local mode as the fallback.

## 18. Open questions (ask on Discord tonight)
1. Does the Live Lab PC have internet access (for our bridge → a hosted backend)?
2. Presentation day: do we demo live through the Live Lab, and how do we get a board slot for the pitch?
3. Can we upload our own .hex/project files to the lab PC (the manual says files can be uploaded; confirm the size limits)?
