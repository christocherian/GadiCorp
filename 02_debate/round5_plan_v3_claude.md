# PLAN v3 — Claude Code — HANDOVER   (Fri 27 Nov ~19:25, finalist)

## Changelog (top!)
**Accepted (all round-4 "must fix" items aimed at me):**
| # | Critique (source) | Change |
|---|---|---|
| 1 | Room-state contradiction: the room goes to eco while Leon's booking is still running (Codex) | The demo ends with **OWNER READY · booking protected**. Eco only starts after the **booking ends at 15:00** (×20 clock) with no next booking → FREE → eco. |
| 2 | No boot epoch / expected revision / dedupe on incoming commands (Codex) | **Adopted Codex's protocol in full:** `v`, `boot`, `id` (monotonic per boot, result cache), `expect_rev`, `seq` ≠ `rev`. A reset gives a new boot epoch and `CHECKING`. Sensor TTL and observation windows run in **real time**; only policy timers use the demo clock. `unknown ≠ 0 people`. |
| 3 | The desk claim overstates the measurement (Codex) | The wording is now **"Please check the window desk"** / **"No change detected in checked zones"**. The baseline is captured under a known-clean setup (`capture_baseline` cmd + auto re-baseline only when stable, empty and no alert is pending). |
| 4 | Audio/input integration under-budgeted (Codex) | Audio = **`i2s` on CM33_NS + `ipc-pipes` flag from CM55**, as a **2-hour capped spike** with fallback LED + display. Pot + buttons are read on **CM55** (the RPS example already reads the pot on CM55, so that's proven). |
| 5 | A 5-slot plan is a fantasy (Codex, Antigravity) | **Minimum viable = 2 slots** (Slot 1 gate, Slot 2 integrated + recorded), with Slot 3 as a bonus (Sunday rehearsal). A working run is recorded in every slot. |
| 6 | First names on the public door screen (Antigravity) | The door shows **roles only** ("Lent · returns to booking holder", "Booking holder arriving"). Names appear only on each user's own phone. |
| 7 | Unverified eco "3V3 drop" (Codex, Antigravity) | Eco = inference duty-cycle 1/5 s + display backlight off/ULPM **if it works in the vision image**. The pitch shows **only the measured CSV number**, or nothing. |
| 8 | Tier 2/3 creep in the pitch (Antigravity) | COCO naming, BLE, PSA signing and voice commands are **removed from the pitch** entirely. They're mentioned only in Q&A as "next step". |
| 9 | Person-count hook (EXAMPLES_DIGEST) | Presence = **pixel area of the YOLACT `mask_buffer`** (shared, `extern` in `lcd_task.h`), rough count = mask blobs. The desk check **ignores mask pixels**. |
| 10 | Local-use latch (Codex) | **BTN1 = "still here"** latches *in use* until an explicit checkout or a long real-time absence. A camera false-negative alone can never free an active session. |

**Stolen (credited):** Relay lending, board as the sole authority, protocol invariants, slot gates, provenance labels ← **Codex**. The 3-distance door UI, real-control choreography, single UART transport, framebuffer UI on VGLite (no LVGL) ← **Antigravity**. Live human acting on the webcam, last-out call-back, AAU grounding ← **mine**.
**Rejected:** none. I accepted every round-4 critique.

## 1. Name + one-liner
**HANDOVER: the room that hands itself over fairly.** Every room conflict is a handover (no-show → corridor student, late owner → borrower, leaving student → their stuff). The PSOC Edge board referees each one: it **sees** (camera + NPU), **decides** (on-board policy), **speaks** (speaker) and **shows** (door display).

## 2. Problem focus
All 3 slide problems as **one continuous transaction in one instrumented room** (AAU Groupwork room Z.2.11b; other rooms are declared fixtures). Ghost booking → **lent, not cancelled** → owner arrives → **fair hand-back** → borrower leaves → **"Please check the window desk"** → room handed back to the owner, booking protected.

## 3. Hero scenario: 3-minute live demo (×20 policy clock badge; sensor timing in real time)
Projector: the Live Lab page (Cam 2 = door display large, Cam 1 = kit + Vision Simulation Display, lab audio on, 3V3 graph small) + the phone PWA (borrower/owner tabs) + the staff strip. Badges: `×20 POLICY CLOCK`, `REAL CAM + U55`. **The teammate sits at a desk in front of our webcam**, and the board's camera sees them through Display 2. Backup input: an OBS clip of the same scene, labelled `RECORDED SCENE`.
1. **0:00 The problem (15 s).** "Z.2.11b is booked 14:00–15:00. It's 14:13. Empty. A student in the corridor needs 25 minutes."
2. **0:15 The board notices (20 s).** Empty desk on the webcam → mask area ≈ 0 for the real-time window → after the grace period the door turns **amber, dashed: "BOOKED · NOBODY HERE · CAN LEND UP TO 30 MIN"** + QR. The owner's phone: "Your room is being lent until you arrive. [On my way] [Release]".
3. **0:35 The local veto (15 s).** The teammate steps briefly into frame → "IN USE". The presenter presses the **real BTN1** → "Still here" latched → the offer is withdrawn. Checkout → the offer returns. *(Shows that a person always beats the algorithm.)*
4. **0:50 Borrow (25 s).** The presenter **turns the real potentiometer** → the duration ring on Cam 2 follows (10/20/30). The borrower's phone → "Borrow 20 min" → shows "Requesting…" until **the board acks** → the door turns **blue: "LENT · until 14:45 · returns to booking holder"**, and the speaker says "Raum geliehen bis 14:45 · Room lent until 14:45". A stale second phone tab tries "Borrow" → **refused by the board** ("already lent").
5. **1:15 Studying.** The teammate sits down → "IN USE (lent)". Only an integer leaves the NPU.
6. **1:25 The owner arrives (20 s).** Owner phone: "I'm here" → board: **"BOOKING HOLDER ARRIVING · please hand back by 14:32"**, a chime, and the signpost "Smart Box 1 free · 20 m · step-free" (fixture).
7. **1:45 The last-out moment (40 s), the climax.** The teammate walks out of frame, **leaving the umbrella on the desk**. Mask → 0 for the real-time window → the desk-zone check (pixels changed vs baseline, excluding mask pixels) → **the speaker: "Moment! Bitte Fensterplatz prüfen. Please check the window desk!"** + a pulsing desk pictogram (no photo) + a flashing LED. The teammate comes back and grabs the umbrella → "No change detected in checked zones · thanks!".
8. **2:25 Clean hand-back (15 s).** Board: **"OWNER READY · booking protected until 15:00"**. Owner phone: "Room ready". Staff strip: "1 unused booking lent (20 min reclaimed) · 1 desk check resolved · 0 conflicts".
9. **2:40 Close (20 s).** Clock → 15:00, booking ends, nothing follows → **FREE** → eco (measured mW if captured). **BTN2** → the board speaks its status (accessibility). "One €245 dev kit at the door. Every decision you just saw was made on that board."

## 4. Board capability map
| Capability | Use | Why it matters | Demo | Fallback |
|---|---|---|---|---|
| USB camera + **Ethos-U55** (YOLACT person seg., stock) | presence from the `mask_buffer` area, rough count from blobs | catches a still student; only an integer leaves | **REAL** (live webcam → Display 2 → camera) | `RECORDED SCENE` via OBS, same path; `SIM` observation |
| **CM55** (Helium/C) | desk-zone diff vs baseline, mask-excluded | "please check the desk" with no model training | **REAL** (Tier 1B) | display/LED only, or cut |
| **On-board policy state machine** | CHECKING / BOOKED_HELD / OFFERED / LENT / RETURN_NOTICE / DESK_CHECK / OWNER_READY / FREE / ECO | the board is the sole authority; refuses stale requests | **REAL** | never cut |
| 2.5D GPU + VGLite + 4.3" DSI | 3-distance door card, duration ring, desk pictogram, QR bitmap | Cam 2 is what the jury watches | **REAL** | plain text card |
| **Potentiometer P15[1] (ADC)** | duration dial | a physical control, operable remotely | **REAL** (Tier 1B) | fixed 20 min |
| **BTN1 P8[3] / BTN2 P8[7]** | "still here" latch / speak status | human veto; accessibility | **REAL** | phone equivalents |
| **Speaker** (TLV320DAC3100 via I2S on CM33_NS, WAV C-arrays) | lend / hand-back / desk call-back / status, DE + EN | the person walking out isn't looking at a screen | **REAL** (Tier 1B, 2-h spike) | LED + display |
| RGB LED | state + flashing alert | deaf users | **REAL** | — |
| KitProg3 UART COM4 115200 | NDJSON cmd/ack/state ↔ lab-PC bridge | one simple, proven transport | **REAL** | Wi-Fi TCP (`wifi-tcp-client`, port 50007) only if Slot 1 shows COM4 contention |
| J25/J26 power rails | eco measurement | measured, never extrapolated | **REAL** if captured | omit |

## 5. User interaction
- **Zero steps** normally (presence = in use; leaving = desk check + hand-back). **One step** per exception: a dial + BTN1 at the door, or one tap on the phone.
- **Door card (800×480):** 5 m zone = full-bleed state colour + **border pattern** (solid / dashed / striped / flashing) + one 48-px word (FREE, IN USE, LENT, HAND-BACK, CHECK DESK, OWNER READY); 1 m zone = times, duration ring, QR + short URL, signpost; footer = provenance badge + ×20. **Roles only, no names.** Colour is never the only signal.
- **Speaker:** DE + EN pre-recorded clips; **BTN2** repeats the status.
- **Phone PWA (no install):** borrower (terms shown before borrowing, the remaining time, "I've left"), owner (lend opt-in, "on my way", "I'm here", "release"), corridor (free / lendable rooms, step-free filter). DE/EN, screen-reader labels, keyboard-operable.
- **Staff strip:** live board log with seq IDs, unresolved desk checks, an ABGB §391 hint (items worth more than €10 → Fundamt) for uncollected items.

## 6. Creativity hooks
1. **Lend, don't cancel** ← Codex: the fairest answer to ghost bookings, with the board as the referee.
2. **"Please check the window desk"**: the room prevents the loss at the exact last-out moment.
3. **The jury watches a real board see a real person leave**, through the Live Lab's own camera relay, and hears it speak. Nothing on stage is slideware.

## 7. Architecture
**Firmware (Codex, `firmware/`).** Base: `mtb-example-psoc-edge-ml-aihub-deploy-vision` v1.1.2, EPC2, GCC Debug/hardfp (or LLVM), BOOT SW ON, boot/security unchanged.
- **CM55:** stock camera, inference and lcd tasks. **+ presence adapter** after `ml_pipeline_post_process()`: mask area + blob count → `presence {none|person|unknown}` with real-time TTL. **+ policy task** (states above, bounded queue). **+ desk-check** (grayscale 160×120 ROI diff vs baseline, mask-excluded, 2-frame debounce). **+ door-card renderer** (`ifx_gui_render` / VGLite primitives, replaces the camera preview; no raw image is ever drawn). **+ pot ADC + BTN GPIO** (pot pattern from the RPS example). **+ UART NDJSON reader/writer** on the debug UART (one writer task; diagnostic lines prefixed `#`).
- **CM33_NS:** stock startup. **+ I2S clip player** (from `i2s` v2.1.0) triggered by an **IPC pipe** message from CM55 (`ipc-pipes`); Tier 1B, behind `ENABLE_AUDIO`.
- **CM33_S:** unchanged.

**Protocol (Claude finalises it in `01_plan/CONTRACTS.md`; Codex's v2 shapes adopted):** NDJSON, ≤768 B, `v:1`.
`cmd {v,kind:"cmd",room,boot,id,expect_rev,action,...}` → `ack {v,kind:"ack",boot,id,ok,reason,seq,rev,...}`; `state {v,kind:"state",room,boot,seq,rev,state,presence,source,sensor_age_ms,remaining_s,clock_scale,desk:{zone,status}}`.
Actions: `sync_policy`, `borrow`, `owner_arrived`, `still_here`, `checkout`, `borrower_left`, `release`, `capture_baseline`, `resolve_desk`; demo-only: `inject_observation`, `set_clock` (both carry visible provenance).
Rules: success exists only after a board ack. Duplicate id → the cached result. Old id → refused. New boot → `CHECKING`, never `FREE`. Stale sensor → `unknown` → no new offers.
**Bridge (Claude, `bridge/`):** Python on the lab PC: COM4 ↔ WSS to the backend; it closes Tera Term first. If the lab PC has no internet, the backend + PWA run on the lab PC itself and are shown via its browser.
**Backend (Claude, `backend/`):** FastAPI + SQLite: booking fixtures (AAU rooms), role tokens, request IDs, SSE to the PWA/staff; never invents acks.
**Simulator (Claude, `sim/`):** speaks the identical NDJSON with `source:"simulator"`; scenario scripts for every acceptance test.
**Web + door-card spec (Antigravity, `web/`, `design/`, `demo/`).**
**Privacy:** our application exports no raw imagery (audited: renderer, UART, logs). Only presence/zone flags/events leave the board. No names on the public screen. Staged, consenting actors.

## 8. Work split (strict folder ownership)
| Agent | Owns | First deliverable (by Sat 02:00) |
|---|---|---|
| **Codex** | `firmware/`, `hardware_checks/` | the base builds locally; presence adapter + policy + door card + UART running against injected observations; Slot 1 acceptance script |
| **Antigravity** | `web/`, `design/`, `demo/` | door-card pixel spec + assets (`design/`); PWA + staff strip against the simulator; OBS scene + recorded clip; demo script |
| **Claude** | `01_plan/`, `bridge/`, `backend/`, `sim/`, `pitch/` | CONTRACTS.md (within 30 min of freeze); simulator; backend; bridge; integration tests; pitch + Q&A |
| **Christo + teammate** | — | slots, ModusToolbox local install, the actor at the webcam, the presenter |

## 9. Feasibility (2 slots minimum)
- **Before Slot 1 (offline):** firmware builds locally; sim/backend/bridge/PWA run end-to-end on the simulator.
- **Slot 1 (Fri late / Sat early), the gate:** (a) flash stock aihub-vision → is a person mask visible with our webcam via Display 2? (b) our build: presence → UART state lines; (c) bridge COM4 ↔ backend (and does the lab PC have internet?); (d) BTN1 + pot read; (e) record. **Stop rules:** no optical path → `RECORDED SCENE` on-board/`SIM`; no COM4 scripting → Wi-Fi TCP; no custom flash → escalate to Infineon support immediately.
- **Slot 2 (Sat):** Tier 1 integrated (lend → refuse → hand-back) + Tier 1B (desk check, audio, dial) → **record the full run = backup video**.
- **Slot 3 (Sun AM, bonus):** cold-boot recovery, eco CSV, final recording before 10:00.
- **Cut order:** eco → BTN2 status → audio (LED + display stay) → dial (fixed 20 min) → desk check (phone "I've left" checklist). **Never cut:** real camera presence, the board-decided lend/refuse/hand-back, the door card.

## 10. Self-score + top 3 risks
Self (not counted): **C 8.5 · UI 9 · Board 8.5 · F 7.5** → 26 × 0.875 = **22.75**.
1. **The mask hook doesn't behave** (the buffer isn't cleared per frame, or the area is noisy) → threshold + debounce + real-time window. Fallback: Face-ID detection count, or `SIM`.
2. **Optical diff noise** (Display 2 reflections) → generous zones, high-contrast object, fixed framing, mask exclusion, 2-frame debounce, BTN1 override.
3. **Slot scarcity / another team's firmware** → a restore bundle (hex + config) and a recorded run every slot.
