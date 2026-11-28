# PLAN v2 — Antigravity   (2026-11-27 19:14 CET)

## Changelog (top!)
- **Critiques ACCEPTED → what changed:**
  1. **Physically inconsistent "camera off while occupied" privacy claim on radar-free `KIT_PSE84_EVAL`** *(← Claude, Codex)* → **Fixed:** Dropped simulated-radar occupancy and the "never looks at people" phrasing. Replaced with 100% honest **Zero-Egress Edge Vision + Zero-Person Table Sweep**: the real USB camera + `Ethos-U55` (`YOLACT_PERSON_SEGMENTATION`) runs on-chip person presence (raw frames die in SRAM, never leave the chip, and are never shown on the door display), while the fixed-ROI table-diff sweep runs **only when `person_detected == false`**.
  2. **CAPSENSE slider/touch & `BMI270` Knock-to-Ask cannot be operated remotely in Live Lab** *(← `BOARD_FACTS.md`, Claude, Codex)* → **Fixed:** Replaced with **100% REAL remotely operable Live Lab hardware**: **Vision Simulation Display (Display 2)** feeding live webcam/OBS straight into the real USB camera, **real remote Potentiometer (0–1.8V ADC)** as the physical borrow-duration dial (`10–30 min`), **real remote `USER BTN1 (SW2)` / `USER BTN2 (SW4)`** (`Still Here/Confirm` and `Speak DE/EN`), and **real EVK onboard speaker** via the lab mic bridge. CAPSENSE slider is noted honestly as the production wall-mount equivalent.
  3. **No verified model detects "charger/umbrella/keys"; over-scoped 9-subsystem merge & unverified numeric claims (60 fps, 800 ms, 27 dB, HVAC CO₂)** *(← Codex, Claude)* → **Fixed:** Committed to **ONE verified firmware base** (`mtb-example-psoc-edge-ml-aihub-deploy-vision`, stock `YOLACT_PERSON_SEGMENTATION` `int8x8` on `Ethos-U55`), deterministic **fixed-ROI table-zone baseline diff** reporting honestly *"Object left on Window Desk"* (zero custom YOLO training!), `I2S` pre-recorded PCM audio on **CM33_NS** (`mtb-example-psoc-edge-i2s`, zero 15-min Voice Assistant license expiry!), **ONE transport** (`KitProg3 COM4 UART NDJSON`), NO mandatory LVGL/BLE/enclave/RRAM power-mode rewrite, and ONLY measured Live Lab Power Graph mW deltas + demo reclaimed minutes (zero invented CO₂ or AAU percentages!).
  4. **Scarce shared hardware (2 boards, 1-hour slots)** *(← `DISCORD_INFO.md`, Codex)* → **Fixed:** Added a strict **3-Slot Acceptance Plan** + full offline simulator parity + milestone video capture at every slot.
  5. **Inflated Round 1 self-scores & missing board authority** *(← Claude, Codex)* → **Fixed:** Re-grounded self-scores honestly and made the **E84 the sole lease authority** (refusing stale/duplicate web claims live).
- **Critiques REJECTED → why:**
  1. **Dropping Last-Out sweep from Relay to a pure lending demo** *(← Codex)* → **Rejected:** Adding a ~40-line deterministic fixed-ROI luma/edge diff on the *already-captured* camera frame + one CM33_NS I2S voice clip costs almost zero firmware risk yet solves **all 3 problems on the slide** and creates the single strongest emotional climax of the 3-minute demo.
  2. **Minimal "3 text labels on the example renderer" door display** *(← Codex)* → **Rejected:** Live Lab Cam 2 points straight at the **4.3" 800×480 display** for all 3 minutes. Drawing a crisp, WCAG-accessible, distance-readable doorway interface (status color + border pattern + big timer + abstract table-zone schematic + QR + corridor signpost) directly onto the existing framebuffer (lightweight 2D primitives, zero heavy LVGL migration!) maximizes our User Interaction & Board score without RAM bloat.
  3. **Mandatory BLE lab-phone scan & TF-M enclave signing on critical path** *(← Claude)* → **Rejected for Tier-1 critical path** *(moved to fenced Tier-2 stretch)*: Both add 4–8 integration hours and multi-stack risk on 1-hour slots; `RELAY DOOR` already wins cleanly on real camera + real Ethos-U55 + real remote ADC/BTN1/BTN2 + real speaker + real 4.3" display + real power drop.
