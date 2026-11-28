# ROUND 1 PROPOSAL — Claude Code   (written blind, Fri 27 Nov ~19:05)

How I made this: an internal debate of 12 Claude sub-agents. 2 researchers, 4 proposers with different angles (board maximalist, UX-first, contrarian, feasibility), and 4 judges scoring on the official rubric (Infineon AE, HCI prof, creativity juror, embedded red-team). Raw notes are in Claude's scratchpad. Facts are in `00_challenge_brief/BOARD_FACTS.md` + `DISCORD_INFO.md`.

## 0. THE DEFAULT ANSWER (what any AI would tell a random team)
"Use the camera/radar to detect occupancy, compare it with the booking, auto-release ghost bookings after 15 min, show a web dashboard of free/occupied tiles (exactly like the slide), maybe add a chatbot 'where's a free room?'."
→ It's the organizer's own slide, so maybe 60–80% of the ~15–30 teams will build some version of it. Creativity ~4/10. The board is used as a dumb sensor (Board ~5/10). The UI is a dashboard nobody standing at a door uses (UI ~5/10).

## 1. Research notes (key facts that shape everything)
- **Hardware is the KIT_PSE84_EVAL in the Infineon Live Lab** (https://infineon-live-lab.tenxerlabs.com/app/psoc-edge-e84). It has a 4.3" touch display, a 0.3 MP USB camera, 2 PDM + 2 analog mics + speaker, BMI270 IMU, BMM350 magnetometer, CAPSENSE (2 buttons + slider), RGB LED, Wi-Fi 6 + BLE 5.4, a Cortex-M55 + **Ethos-U55 NPU**, a Cortex-M33 + NNLite, a 2.5D GPU, and **Edge Protect Cat. 4 / TF-M / Secure Enclave**. **NO radar**. [C]
- **Only 2 boards for ALL teams, 1 h max per booking** [C, Discord]. Nobody touches the board. The Live Lab streams the board's display, a webcam, a lab phone ("Mobile App Display", BLE), the UART console, an **Interactive CLI**, a Python console, and **1V8/3V3 power-rail graphs**. There's also a browser ModusToolbox workspace where example files can be edited and programmed [C].
- Useful starting points [C]: `mtb-example-psoc-edge-ml-aihub-deploy-vision` / `ml-deepcraft-deploy-vision` (camera + NPU + display on EVAL), DEEPCRAFT Model Zoo `Yolov8nPersonDetection` with a ready E84 .hex, `gfx-lvgl-demo`, `wifi-mqtt-client`, `btstack-*` (BLE), `psa-crypto` / `tfm-attestation`, `switching-power-modes`, `voice-assistant-deploy` (licence-limited).
- Problem facts [C]: ghost bookings are 15–35% of booked time. AAU library rooms are booked via **MRBS** (Groupwork Z.3.04a/Z.2.11b, Smart Boxes 1–4, Smart Box 3 barrier-free). The most-lost items are bottles, keys, IDs, phones, **earbuds**, chargers, umbrellas. Austrian ABGB §391: items worth more than €10 go to the Fundamt. EU AI Act bans emotion recognition in education, so we do presence only.

## 2. My concepts (ranked)

### Concept A ⭐ — "LAST-OUT": the room that acts at the moment it changes state
**One-liner:** A door-side room host that notices the two moments that matter. A booking that **never became occupied** gets a fair, visible and audible countdown, a chip-signed release, and is handed to the next student's phone. A room that **just became empty** gets a "last-out sweep": *"Wait! Your umbrella is still at the window table."* Then the unused rest of the booking goes back to campus and the room powers down.

**Which problem:** all three on the slide (ghost booking + free room + lost item), with **one state machine and one sensing pipeline**. Most teams will do one problem.

**Hero scenario (AAU Groupwork room Z.2.11b, demo clock ×15 with an honest "×15" badge):**
1. 09:58. Empty room. The board stores an empty-room baseline (NPU person count = 0, plus a grayscale reference).
2. 10:00. Lena's MRBS booking starts, but nobody comes. Count stays 0. At 10:05 the panel goes **amber, dashed border** ("Booked, nobody here, frees in 5:00"). A countdown ring, a chime and a spoken DE/EN line play. Lena's phone gets "Keep it? [On my way +10] [Release]". Anyone in the room can stop it by tap, CAPSENSE swipe or voice.
3. 10:10. Nobody answers. The board **signs the release in the Secure Enclave** (`{room, booking, count=0, empty_since, seq}` ECDSA P-256) and publishes it. The backend verifies it and frees the MRBS slot.
4. Max (wheelchair user) has a free-room filter "step-free, now" on his phone (no app, QR/URL). Z.2.11b pops up, he taps **Claim 60 min**, and ~1 s later the real board in the lab flips to "Reserved for Max" and says it.
5. Max and 2 friends work (count 3; the camera only counts, it never looks at objects while people are in view).
6. They leave. Count 3→1→0. **Within ~1.5 s** the board compares the frame with the baseline (Helium diff + crop classifier). New object at the window table: "umbrella". **The speaker calls them back** ("Moment, da liegt noch etwas: ein Regenschirm am Fenstertisch"), a pictogram floor plan pulses (an icon, never a photo), and the LED flashes for deaf users.
7. Max grabs it, a re-check says all clear, and he gets "You left 50 min early, the room is free for others". A signed early-release follows, and the room goes into **eco mode, which the jury SEES live as a drop on the Live Lab power-rail graph**.

**Board capability map**
| Capability | Use | Why it matters | Demo |
|---|---|---|---|
| USB camera + **Ethos-U55** (YOLOv8n person) | count people | catches quiet students who sit still (PIR misses them); on-chip = frames never leave SRAM, only an integer does | real model, replayed real-room frames (the lab has no people) |
| **Cortex-M55 Helium** (CMSIS-DSP) | baseline diff, blob → table zone | finds "something was left" even for unknown objects; deterministic fallback | real |
| **Privacy gate in firmware** | object analysis runs only when count == 0 | "it looks at things, never at people". A camera becomes acceptable in a study room | real |
| **AIROC BLE scan** | lost *small electronics* (phone, earbuds) that still advertise after the room is empty | camera sees big things, radio hears small ones; earbuds are the #1 lost item | **REAL in the lab: the Live Lab's own phone is the "forgotten phone"** |
| Speaker + DE/EN prompts | countdown warnings, the call-back | the person walking out isn't looking at a screen | real (lab audio stream) |
| 2.5D GPU + 4.3" touch + LVGL | 3 glanceable states, countdown ring, pictogram room plan, QR | readable from 5 m, smooth, leaves CM55 free for ML | real (display livestream) |
| CAPSENSE slider/buttons | extend, "still here", repeat | tactile, glove/low-vision friendly | real or CLI-injected |
| **TF-M / PSA crypto / Secure Enclave** | signed release + signed found-item ledger | auto-cancelling someone's booking is a privilege, so only a genuine panel can do it. Forged release rejected live | real |
| Wi-Fi 6 + MQTT (or Live-Lab bridge) | room ↔ campus backend ↔ phones | the judge's phone tap flips the real board | real if the lab has internet |
| **CM33 + NNLite / low-power modes** | always-on duty cycle, CM55 wakes on change | energy saved is **measured on the lab power graph**, not claimed | real |

**User interaction:** zero steps in the normal case (walk in = check-in, walk out = release). One step for any exception. Every action works in every modality: glance, touch, CAPSENSE, voice (stretch), no-app phone page. Colour is never the only signal (icon + word + border style). DE/EN. Screen-reader-ready phone page. Porter/staff view: found items + route for the 02:00 sweep, and the §391 ABGB €10 rule (items over €10 export to fundamt.gv.at).

**Creativity hooks:** (1) **Prevention instead of lost-and-found**: the room calls you back while you're still in the doorway. (2) **"Looks at things, never at people"** plus **"camera for big things, radio for small things"**. (3) **The board as a trusted referee**: a chip-signed release, and a forgery rejected live on stage.

**Architecture sketch**
- Firmware (base = `ml-aihub-deploy-vision` or `ml-deepcraft-deploy-vision`, already camera + NPU + display on EVAL). CM55: capture/reel → NPU → state machine → LVGL. CM33_NS: Wi-Fi/MQTT, BLE scan, CAPSENSE, CLI. CM33_S: TF-M signing.
- **Simulated signals via the Live Lab Interactive CLI** (UART): `sim reel <name>`, `sim count <n>`, `sim intent keep`, `sim clock x15`. Same code path, honest "SIM" badge.
- Backend: Python FastAPI + MQTT broker + an MRBS mock seeded with the real AAU rooms + signature verification.
- Phone/web: a no-install PWA (QR on the panel): free-room finder, claim, "keep it?", lost-item page, staff view.
- **Fallback bridge if the lab board has no internet (GUESS, to verify):** a small userscript in the Live Lab page relays Console Output ↔ CLI ↔ our backend over WebSocket, so phones can still drive the remote board.
- **A host-side simulator of the whole board** (same JSON contracts) so 95% of development needs zero board time (2 boards, 1 h slots!).

**Feasibility by Sun 11:00:** The person-detect + display base exists, so that part is medium. The baseline diff is simple DSP. BLE scan is an existing example. Signing is an existing example. **Risks:** combining camera + NPU + LVGL + Wi-Fi + BLE in one image, licence limits on voice (so voice is cut to stretch), lab internet unknown, scarce board time. **Cut order:** voice → BLE → crop classifier (keep "new object at window table" from the diff alone) → signing.
**Self-score:** C 8 · UI 8 · Board 9 · Feasibility 5.
**Weaknesses (brutal):** a 0.3 MP camera can't see keys/IDs (BLE only covers electronics). Lighting changes cause false diffs. It's ambitious for ~30 h with 1 h board slots. The judges see the board only through a webcam/stream, so the "magic" is weaker than in person. Part of it resembles the default (auto-release).

### Concept B — "NO DEAD ENDS": the calm door panel that always points you somewhere
A door panel you never have to operate. It confirms check-in by presence, runs the fair ghost countdown (any input in any modality stops it), and when its room is busy it becomes a **signpost**: "Smart Box 3: free in ~4 min (ghost releasing), 20 m right, step-free". Ghost bookings become supply for the person standing in the corridor right now. The wake word picks the language ("Hey Room" → EN, "Hallo Raum" → DE).
Self-score: C 6 · UI 9 · Board 7.5 · Feasibility 6. Weakness: the closest to the default; its edge is interaction polish, which is hard to show in 3 min through a webcam.

### Concept C — "FAIR RELEASE / TRUSTED REFEREE": the panel that proves a room is empty
The simplest robust version. Person count on the NPU, a fair accessible countdown, a Secure-Enclave-signed release that the booking system can trust (live forgery rejection), the freed room handed to the next phone, and eco mode visible on the lab power graph. **The most feasible** (F ~7.5), but creativity ~5–6.

## 3. Wildcard
**"The Live Lab IS the campus."** Turn the remote-lab limitation into the story: the jury watches a real room host 300 km away over a webcam, and *their own phones* control it. Plus BLE "lost device" detection uses the **actual phone sitting in the Infineon lab**, so it's real hardware, no simulation. Bolder version: **the room holds a "lost & found receipt"**. When the item is found, the board prints a one-time claim code on screen, signed, so only the real owner (who booked) can claim it at the porter desk.

## 4. What I want to build and why
**Claude = lead/integrator:** the system contracts (MQTT topics, JSON, CLI sim commands), the **host-side board simulator** and the **Live-Lab bridge**, the backend + signature verification, keeping all parts consistent, pitch + Q&A + docs.
Suggested: **Codex = firmware** (ModusToolbox C on the 3-core layout, NPU pipeline, TF-M, BLE). **Antigravity = everything the user sees on the web and phone** (PWA, staff view, the LVGL door-screen visual design spec), browser testing against the Live Lab, and the demo video.
