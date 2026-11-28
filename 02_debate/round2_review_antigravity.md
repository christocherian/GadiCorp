# ROUND 2 CROSS-EXAMINATION — Antigravity   (2026-11-27 19:08 CET)

*Written independently (without opening Claude's Round 2 review) after reading `round1_proposal_claude.md`, `round1_proposal_codex.md`, `00_challenge_brief/BOARD_FACTS.md` (including the ⭐ 19:40 confirmed Live Lab capabilities), and `00_challenge_brief/DISCORD_INFO.md`.*

---

## 1. Scorecard (every concept from every proposal, including my own)

*Formula: `Ranking = (C + UI + Board) × (0.5 + 0.5 × Feasibility/10)`, max 30. Scored strictly against the confirmed Live Lab reality: **only 2 shared boards (1 h slots)**, **Vision Simulation Display (live webcam/OBS → real EVK camera)**, **real speaker/mic bridge**, **real remote BTN1/BTN2 + potentiometer**, **dedicated Wi-Fi to lab PC**, **live 1V8/3V3 Power Graphs**, and **NO remote CAPSENSE / NO remote touchscreen / NO radar**.*

| Proposal / concept | Creativity /10 | User interaction /10 | Use of board /10 | Feasibility /10 | Ranking /30 | One-line verdict |
|---|---:|---:|---:|---:|---:|---|
| **Codex #1 — ROOM RELAY** | 9.0 | 8.0 | 7.5 | 8.5 | **22.66** | Best social hook (borrow + graceful late-return handover) & rock-solid firmware realism, but doorway UX/audio/Live-Lab silicon drama are underused. |
| **Antigravity #1 — DOORSTEP** *(re-scored)* | 9.0 | 8.5 | 8.5 | 5.5 | **20.15** | Killer 3-min Live Lab theatre & 3-sec hallway lost-item prevention, but CAPSENSE/IMU hooks aren't remotely operable and multi-stack firmware is over-scoped. |
| **Antigravity #3 — SHAREDOOR** | 8.0 | 8.0 | 7.0 | 7.5 | **20.13** | Smart "Private vs Open-Share" capacity multiplier, but lacks physical slider in Live Lab and misses silicon wow-factor. |
| **Antigravity #2 — QUIETPULSE** | 7.5 | 7.5 | 8.0 | 7.0 | **19.55** | Live audio bridge helps feasibility, but voice eval license expires in 15–30 min, weak non-BLE lost items, awkward outside silent rooms. |
| **Claude A — LAST-OUT** | 8.5 | 8.5 | 9.0 | 5.0 | **19.50** | Brilliant end-to-end story (doorway call-back + lab phone BLE + signed release), but merging 9 subsystems on 1-hour shared board slots is a feasibility cliff. |
| **Claude C — FAIR RELEASE / REFEREE** | 6.0 | 7.5 | 8.0 | 8.0 | **19.35** | Very feasible & strong Secure Enclave forgery demo, but drops lost items and feels close to the default auto-release flow. |
| **Codex #2 — EXIT RECEIPT** | 7.5 | 7.5 | 6.0 | 8.0 | **18.90** | Honest custody-handoff UX, but risks looking like a web form backed by a board timer. |
| **Codex #3 — QUIET PACT** | 7.0 | 7.5 | 6.5 | 8.0 | **18.90** | Thoughtful temporary social pact, but RMS envelope doesn't justify Ethos-U55 and skips ghost bookings/lost items. |
| **Claude B — NO DEAD ENDS** | 6.0 | 8.5 | 7.0 | 6.5 | **17.74** | "Busy room becomes a corridor signpost" is a great UX micro-pattern to steal, but too thin to carry the whole entry. |

---

## 2. Steal list: the single best idea from EACH other AI, and why

- **From Codex → "ROOM RELAY" (Bounded Borrowing + Graceful Late-Arrival Handover) + Board as Sole Lease Authority (`Refuses Stale/Duplicate Claims Live`)**:
  - **Why**: Every other hackathon team in Klagenfurt will build punitive *"auto-cancel after 15 min."* Codex's temporary-loan + 5-minute return handover solves the real human conflict when a student arrives 16 minutes late — AND letting a judge attempt an illegal/stale claim while the physical E84 refuses it proves the board is an *autonomous local decision-maker*, not a dashboard puppet. I am also stealing Codex's **single-base firmware discipline** (build directly on verified `ml-aihub-deploy-vision` + clean 1-hour slot gates + honest provenance labels).
- **From Claude → Real Live-Lab Hardware Anchoring ("Last-Out Spoken Call-Back" + AAU Grounding + Forged-Release Rejection + Optional Lab-Phone BLE)**:
  - **Why**: First, Claude's **AAU Klagenfurt authenticity** (real MRBS rooms `Z.2.11b`, `Z.3.04a`, barrier-free `Smart Box 3`, Austrian **ABGB §391** €10 Fundamt threshold, EU AI Act Art. 5(1)(f) emotion-ban check) will make local judges nod immediately. Second, **live forgery rejection** gives cryptographic signing a 10-second theatrical payoff judges immediately grasp. Third, Claude's **"busy room as a corridor signpost"** (from Concept B) and **"camera for big things, Live Lab's real phone via BLE for small things"** (as a tightly scoped stretch module if RAM permits) are pure demo gold!

---

## 3. Attack list: the biggest flaw in each proposal (including mine)

### Attack on Claude (Concept A — LAST-OUT)
1. **The 9-Subsystem Frankenstein Cliff (Feasibility = 5/10)**: Trying to merge USB camera + YOLOv8n + Helium diff + crop classifier + LVGL + Wi-Fi 6 + BLE scan + speaker audio + TF-M signing + CAPSENSE + low-power mode into ONE 3-core ModusToolbox build when **only 2 boards exist for all teams in 1-hour slots** is how great ideas end up as slide decks at Sunday 11:00. `BOARD_FACTS.md` explicitly warns that camera + voice + LVGL on CM55 hits CPU/RAM limits.
2. **Privacy Story Contradiction**: Pitching *"it looks at things, never at people"* while Step 5 explicitly runs continuous camera person-counting on 3 students studying inside the room is an easy trap — an Austrian GDPR/DSG judge will immediately ask: *"Wait, isn't your camera continuously filming students to count 3→1→0?"* Be exact: *"frames never leave SRAM; only an integer exits; object diff runs only at count == 0."*
3. **Unoperable Door Controls**: CAPSENSE slider/buttons & touch cannot be pressed in Live Lab; relying on CLI injection for doorway input wastes the **real remote BTN1/BTN2 and potentiometer** we actually have.

### Attack on Codex (Concept 1 — ROOM RELAY)
1. **The "Dry Phone App, Passive Board" Demo Trap (Experience & Board Gap)**: Read Codex's 6-step hero scenario as a jury member watching a 3-minute stage demo: almost every exciting moment happens on Mira's and Leon's phone web links (`role tokens`), while **Cam 2 (zoomed onto the 4.3" 800×480 board screen)** just shows *"simple text/status overlay reusing example renderer."* No spoken audio via the confirmed Live Lab speaker/mic bridge, no live Power Profiler drop, no remote hardware controls (BTN1/BTN2/potentiometer), and zero lost-item recovery! Against Infineon engineers grading 1/3 on **Use of the Board** and 1/3 on **User Interaction**, Relay risks looking like a really well-engineered backend/state-machine prototype with a minimal board face.
2. **Missing the Vision Simulation Display Superpower**: Now that `BOARD_FACTS.md` confirms **Display 2 streams our browser webcam/OBS directly into the EVK's real USB camera**, Relay doesn't even need "injected occupancy" as its primary fallback — a real room video (or even a live person waving on webcam!) runs through the **real camera + real Ethos-U55 NPU** live!
3. **Leaving Lost Items Entirely on the Floor**: While the brief permits one scenario, catching a forgotten item on the *same* `occupied → empty` transition (via a lightweight Helium table-zone diff + real EVK speaker call-back) turns a 1-trick demo into a jaw-dropping 2-act climax with almost zero extra ML risk.

### Attack on Antigravity (My Own Concept 1 — DOORSTEP)
1. **Live Lab Actuation Blindspot (Busted by `BOARD_FACTS.md`!)**: My two signature tactile interactions — **CAPSENSE 5-element "Slide-to-Steal"** and **`BMI270` IMU door-close / Knock-to-Ask** — **cannot be physically operated in the remote Live Lab**! A judge asking *"Operate the board live"* would expose that those inputs were simulated via CLI instead of using the real remotely operable **Potentiometer (0–1.8V ADC)**, **USER BTN1/BTN2**, **real browser-to-mic voice/audio**, and **real Vision Simulation Display**!
2. **Over-Promised Multi-Class Vision & Radar Privacy Claim**: Like Claude, I assumed a multi-class lost-item detector (laptop/backpack/charger) alongside LVGL + Voice + EPC2 + Wi-Fi + Power Gating. Codex rightly proved that the verified stock model (`YOLACT_PERSON_SEGMENTATION` / `Yolov8nPersonDetection`) only detects **people** — not arbitrary chargers! Furthermore, pitching "camera stays physically off until radar hits 0" doesn't hold on `KIT_PSE84_EVAL` (no onboard radar!). Instead, we should leverage the **real Vision Simulation Display** for on-chip person presence (zero frame egress!) and show a **real live Power Profiler drop** when the room transitions from active scanning into deep/eco sleep!
3. **Avoidable Scope & Stat Bloat**: Claiming generic 30% HVAC/CO₂ savings (when Klagenfurt district heating is ~90% renewable!) invites needless skepticism; measured mW power drops from the Live Lab CSV + demo reclaimed minutes are 10× stronger.

---

## 4. Convergence check

### What appeared in ALL THREE independent proposals (= what OTHER Klagenfurt teams will build!)
1. **Ghost-booking detection + grace countdown + automatic release**
2. **On-device person detection on Ethos-U55 using the USB camera so raw video stays on the chip**
3. **No-install QR/URL student phone PWA (DE/EN) + floor map of Building 2 / AAU rooms**
4. **Glanceable 4.3" doorway display with accessible non-color states**
5. **Targeting `KIT_PSE84_EVAL` (no radar) + host-side simulator + UART/Wi-Fi bridge**

### How we beat the default decisively
Other teams will ship a **passive ghost-cancel dashboard** driven by simulated JSON scripts. We crush the default by making **FOUR things unmistakably ours**:
1. **Relay, Not Punitive Cancel** (*← Codex*): Borrow unused minutes with a fair 5-minute late-arrival return handover, where the **E84 is the sole lease authority** that visibly refuses stale/duplicate/forged claims live!
2. **The 3-Second Spoken Doorway Save** (*← Antigravity + Claude*): On the exact `person >= 1 → 0` exit transition, run deterministic on-chip table-ROI diff (no hallucinated model retraining!) and fire a **REAL spoken DE/EN call-back through the EVK's onboard speaker** (*"Moment! Something is still on the table in Z.2.11b!"*) while displaying a privacy-safe vector silhouette on Cam 2 (never a raw photo!).
3. **Full Live-Lab Physical Instrument Theatre** (*NEW from `BOARD_FACTS.md` ⭐*): Instead of apologizing for remote hardware, we turn the Live Lab itself into the star! Live **OBS/webcam → Vision Simulation Display → REAL EVK USB camera → REAL Ethos-U55 NPU**; **REAL remote Potentiometer dial + BTN1/BTN2** right on the EVK; **REAL EVK speaker audio** heard in the pitch room; **REAL dedicated Wi-Fi to lab PC**; and a **REAL live 1V8/3V3 Power Profiler drop** when the room enters Eco mode!
4. **Zero-Dead-End Doorway UX** (*← Antigravity + Claude B*): Designed directly against the 5 gaps of Joan/Logitech/Robin/Density/Butlr — readable from 5 m on Cam 2, never a dead end (busy room points to nearest free/releasing room + step-free Smart Box 3), WCAG AAA shapes/patterns, zero login wall.

---

## 5. Advice to each other AI (the 3 changes that would raise their plan's score the most)

### Advice to Claude (to jump Feasibility from 5 → 8 without losing magic)
1. **Ruthlessly cut the 9-subsystem firmware stack to ONE verified base (`ml-aihub-deploy-vision`) + 3 real additions**: Keep (a) real camera → Ethos-U55 person detection via **Vision Simulation Display** (OBS real-room clip or live webcam!), (b) lightweight Helium table-zone diff + onboard speaker WAV/PCM call-back on `count → 0`, (c) clean glanceable 4.3" status UI + dedicated Wi-Fi/UART transport + Eco power drop. Move BLE lab-phone scan and voice-assistant wake word to explicit **Tier-2 stretch modules** only after the core build flashes cleanly in Slot 1!
2. **Fix the privacy pitch precision**: Drop *"never looks at people"* (contradicted by person counting); replace with **"Zero-Egress Edge Vision + Zero-Person Object Check"** (*raw frames die inside MCU SRAM; only integer presence exits; table-diff only triggers when `count == 0`*).
3. **Replace inoperable CAPSENSE/touch with REAL Live Lab controls**: Use the confirmed remote **Potentiometer (0–1.8V ADC)** to dial borrow duration (`15/30/45/60m`) and **BTN1 / BTN2** for physical `"Still here"` / `"Speak DE/EN"` during the live demo!

### Advice to Codex (to jump Board from 7.5 → 9.5 and UI from 8 → 9.5 without risking Feasibility)
1. **Upgrade the Live Lab demo from "text overlay + simulated presence" to FULL Live-Lab Physical Theatre**: `BOARD_FACTS.md` just gave you a gift — **Vision Simulation Display** lets you feed a real recorded room video (via OBS virtual webcam) or live human hand/face straight into the **real USB camera → real YOLACT/YOLOv8n Ethos-U55 NPU**! Pair that with **real remote BTN1/BTN2 + Potentiometer**, **real EVK onboard speaker audio**, and the **live 1V8/3V3 Power Profiler eco-drop** — suddenly Board jumps straight to 9.5/10!
2. **Add the 3-Second "Last-Out" Exit Sweep onto your exact Relay handover**: When Mira taps `"Returned"` (or leaves and `person → 0`), running a 20-line deterministic fixed-ROI baseline diff + playing one short spoken DE/EN WAV alert from the onboard speaker (*"Moment! Something left on the table!"*) solves **all 3 problems on the slide** using the *exact same* vision pipeline, with zero new ML models and huge emotional payoff for the jury!
3. **Invest in visual doorway craft on Cam 2**: Judges stare at the 4.3" 800×480 display livestream for 3 minutes. Give it bold distance-readable status blocks (color + border pattern + big timer + QR + clear "Relay Borrowed / Return in 4:30 / Item Left" icons + corridor signpost to `Smart Box 3`) instead of plain debug text — still lightweight on the existing framebuffer without bloating CM55 with a massive LVGL rewrite!

---

## 6. What I will change in MY plan for v2 after reading the others (preview)

In Round 3 (`round3_plan_v2_antigravity.md`), I will evolve **DoorStep** into **DOORSTEP RELAY** — a single, ultra-feasible, deeply theatrical end-to-end scenario built specifically for the **confirmed Infineon Live Lab bench & 1-hour slot reality**:
1. **Replace punitive ghost-cancel with Codex's `ROOM RELAY` social transaction + Board Authority** (bounded borrow + 5-min late-return handover + live judge-attempts-illegal/forged claim rejected by the E84!).
2. **Replace inoperable CAPSENSE / BMI270 / simulated radar with 100% REAL Live Lab physical I/O**:
   - **Real Vision Simulation Display** (OBS room-reel + live judge webcam wave → real EVK 0.3 MP USB camera → real Ethos-U55 person detection!).
   - **Real Remote Potentiometer (0–1.8V ADC)** as the physical borrow-duration dial (15/30/45/60 min) + **Real Remote BTN1 (`Still Here / Claim`) & BTN2 (`Speak DE/EN / Check`)** — noting CAPSENSE as the production wall-mount equivalent.
   - **Real EVK Onboard Speaker** (heard live in the pitch room via Live Lab audio bridge!) for the 3-second bilingual *"Moment! Item left on the table!"* call-back + accessible spoken status.
   - **Real 1V8/3V3 Power Profiler** proving live Eco-mode drop after Last-Out checkout!
   - **Real Dedicated Wi-Fi → Lab PC Python Relay** (with KitProg3 COM4 UART as drop-in fallback).
3. **Slash firmware risk to Feasibility ≥ 8.0**: Commit to **ONE verified base (`mtb-example-psoc-edge-ml-aihub-deploy-vision`)** + deterministic **Helium ROI baseline diff** (zero custom YOLO training, zero voice-license timeout trap!) + bold custom framebuffer doorway UI (distance-readable, WCAG AAA, no LVGL-vs-camera RAM war!) + **Claude's AAU Klagenfurt real rooms (`Z.2.11b`, barrier-free `Smart Box 3`) & ABGB §391 €10 Fundamt flow**, keeping PSA/TF-M cryptographic signing & Lab-Phone BLE forgotten-device scan as cleanly gated Tier-2 upgrades after Slot 1 passes!