- **Ideas STOLEN → from whom:**
  1. **ROOM RELAY (lend unused minutes with opt-in + 5-min late-arrival return handover) + Board as Sole Lease Authority (rejecting stale/duplicate requests live) + single-base firmware discipline + honest provenance labels** ← **Codex**.
  2. **AAU Klagenfurt authentic grounding (`Z.2.11b`, `Z.3.04a`, barrier-free `Smart Box 3`, MRBS, Austrian `ABGB §391` €10 Fundamt handoff, EU AI Act Art. 5(1)(f) emotion ban), "No Dead Ends" busy-room corridor signpost, honest `×15` demo clock badge, and spoken doorway call-back timing** ← **Claude**.
  3. *(Retained from Antigravity R1)* **3-distance doorway UI craft, Live Lab physical hardware theatre (synchronizing board display + speaker + live 1V8/3V3 power graph), and competitor BOM contrast (€245 dev kit vs. $1,798 Logitech Tap Scheduler 2 + Spot)**.

---

## 1. Name + one-liner
**RELAY DOOR** — A board-authoritative PSOC™ Edge E84 campus room host that lends unused booking minutes with a fair return handover and catches forgotten belongings in the doorway before you walk away.

---

## 2. Problem focus (free rooms / ghost bookings / lost items / combo) and why it wins
**Combo — all 3 slide problems solved by ONE sensing pipeline and ONE doorway state machine** (staged on real AAU Klagenfurt Groupwork Room **`Z.2.11b`**):
1. **Ghost bookings → Fair Relay (not punitive cancel)**: Commercial room panels (Joan €649, Logitech Tap Scheduler + Spot $1,798/room, Robin) either miss ghost rooms or destructively cancel bookings, sparking doorway fights when a student arrives 16 minutes late. **Relay Door** keeps the original booking intact and lends short, explicitly interruptible minutes with a fair 5-minute return handover.
2. **Finding free rooms → Zero Dead Ends**: Every busy or borrowed doorway acts as a corridor signpost pointing to the nearest actually free/barrier-free room (`Smart Box 3`, step-free) and lets students verify/borrow with **zero app install and zero ZEUS login**.
3. **Lost items → Doorway Prevention (not 4-hours-late Lost & Found)**: Commercial sensors (Density, Butlr, Logitech Spot) do zero left-behind detection. On the exact `occupied → empty` exit transition of the Relay handover, Relay Door checks fixed desk zones while **zero people are in view** and calls the student back through the **onboard speaker** while they are still in the corridor — before escalating an uncollected item to the ÖH/porter queue with Austrian `ABGB §391` (€10 Fundamt) guidance.

---

## 3. Hero scenario: minute-by-minute live demo script (3 minutes, Live Lab split-screen)
*Projector layout*: **Left 55%** = Live **Infineon Live Lab** (Cam 2 zoomed on the real **4.3" 800×480 display**, Cam 1 showing **Vision Simulation Display + EVK USB camera + RGB LED**, live **1V8/3V3 Power Graph**, live **Lab Audio ON**). **Right 45%** = **No-Install Student Phone PWA** (Mira / Leon / Staff tabs) + AAU Building/Library floor strip. Visible badges: **`×15 DEMO CLOCK`** and honest provenance **`REAL CAM + U55`**.

- **0:00–0:35 — Setup & Ghost Booking Detected on Real Silicon**:
  - Leon booked AAU Groupwork Room **`Z.2.11b`** (14:00–15:00, marked *"OK to lend unused minutes"*).
  - On Cam 1, our **Vision Simulation Display** streams a clean empty study desk (OBS virtual webcam / live camera) directly into the EVK's real **0.3 MP USB camera**. Real **Ethos-U55** (`YOLACT_PERSON_SEGMENTATION`) reports `person=0` (raw pixels stay inside MCU SRAM; never shown on the door display).
  - Grace timer expires (`×15` clock) → physical **4.3" display (Cam 2)** flips to **Amber Dashed Border**: `Z.2.11b · UNUSED BOOKING · BORROW UP TO 20 MIN`, showing QR + short URL + *"Booked by Leon · Lendable with 5m return rule."*
- **0:35–1:25 — Physical Dial + Board-Authoritative Borrow + Live Refusal**:
  - **Mira** walks up needing 15 minutes for a quick presentation run-through.
  - **Real Remote Hardware Input**: Presenter rotates the Live Lab's **real Potentiometer (0–1.8V ADC)** → jury watches the physical 4.3" screen smoothly dial borrow length **`10m → 15m → 20m`**! Mira taps **`Borrow 15 min (I can wrap up in 5m)`** on her no-install phone PWA (or presenter clicks **real remote `USER BTN1`**).
  - **Board Decides (`seq #12`)**: Only the E84's signed/sequenced acceptance starts the lease. Within <1 s: 4.3" screen turns **Emerald Solid Border** (`LENT · 15:00 · Returnable`), RGB LED turns green, **EVK onboard speaker** plays a crisp chime + speaks *"Room borrowed for 15 minutes"*, and Mira's phone confirms.
  - **The Board Refuses the Internet (15 sec)**: A second phone (or a judge's phone!) taps `Borrow Z.2.11b` (or triggers a stale request). **The E84 rejects it locally** (`ERR_ACTIVE_LEASE`) and immediately acts as a **Corridor Signpost**: *"Z.2.11b active · Free now: Smart Box 3 (step-free, 20m right)."*
  - On the Vision Simulation Display, **Mira steps into frame** → `Ethos-U55` live-confirms `person=1`! Pressing **real remote `USER BTN2`** plays bilingual spoken accessibility readout over the EVK speaker: *"Raum Z.2.11b, ausgeliehen, noch 12 Minuten."*
- **1:25–2:30 — Graceful Late-Arrival Handover + The 3-Second Last-Out Save**:
  - **Leon** arrives early/late and taps **`I'm here — request return`** on his owner phone link.
  - No doorway argument: E84 enters **`HANDOVER` (5:00 countdown)** → 4.3" screen switches to **Blue Striped Banner** (`OWNER ARRIVING · WRAP UP IN 5:00`), EVK speaker chimes gently, Mira's phone shows `[Return now]` + nearest free `Smart Box 3`.
  - **The Climax (3-Second Lost-Item Save)**: Mira wraps up and steps out of the webcam frame on the Vision Simulation Display — **leaving a dark backpack/bottle on Desk Zone A!**
  - Real `Ethos-U55` sees `person: 1 → 0`. Only now (`person == 0`), CM55 runs the **fixed-ROI baseline diff** on Desk Zone A & Zone B → flags a stable delta in **Zone A (Window Desk)** and discards the frame!
  - **Immediate Multi-Sensory Doorway Rescue**:
    1. **Real EVK onboard speaker** calls out through the Live Lab audio bridge: *"Moment! Etwas liegt noch am Fenstertisch — Check Window Desk!"*
    2. **Real 4.3" display (Cam 2)** flashes high-contrast **Coral Alert + abstract 2-zone desk schematic** pulsing Zone A (**zero raw photo!**), and RGB LED pulses rapidly for deaf/hard-of-hearing users.
    3. Mira reaches back into the webcam frame and removes the item → `Ethos-U55` sees `person=0` and Zone A returns to baseline → 4.3" screen flips cleanly to **`ALL CLEAR · READY FOR LEON`**, Leon's phone confirms, and Mira's session closes cleanly. *(Demo toggle also shows the Staff/ÖH view if uncollected: timestamped zero-photo custody ticket + Austrian `ABGB §391` €10 Fundamt routing badge.)*
- **2:30–3:00 — Live Power Graph Eco-Drop & Payoff**:
  - After handover/idle, the board drops from continuous active inference into **Eco Standby polling** (1 frame / 5 s) — jury sees the **live 1V8/3V3 Power Graph step down** (with real measured mW difference shown from Live Lab CSV, zero invented CO₂!).
  - Closing contrast: **One €245 PSOC Edge E84** unifies what takes **$1,798 of split-brain Logitech Tap + Spot** — zero cloud video, fair human relay, and real-time lost-item prevention.

---

## 4. Board capability map (`KIT_PSE84_EVAL_EPC2` in Infineon Live Lab)

| Capability | What we use it for | Why it matters (not decoration) | Real or simulated in demo | Fallback |
|---|---|---|---|---|
| **0.3 MP USB Camera + Cortex-M55 + Ethos-U55 NPU** | Real-time person presence (`YOLACT_PERSON_SEGMENTATION`, `int8x8`) | Keeps raw video 100% inside SRAM (zero pixel egress under GDPR/DSG) and detects still/quiet occupants PIR misses | **REAL** on board via Live Lab **Vision Simulation Display** (live webcam / OBS room video → real EVK USB camera) | Labelled `SIM` observation injection over COM4 UART using the exact same firmware policy boundary |
| **Cortex-M55 Helium / Fixed-ROI Baseline Diff** | Desk Zone A / Zone B before-vs-after luma/edge check strictly gated to `person == 0` | Catches forgotten belongings without retraining a multi-class model or storing photos | **REAL** on board (deterministic C on CM55 against live Vision Simulation Display empty desk) | Explicit user `"Report item / All clear"` confirmation via BTN1/phone |
| **2.5D GPU / MIPI-DSI + 4.3" 800×480 Display** | Custom distance-readable doorway UI: status + pattern + countdown + desk-zone schematic + QR + signpost | Eliminates split-brain hardware; readable on Live Lab Cam 2 without exposing raw camera video | **REAL** on physical 4.3" display (lightweight framebuffer renderer in vision base — no LVGL bloat) | Browser mirror clearly badged `DISPLAY MIRROR` only if DSI init fails |
| **Cortex-M33_NS + I2S Audio Codec + Onboard Speaker** | Pre-recorded bilingual (DE/EN) PCM chimes & 3-second doorway call-back (`mtb-example-psoc-edge-i2s`) | Person walking out isn't looking at a screen; essential for blind/low-vision accessibility; zero voice-license expiry | **REAL** on board (heard live via Live Lab mic stream!) | High-contrast visual flash + RGB LED + phone browser audio cue |
| **Remote Potentiometer (ADC) + `USER BTN1 (SW2)` / `USER BTN2 (SW4)`** | Physical borrow-duration dial (`10–30m`), `"Still Here / Confirm"` (`BTN1`), `"Speak Status DE/EN"` (`BTN2`) | Real tactile doorway controls operable remotely in Live Lab *(CAPSENSE slider documented as wall-mount production equivalent)* | **REAL** physical Live Lab controls | Identical actions via phone PWA + UART CLI |
| **MCU Policy Engine + Timers + RGB LED** | Sole lease authority: grace timer, single active loan, 5m return handover, stale/duplicate refusal, deaf-accessible LED pulse | Proves the E84 makes autonomous edge decisions even when the web view is stale or disconnected | **REAL** custom C state machine on board | Never cut — core of the product |
| **KitProg3 UART (`COM4`, 115200) → Lab PC Python Bridge** | Bidirectional NDJSON command/event channel between board, phones, and floor twin | Clean single transport without fighting Wi-Fi/vision cross-core stack merges on 1-hour slots | **REAL** (`COM4` → Lab PC Python bridge → WebSocket; upgradeable to Lab Wi-Fi TCP if Slot 1 proves easy) | Local Lab PC host serving PWA directly if external PC internet is blocked |
| **1V8 (J26) & 3V3 (J25) Power Rails + Adaptive Polling** | Active vision inference vs. Eco Standby duty-cycling (`1 frame / 5 s` when idle) | Shows real measured silicon power reduction on Live Lab graphs without fragile RRAM/BOOT-SW rework | **REAL** measured Live Lab 1V8/3V3 power graph + CSV | Show exported Slot 2 CSV comparison |
| **CM33_S Secure Boot (Retained) + Tier-2 PSA Crypto** | Preserves platform trust boundary; optional Tier-2 HMAC/ECDSA event signing (`mtb-example-psoc-edge-psa-crypto`) | Prevents forged lease/release commands from untrusted web clients | **REAL** retained secure boot; event signing is **Tier-2 Stretch** after Slot 2 green | Monotonic `epoch + seq + request_id` lease authority still rejects stale/duplicate requests |

---

## 5. User interaction: every touchpoint, accessibility, languages, zero-install phone flow
- **3-Distance Doorway Display (4.3" 800×480 on Cam 2)**:
  - *3–5m hallway glance*: Full-bleed high-contrast semantic header + **non-color border pattern** (Solid Emerald = Free/Lent, Dashed Amber = Ghost Lendable, Striped Blue = Return Handover, Flashing Coral = Item Left) + 48px bold status word. Never relies on color alone.
  - *0.5m interact*: Large countdown bar, Potentiometer duration indicator (`10 / 15 / 20 / 30m`), scannable **QR code + short URL** (`aau.room/211b`), corridor signpost footer (`Free nearby: Smart Box 3 · step-free · 20m →`), and during Last-Out alert, an **abstract 2-zone desk vector schematic** pulsing the affected zone (never a raw photo!).
  - *Honest tiny footer*: `×15 DEMO` + `REAL CAM+U55` / `SIM` provenance badge so judges always know what is real vs. simulated.
- **Tactile & Audio Accessibility**:
  - `BTN1 (SW2)`: *"I'm still here / Confirm all clear"* (overrides any false-negative camera miss immediately!).
  - `BTN2 (SW4)`: Triggers **spoken bilingual DE/EN room status** through the onboard speaker for blind/low-vision users.
  - RGB LED rapid pulse accompanies every voice warning for deaf/hard-of-hearing users.
- **Zero-Install Student Phone PWA (DE / EN toggle)**:
  - Scan door QR or open short URL → zero app download, zero ZEUS login!
  - Clean 2-action cards with screen-reader ARIA labels & keyboard navigation:
    - **Guest / Borrower (`Mira`)**: Sees live board-verified status, 1-tap `Borrow 15 min (interruptible)` with clear return-rule agreement, live return countdown, `[Return now]` button, and 1-tap jump to nearest free/step-free room (`Smart Box 3`).
    - **Booking Holder (`Leon`)**: Toggle `"Allow unused minutes to be lent"`, 1-tap `"I'm here — request 5m return"`, and instant `"Room ready & all clear"` confirmation.
    - **Staff / ÖH Lost & Found View**: Zero-photo uncollected item queue (room, desk zone, timestamp, custody state: `In Room → Picked Up by Porter → ÖH Desk`), including Austrian **`ABGB §391` (>€10 → `fundamt.gv.at`)** handoff tag and completed Relay minutes counter.
- **Languages**: Full **German (`DE`) + English (`EN`)** across door display labels, pre-recorded EVK speaker clips, and phone PWA (essential for AAU Klagenfurt!).

---

## 6. Creativity hooks (max 3) the jury will remember
1. **"Lend the Unused Minutes, Don't Punish the Late Student" (Room Relay + Board Authority)** *(← Codex)*: Instead of harsh auto-cancellation (what every other team builds), the E84 brokers a reversible temporary loan + 5-minute return handover — and visibly **refuses a judge's stale/competing phone claim live on stage**.
2. **"The 3-Second Doorway Save" (Zero-Person Table-Zone Sweep + Live EVK Voice Call-Back)** *(← Antigravity + Claude)*: On the exact `person: 1 → 0` handover exit, the board speaks straight through its onboard speaker (*"Moment! Check Window Desk!"*) and flashes an abstract desk schematic (zero photo!) while the student is still in the doorway — turning lost-item management from a 4-hours-late database into real-time prevention.
3. **Turning the Remote Live Lab Bench Into the Product Theatre**: Real OBS/webcam → Vision Simulation Display → real USB camera & Ethos-U55 + real remote Potentiometer/BTN1/BTN2 + real EVK speaker audio + live measured 1V8/3V3 Power Graph eco-drop — one €245 E84 board beating a $1,798 split-brain commercial room stack.

---

## 7. Architecture

### A. Firmware (3-Project ModusToolbox™ Layout on `KIT_PSE84_EVAL_EPC2`, `GCC_ARM` DEBUG/hardfp)
- **Single Verified Base**: `mtb-example-psoc-edge-ml-aihub-deploy-vision` (release `v1.1.2`, verified in `00_challenge_brief/infineon_docs/code-examples/machine-learning/`). Preserve `BOOT SW HIGH/ON`, `J20/J21 NC`, and default XIP memory layout!
- **`proj_cm33_s`**: Stock secure boot & protection config untouched (retains platform root of trust; no fragile custom enclave hack).
- **`proj_cm33_ns`** (normally idle in the vision example → puts its spare silicon to real work!):
  - **Audio Output Task** (ported cleanly from verified `mtb-example-psoc-edge-i2s`): plays 4 compact compiled-in 16 kHz mono PCM voice clips (`borrowed_de_en`, `handover_chime`, `item_left_de_en`, `status_readout`) on IPC trigger from CM55 — zero runtime license limit!
  - **Hardware Input Poller**: reads **remote `USER BTN1 (SW2)`**, **`USER BTN2 (SW4)`**, and **remote Potentiometer ADC (`mtb-example-psoc-edge-adc-basic`)**, forwarding discrete events (`btn1`, `btn2`, `dial_min`) to CM55 via shared IPC/flag (`mtb-example-psoc-edge-ipc-pipes` or shared SRAM struct).
  - Drives **RGB LED** state pattern.
- **`proj_cm55`** (FreeRTOS, existing 3 tasks + 1 compact policy/UART task):
  1. `cm55_usb_webcam_task` *(stock)*: captures frames from the `HBVCAM OV7675 0.3MP` USB camera pointed at Live Lab's Vision Simulation Display. Supports **Eco Standby mode** (throttles capture/inference cadence to 1 frame / 5 s when room is idle, lowering active current on 1V8/3V3 rails!).
  2. `cm55_inference_task` *(stock `YOLACT_PERSON_SEGMENTATION`, `int8x8`, `Ethos-U55` + 40-line ROI diff)*: outputs `person_detected` (`bool`), `confidence`, `inference_ms`. **Privacy invariant**: frame buffer stays in MCU SRAM only. When `person_detected` transitions `true → false` (debounced 2 frames) AND a clean baseline exists, computes mean-abs luma + Sobel edge delta across 2 fixed desk ROIs (`Zone A: Window Desk`, `Zone B: Center Table`) → outputs `item_alert_zone` (`NONE | ZONE_A | ZONE_B`), then zeroes work buffer!
  3. `cm55_policy_uart_task` *(new, ~300 lines portable C)*: **Sole Lease Authority** state machine (`NEEDS_CHECK → FREE / BOOKED_HELD → GHOST_LENDABLE → LENT → HANDOVER → LAST_OUT_CHECK → CLEAR`), enforces `epoch`, monotonic `seq`, `request_id` deduplication, freshness timeout (never defaults to green `FREE` on reset or stale sensor!), and handles newline-delimited JSON (`NDJSON`) over **KitProg3 UART (`COM4`, 115200 8N1)**.
  4. `cm55_display_task` *(reuses stock MIPI-DSI 800×480 display driver)*: replaces raw camera preview with our clean **3-distance doorway framebuffer UI** (filled rects, border patterns, crisp bitmap font, progress bar, abstract 2-zone desk diagram, pre-rendered QR bitmap, tiny provenance badge). Zero raw camera image rendered!

### B. Board ↔ Backend Protocol (NDJSON over COM4 UART → Lab PC Python Bridge → FastAPI WebSocket)
- **Single Transport**: KitProg3 `COM4` (115200 8N1) NDJSON ↔ `bridge/serial_bridge.py` on the Live Lab Remote PC ↔ `backend/` FastAPI server over HTTPS/WSS (or local LAN if PC egress is blocked). *(Optional swap: dedicated Lab Wi-Fi TCP using `wifi_connect.bat` + `mtb-example-psoc-edge-wifi-tcp-client` ONLY if COM4 contention appears in Slot 1 — never maintain two stacks.)*
- **JSON Message Shapes** (proposed for `01_plan/CONTRACTS.md`):
  - **Board → Backend (`state` event, authoritative)**:
    ```json
    {"type":"state","room":"Z.2.11b","epoch":3,"seq":42,"state":"LAST_OUT_CHECK","person":false,"person_src":"real_cam_u55","item_zone":"ZONE_A","lease_min_left":0,"dial_min":15,"eco":false,"infer_ms":68,"ack_req_id":"req_91","result":"OK"}
    ```
  - **Board → Backend (`reject` event, proves board authority)**:
    ```json
    {"type":"ack","room":"Z.2.11b","epoch":3,"seq":43,"ack_req_id":"req_92","result":"REJECTED","reason":"ACTIVE_LEASE","state":"LENT"}
    ```
  - **Backend → Board (`cmd` request)**:
    ```json
    {"type":"cmd","req_id":"req_91","action":"BORROW_REQ","minutes":15,"actor":"guest"}
    ```
    Supported actions: `SET_BOOKING`, `BORROW_REQ`, `OWNER_RETURN_REQ`, `GUEST_RETURN_DONE`, `STILL_HERE`, `CAPTURE_BASELINE`, `CLEAR_ITEM`, `SET_DEMO_SPEED`, `SIM_OBSERVATION` (explicitly tagged `sim_uart`!).

### C. Backend, Web PWA & Simulated-Signal Harness
- **Backend (`backend/`)**: Python FastAPI + SQLite + WebSocket broadcaster. Holds mock AAU MRBS schedule (`Z.2.11b` live board + simulated sibling fixtures `Z.3.04a`, `Smart Box 1–4`), forwards user requests to the E84, and **strictly derives UI state from board `state`/`ack` events** (never fakes a successful loan!).
- **Web PWA (`web/`)**: Single responsive zero-install app (vanilla/React/Vite on Windows 11) with 4 clean views: (1) **Student Phone (`Mira` / `Leon` role switch)**, (2) **AAU Floor Twin + Corridor Signpost**, (3) **ÖH/Staff Custody & ABGB §391 View**, (4) **Presenter Demo Director** (1-click clock speed, stale-claim trigger, OBS scene guide, power CSV overlay, provenance indicator).
- **Host Simulator (`sim/`)**: Runs the **exact same C/Python policy state machine & NDJSON contract** locally on Windows 11 + simulated 4.3" canvas mirror so 95% of UI/backend/demo rehearsal runs with ZERO Live Lab minutes spent!

### D. Privacy, Security & Energy
- **Privacy (GDPR Art. 5 / Austrian DSG / EU AI Act Art. 5(1)(f))**: Zero pixel egress, zero face recognition, zero emotion analysis, zero raw photo on door screen or staff queue, anonymous session tokens, ROI diff strictly gated to `person == 0`. Clearly documented as privacy-minimizing edge architecture (not legal certification).
- **Security**: Retains stock CM33_S secure boot + monotonic `epoch/seq` + board-enforced state validation. *(Tier-2 stretch: `mtb-example-psoc-edge-psa-crypto` HMAC/ECDSA signature verified by backend for live forgery rejection!)*
- **Energy**: Adaptive inference throttling (`Eco Standby` when idle) measured directly on Live Lab's **1V8 (J26) & 3V3 (J25) live power graphs** and exported to CSV.

---

## 8. Work split (strict folder ownership)
- **Claude Code (`01_plan/`, `backend/`, `sim/`, `bridge/`)**: System contracts (`CONTRACTS.md`), FastAPI backend + MRBS AAU room store + custody/ABGB §391 logic, host-side board simulator (`sim/`), Live Lab `COM4` Python bridge (`bridge/`), integration & pitch Q&A sheet.
- **Codex (`firmware/`)**: ModusToolbox C firmware on `KIT_PSE84_EVAL_EPC2` (`ml-aihub-deploy-vision` base, portable room-policy state machine, fixed-ROI desk diff, UART NDJSON adapter, CM33_NS BTN/ADC + I2S audio integration, Eco polling throttle, reproducible Slot 1–3 flash/restore bundle).
- **Antigravity (`web/`, `door_ui_spec/`, `demo/`)**:
  - Pixel-accurate **800×480 Door-Display UI layout & C drawing spec / bitmap assets** (`door_ui_spec/` — handed cleanly to Codex to drop into `cm55_display_task`, plus 1:1 simulator mirror!).
  - Full **Zero-Install Student Phone PWA + AAU Floor Twin + Staff/ÖH View + Demo Director** (`web/`, DE/EN, WCAG accessible, mobile-first).
  - **OBS Staged Room Video Reel** (clean empty desk → Mira enters → Mira exits leaving item on Zone A → Mira retrieves item), **3-Minute Live Demo Choreography**, end-to-end browser QA, and **Backup Video recording before Sun 10:00 CET** (`demo/`).

---

## 9. Feasibility by Sun 11:00 on remote hardware (2 boards, 1-hour slots!)

### Slot-by-Slot Acceptance Plan (Budgeted for just 2–3 × 1-Hour Bookings!)
- **Offline Before Slot 1 (Zero Board Time)**: Codex builds & compiles the firmware locally/prepares clean diff zip; Claude ships `sim/` + `backend/` + `bridge/`; Antigravity ships `web/` + `door_ui_spec/` + OBS staged desk video reel. All 3 run full rehearsals against `sim/`.
- **Live Lab Slot 1 (1 h — Hardware Gate & Vertical Slice)**:
  1. Upload project zip, verify `GCC_ARM` DEBUG/hardfp build & flash of `ml-aihub-deploy-vision` + UART `COM4` echo.
  2. Verify **Vision Simulation Display** streams our OBS desk video into the real USB camera and `Ethos-U55` prints `person=1` / `person=0`.
  3. Verify `bridge/serial_bridge.py` relays `COM4` NDJSON (and test PC outbound HTTPS/WSS vs local host).
  4. Flash v1 policy + doorway UI → verify 1 real borrow + 1 real refusal on Cam 2 → **record Milestone Video #1!**
- **Live Lab Slot 2 (1 h — Full End-to-End Relay + Last-Out + Hardware I/O)**:
  1. Flash integrated ROI Zone-A diff + remote **Potentiometer ADC + BTN1/BTN2** + **CM33_NS I2S voice clips** + **Eco Standby polling**.
  2. Run complete 3-minute scenario end-to-end (ghost → dial → borrow → reject → handover → leave item → speaker call-back → retrieve → Eco power drop).
  3. Export 1V8/3V3 Power Graph CSV + **record full Backup Demo Video #2 (guaranteed submission-ready!)**.
- **Live Lab Slot 3 (1 h — Sunday morning buffer / Tier-2 polish & live rehearsal)**:
  - Cold-boot (`XRES`) recovery test, optional Tier-2 PSA Crypto signing if rock-solid, final clean backup video before **Sun 10:00 CET**.

### Hard Parts & Strict Cut Order (Never Cut Board Authority or Live Camera!)
1. **Cut 1 (First to drop if tight)**: Tier-2 PSA Crypto event signing & Lab-Phone BLE scan.
2. **Cut 2**: CM33_NS I2S spoken audio clips → keep crisp doorway visual flash + RGB LED + browser speaker fallback (explicitly badged).
3. **Cut 3**: Remote Potentiometer ADC dial → select borrow duration from phone PWA + `BTN1` confirmation.
4. **Cut 4**: Live Vision Simulation Display ROI diff (if lighting flicker on Display 2 proves noisy) → keep live `Ethos-U55` person detection REAL, trigger Zone-A alert via clean single-frame capture button or labelled `SIM` event.
5. **Fallback Demo**: Full recorded Slot 2 Live Lab video (real board Cam 1 + Cam 2 + real speaker + real Power Graph CSV) paired with live interactive phone PWA + simulator so we are 100% crash-proof even if Sunday board slots are congested!

---

## 10. Self-score & top 3 risks
- **Creativity**: **9.0 / 10** (*Fuses Relay lending + board-authoritative refusal + 3-second doorway lost-item prevention + real Live Lab bench theatre*)
- **User Interaction**: **9.5 / 10** (*Every touchpoint designed for real humans: 3-distance 4.3" door UI, remote dial + buttons, bilingual DE/EN voice & accessibility, zero-install phone PWA, ÖH/ABGB §391 staff flow*)
- **Use of the Board**: **9.0 / 10** (*Real USB camera + Ethos-U55 NPU + CM55 ROI diff + 4.3" DSI display + CM33_NS I2S speaker + remote Potentiometer ADC + BTN1/BTN2 + RGB LED + measured 1V8/3V3 Eco power drop — zero fake sensors!*)
- **Feasibility**: **8.0 / 10** (*Single verified vision base, single UART transport, zero custom ML training, zero voice-license traps, engineered around 2–3 × 1-hour Live Lab slots*)
- **Ranking Score**: `(9.0 + 9.5 + 9.0) × (0.5 + 0.5 × 0.80) = 27.5 × 0.90 =` **24.75 / 30** *(SELF — not counted)*

### Top 3 Risks
1. **COM4 contention / PC outbound firewall in Live Lab**: If Tera Term locks `COM4` or the remote Windows PC blocks external WSS, our bridge must either close Tera Term first (cleanly scripted) or run the FastAPI/PWA locally inside the Live Lab PC browser / screen-share during the pitch.
2. **Vision Simulation Display glare/framing on fixed-ROI desk diff**: Reflections on Display 2 (noted in Live Lab Manual §6.2) could shift luma values → mitigate using normalized gradient/edge diff across generous 2-zone desk ROIs + high-contrast OBS desk video + 2-frame debounce + immediate `BTN1` override.
3. **CM33_NS I2S audio integration alongside CM55 vision**: Merging I2S codec init from `mtb-example-psoc-edge-i2s` into `ml-aihub-deploy-vision`'s `proj_cm33_ns` could hit pin/clock conflicts → treat as cleanly isolated `#define ENABLE_I2S_AUDIO` module tested in Slot 2 with instant fallback (Cut 2) so it can NEVER break the working Slot 1 vision/relay binary!
