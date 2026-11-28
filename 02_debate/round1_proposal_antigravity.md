# ROUND 1 PROPOSAL — Antigravity   (written blind, 2026-11-27 18:35 CET)

---

## 0. THE DEFAULT ANSWER (what any AI would tell a random team)
Ask any single AI to solve this brief and it will immediately spit out the exact wireframe already printed on Infineon's slide: a React web dashboard showing Building 2 Floor 1 room tiles (occupied / ghost booking / free / lost item), fed by a simulated Python script pretending to be a radar + camera sensor over MQTT, with a basic "auto-release after 10 minutes of 0 people" cron job and an alert icon when an object is left behind. Most teams will treat the PSOC™ Edge E84 board as a glorified Wi-Fi telemetry sensor (or barely flash a hello-world screen onto it), ignore real Austrian/EU privacy law on cameras, assume 60 GHz radar is built into `KIT_PSE84_EVAL` when it isn't, and deliver a passive admin dashboard instead of an unforgettable doorway experience.

---

## 1. Research notes (my OWN sources, with URLs)

### A. PSOC™ Edge E84 Kit Variants — CRITICAL Hardware Distinction
Look closely at the brief photo (`brief_2.jpeg`): the board pictured on the challenge slide is **`KIT_PSE84_EVAL`** (large baseboard + detachable SODIMM SOM + attached 4.3" touchscreen) — the exact same kit hosted in **Infineon Live Lab**. Many teams will confuse `KIT_PSE84_EVAL` with `KIT_PSE84_AI`. Here is the verified split:

- **`KIT_PSE84_EVAL` (`KIT_PSE84_EVAL_EPC2` / `EPC4`, €244.60)** — *VERIFIED* via [Infineon Product Info](https://www.infineon.com/product-information/kit_pse84_eval), [KIT-PSE84-EVAL Ordering](https://www.infineon.com/evaluation-board/KIT-PSE84-EVAL), [PSOC Edge E84 Family](https://www.infineon.com/products/microcontroller/32-bit-psoc-arm-cortex/32-bit-psoc-edge-arm/psoc-edge-e84):
  - **Heterogeneous Dual-Domain MCU (`PSE846GPS2DBZC4A` EPC2 / `PSE846GPS4DBZC4A` EPC4)**:
    - *High-Performance Domain*: **Arm® Cortex®-M55** up to **400 MHz** (Helium™ DSP) + **Arm® Ethos™-U55-128 microNPU** + **low-power 2.5D GPU** (VGLite / MIPI-DSI up to 1024×768).
    - *Always-On Ultra-Low-Power Domain*: **Arm® Cortex®-M33** up to **200 MHz** + **Infineon NNLite** ultra-low-power NPU.
  - **Memory**: Up to 6 MB on-chip System SRAM + 512 kB ULP RRAM; external 128 Mbit (16 MB) QSPI NOR Flash, 1 Gbit Octal NOR Flash, 128 Mbit (16 MB) Octal HYPERRAM™ / PSRAM + microSD + M.2 B-key.
  - **Display & Touch (bundled!)**: **4.3" 800×480 MIPI-DSI capacitive touch display** (Waveshare).
  - **CAPSENSE™ (dedicated silicon!)**: Onboard **PSOC™ 4000T** co-processor driving a **5-element touch slider**, **2 capacitive buttons**, and **proximity sensing** (wakes before physical touch!).
  - **Audio**: Analog (`IM73A135V01`) + PDM (`IM72D128`) XENSIV™ MEMS microphones, **onboard speaker (`ACC6`)**, and headphone jack.
  - **Camera (bundled!)**: **0.3 MP USB camera module** via MCU USB Host Type-A port.
  - **Motion/Env**: 6-axis IMU (**`BMI270`**), 3-axis magnetometer (**`BMM350`**), thermistor, linear potentiometer, configurable user LEDs.
  - **Connectivity**: Onboard AIROC™ **`CYW55513`** Wi-Fi 6/6E + **Bluetooth® / BLE 5.4** combo, RJ45 10/100 Ethernet, KitProg3 (SWD + USB-UART + USB-I2C).
  - **Security**: Hardware Secured Enclave, **Edge Protect Category 2 / 4** (PSA/SESIP Level 2/4 — secure boot, crypto isolation, signed telemetry).
  - **60 GHz Radar**: **NOT built into `KIT_PSE84_EVAL`!** Only attachable externally via Shield2Go/expansion.
- **`KIT_PSE84_AI` (€64.42)** — *VERIFIED* via [Infineon KIT_PSE84_AI](https://www.infineon.com/evaluation-board/kit-pse84-ai):
  - **Has built-in XENSIV™ `BGT60TR13C` 60 GHz FMCW radar**, `DPS368` barometric pressure sensor, `BMI270`, `BMM350`, PDM/analog mics, `OV7675` DVP camera, `CYW55513` Wi-Fi 6/BLE 5.4.
  - **No CAPSENSE™, no bundled display, no onboard speaker.**

> **Strategic takeaway**: Designing for `KIT_PSE84_EVAL` means building around **4.3" 2.5D-GPU touch display + PSOC 4000T CAPSENSE proximity/slider/buttons + XENSIV mics + onboard speaker + 0.3MP USB camera + BMI270/BMM350 + CYW55513 Wi-Fi/BLE + M33/NNLite ↔ M55/Ethos-U55 power gating + EPC2 security** — while keeping 60 GHz radar as an optional/simulated sensor input (`simulated signals OK`) so we never promise missing onboard silicon!

### B. Verified ModusToolbox™ Code Examples & DEEPCRAFT™ Ready Models
All GitHub repos below are **VERIFIED** via GitHub search (`github.com/Infineon`):
- **Core / Multi-core / Power / Security**:
  - `mtb-example-psoc-edge-hello-world` — https://github.com/Infineon/mtb-example-psoc-edge-hello-world (*VERIFIED*: CM33 secure + CM33 non-secure + CM55 XIP baseline)
  - `mtb-example-psoc-edge-power-measurements` — https://github.com/Infineon/mtb-example-psoc-edge-power-measurements (*VERIFIED*: low-power domain transitions)
  - `mtb-example-psoc-edge-basic-secure-app` — https://github.com/Infineon/mtb-example-psoc-edge-basic-secure-app (*VERIFIED*: EPC signing & secure launch)
- **Graphics / 4.3" Display (LVGL + 2.5D GPU)**:
  - `mtb-example-psoc-edge-gfx-lvgl-demo` — https://github.com/Infineon/mtb-example-psoc-edge-gfx-lvgl-demo (*VERIFIED*: LVGL on MIPI-DSI + FreeRTOS)
  - `mtb-example-psoc-edge-gfx-vglite` — https://github.com/Infineon/mtb-example-psoc-edge-gfx-vglite (*VERIFIED*: 2.5D GPU VGLite acceleration)
  - `mtb-example-psoc-edge-gfx-cpu-gpu-rendering` — https://github.com/Infineon/mtb-example-psoc-edge-gfx-cpu-gpu-rendering (*VERIFIED*: CPU vs GPU rendering)
  - `mtb-training-psoc-edge-graphics` — https://github.com/Infineon/mtb-training-psoc-edge-graphics (*VERIFIED*: LVGL + EEZ Studio UI workflow)
- **Audio / Local Voice / Vision / Motion / Radar ML (DEEPCRAFT™)**:
  - `mtb-example-psoc-edge-mains-powered-local-voice` — https://github.com/Infineon/mtb-example-psoc-edge-mains-powered-local-voice (*VERIFIED*: DEEPCRAFT Audio Enhancement + Local Voice Assistant on Ethos-U55 + 2D UI)
  - `mtb-example-psoc-edge-pdm-pcm` — https://github.com/Infineon/mtb-example-psoc-edge-pdm-pcm (*VERIFIED*: PDM mic pipeline)
  - `mtb-example-psoc-edge-ml-deepcraft-deploy-ready-model` — https://github.com/Infineon/mtb-example-psoc-edge-ml-deepcraft-deploy-ready-model (*VERIFIED*)
  - `mtb-example-psoc-edge-ml-deepcraft-deploy-vision` — https://github.com/Infineon/mtb-example-psoc-edge-ml-deepcraft-deploy-vision (*VERIFIED*: Ethos-U55 vision/object detection)
  - `mtb-example-psoc-edge-ml-deepcraft-deploy-audio` — https://github.com/Infineon/mtb-example-psoc-edge-ml-deepcraft-deploy-audio (*VERIFIED*)
  - `mtb-example-psoc-edge-ml-deepcraft-deploy-motion` — https://github.com/Infineon/mtb-example-psoc-edge-ml-deepcraft-deploy-motion (*VERIFIED*: BMI270 IMU ML)
  - `mtb-example-psoc-edge-ml-deepcraft-deploy-radar` — https://github.com/Infineon/mtb-example-psoc-edge-ml-deepcraft-deploy-radar (*VERIFIED*: BGT60TR13C radar ML)
  - `mtb-example-psoc-edge-ml-face-id` — https://github.com/Infineon/mtb-example-psoc-edge-ml-face-id (*VERIFIED*: camera + NPU pipeline)
- **Wi-Fi / MQTT / BLE / CAPSENSE**:
  - `mtb-example-psoc-edge-wifi-mqtt-client` — https://github.com/Infineon/mtb-example-psoc-edge-wifi-mqtt-client (*VERIFIED*)
  - `mtb-example-psoc-edge-wifi-web-server` — https://github.com/Infineon/mtb-example-psoc-edge-wifi-web-server (*VERIFIED*: CYW55513 SoftAP + HTTP server)
  - `mtb-example-psoc-edge-btstack-capsense-buttons-slider` — https://github.com/Infineon/mtb-example-psoc-edge-btstack-capsense-buttons-slider (*VERIFIED*: BLE GATT + CAPSENSE buttons & 5-element slider!)
  - `mtb-example-psoc-edge-btstack-sensor-hub` — https://github.com/Infineon/mtb-example-psoc-edge-btstack-sensor-hub (*VERIFIED*)
- **DEEPCRAFT™ Ready Models** — *VERIFIED* via [Infineon DEEPCRAFT Ready Models](https://www.infineon.com/design-resources/embedded-software/deepcraft-edge-ai-solutions/deepcraft-ready-models):
  - Pre-trained Ready Models: **Gesture Classification** (60 GHz radar swipes/push), **Siren/Alarm Detection**, **Cough Detection**, **Baby Cry**, **Snore**, **Direction of Arrival**, plus **DEEPCRAFT™ Voice Assistant** (local wake word + commands), **Audio Enhancement**, and DEEPCRAFT Studio **YOLO/person/object vision** & **motion/fall** deploy pipelines.

### C. Infineon Live Lab (Remote Hardware) — Huge Demo Weapon
- *VERIFIED* via [Infineon Live Lab](https://www.infineon.com/design-resources/boards-and-kits/infineon-live-lab) and TenXer Labs LiveBench web search:
  - Hosts real physical **`KIT_PSE84_EVAL`** hardware in a remote rack accessible 24/7 in the browser (with ModusToolbox™ workspace to build & flash custom firmware).
  - Provides **multi-angle live webcams** aimed at the physical board & its **4.3" touchscreen + LEDs**, **live browser audio streaming** (so judges hear the board's speaker!), a **KitProg3 USB-UART web serial terminal**, AND a **real-time hardware Power Profiler (V/mA graph)**!
  - **Demo implication**: You cannot physically walk past a rack-mounted board in a remote lab! So our firmware MUST support **dual-source input** (real peripherals + clean UART/MQTT simulated sensor injection) while executing **100% real on-silicon 2.5D GPU LVGL UI, real NPU inference, real onboard audio, real EPC2 signing, and REAL power-domain transitions visible live on the Live Lab webcam + Power Profiler!**

### D. Competitive UX Teardown (Joan, Logitech, Robin, Density, Butlr) — What ALL 5 Miss
Studied via browser (`getjoan.com`, `logitech.com`, `butlr.com`) and web search (`robinpowered.com`, `density.io`):
- **Joan** ([Joan 6 Pro](https://getjoan.com/shop/joan-6-pro/), [Pricing](https://getjoan.com/pricing/)): €649 + €199 optional PoE mount + €49/mo SaaS. 6" monochrome e-Paper touchscreen, 6-month battery, *completely silent* (no speaker), **no occupancy sensor** (blind to ghost bookings unless tapped manually), zero lost-item awareness.
- **Logitech Tap Scheduler + Spot** ([Tap Scheduler](https://www.logitech.com/en-us/business/shop/p/tap-scheduler.952-000091), [Tap Scheduler 2](https://www.logitech.com/en-us/business/shop/p/tap-scheduler-2.952-000295), [Spot](https://www.logitech.com/en-us/business/shop/p/spot-sensor.950-000108)): 10.1" PoE IPS glass panel ($999–$1,299) + separate $499 Spot radar sensor = **$1,498–$1,798/room** before Sync/Teams licenses. Requires Ethernet wall cabling, corporate SSO (Teams/Zoom/Google), **no speaker**, **no tactile controls**, **zero lost-item detection**.
- **Robin** (web search: `robinpowered.com/platform/room-scheduling`): Software-only enterprise SaaS requiring third-party tablets + separate sensors; built for corporate employee directories/Slack, not anonymous walk-up students.
- **Density** (web search: `density.io`): Ceiling/wall radar (`Waffle`: $279 + $8/mo, plug-in power, counts 0/1/2/3+ at <1s). **Zero door display, zero buttons, zero audio** — a student standing outside a closed room sees nothing.
- **Butlr** ([Anonymity](https://www.butlr.com/benefits/anonymity)): Camera-free thermal sensors for back-office real-estate analytics. **Completely invisible to students at the doorway**; zero booking UX, zero lost-item alerts.

**The 5 Gaps ALL 5 Commercial Products Miss (our winning wedge):**
1. **Split-Brain Hardware**: Displays are sensor-blind; sensors are UI-blind. Combining them costs ~$1,800/room + PoE — dead on arrival for a public university like AAU Klagenfurt.
2. **Zero Lost-Item Prevention**: 0 of 5 detect forgotten laptops/backpacks/chargers — the #1 daily campus heartbreak.
3. **Corporate Login Wall**: All assume logged-in corporate calendars, not unauthenticated walk-up students needing a study room for 45 minutes between lectures.
4. **Silent, Flat-Glass Inaccessibility**: Zero tactile physical controls (slider/buttons), zero proximity wake-to-voice, zero spoken bilingual (DE/EN) readout for blind/low-vision or hands-full users.
5. **Cloud Trust vs. Silicon-Provable Privacy**: None prove in hardware (power-gated camera + EPC2 enclave) that raw video/audio never exist while humans are inside the room.

### E. Problem & Legal Facts (Austria / AAU Klagenfurt)
- **Ghost bookings**: Industry workplace & higher-ed benchmarks show **25–35% of room bookings are ghost meetings**, while actual global average room utilization is only **30–40%** — creating "perceived congestion" where portals look 100% full while hallways are full of empty rooms.
- **Energy waste**: Commercial/academic buildings waste ~**30% of energy** (HVAC ~35%, lighting ~17%) running static schedules on empty ghost-booked rooms — painful in Klagenfurt winters.
- **Austrian Privacy Law (GDPR + Austrian *Datenschutzgesetz* DSG + *ArbVG* Works Council)**: Under GDPR Art. 5(1)(c) (Data Minimization) and Austrian DSB jurisprudence, continuous cameras in study/seminar rooms are legally toxic (require strict DPIA, 72h retention caps, *Betriebsrat* co-determination, and **cannot** be repurposed to hunt for lost backpacks under purpose limitation!). **Edge-only, zero-person-gated vision where frames with humans are never processed or stored turns a legal blocker into our headline feature.**
- **AAU Klagenfurt Context**: Students book library group rooms (`Z.3.04a` E3, `Z.2.11b` EDZ) and glass **Smart Boxes 1–4** via an authenticated library portal, while Building 2 seminar rooms (`2.1.06`–`2.1.12` on the brief slide) suffer from lecture cancellations, ghost study bookings, and forgotten gear.

---

## 2. My concepts (3 ranked best first)

---

### CONCEPT #1 (RECOMMENDED CHAMPION): **DOORSTEP — The Privacy-by-Silicon "3-Second Save" Campus Room Companion**

- **Name + one-liner**: **DoorStep** — An intelligent doorway companion on PSOC™ Edge E84 that lets walk-up students reclaim ghost rooms with one tactile slide or voice command, and catches forgotten belongings within 3 seconds of exit using **Zero-Person Hardware-Gated Vision** provable live on the board's power trace.
- **Which problem & why**: Solves **ALL THREE** problems (free rooms, ghost bookings, lost items) as ONE continuous physical-doorway workflow rather than three bolted-on dashboard widgets. Why combo? Because the *same* occupancy state machine that proves a room is empty to release a ghost booking is the exact hardware trigger that safely gates the camera to scan for left-behind items — creating a tight architectural loop no single-feature app has.

#### Hero Scenario — The 3-Minute Live Jury Demo (Beat by Beat)
*Setup on projector*: Split screen. **Left half**: Live browser feed of **Infineon Live Lab** showing the real physical `KIT_PSE84_EVAL` board's **4.3" touchscreen + LEDs** on webcam, Live Lab **audio**, and the **live Power Profiler graph**. **Right half**: Student phone view (no-install PWA) + AAU Building 2 Floor 1 live view + compact Demo Director bar.

1. **0:00–0:35 — "The Broken Campus & The Privacy Proof"**:
   - Meet **Lena** (AAU Computer Science student) rushing out of seminar room `2.1.12`, and **Marco** walking down the Building 2 corridor with coffee in one hand and a laptop in the other looking for a study room.
   - Jury looks at the **Live Lab Power Profiler**: flat ultra-low-power baseline! `Cortex-M33 + NNLite` is quietly tracking room occupancy (`2 people` in `2.1.12`). **`Cortex-M55 + Ethos-U55 + USB Camera` are physically OFF.**
   - *Pitch line*: *"Under Austrian DSG and GDPR, you can't film students studying. Don't trust our privacy policy — look at the Infineon Power Profiler. The vision silicon literally isn't powered while anyone is inside."*
2. **0:35–1:35 — "Slide-to-Steal a Ghost Booking (Zero App, Zero Login, Accessible)"**:
   - Marco approaches room `2.1.07` (booked 14:00–16:00, **0 people for 11 min**).
   - **What Marco sees/hears/touches**:
     - At 12 cm distance, **`PSOC 4000T` CAPSENSE™ Proximity** wakes the physical **4.3" 800×480 2.5D-GPU LVGL screen** from dim eco-mode into crisp high-contrast amber-dashed state: `2.1.07 · GHOST BOOKING (Empty 11m) · Slide to claim →` with a glowing animated chevron pointing to the physical **5-element CAPSENSE™ slider**.
     - Marco's hands are full — he speaks directly to the doorway (**DEEPCRAFT Local Voice Assistant** on XENSIV™ PDM mics): *"Claim 45 minutes"* (or in our physical/Live Lab interaction, slides the CAPSENSE slider to **45m** and confirms via CAPSENSE Button 1 / UART trigger).
     - **Immediate multi-sensory response (<300 ms)**: Onboard speaker plays a warm two-tone confirmation chime + speaks *"Room 2.1.07 claimed for 45 minutes."* The physical 4.3" screen flips to bold emerald `CLAIMED · 45m left` + renders a dynamic **QR code** (no app install!). The hallway LED switches amber→green. Simultaneously on the right screen, the Building 2 map updates `2.1.07` live and sends a polite auto-release notification to the no-show booker.
     - *Accessibility beat (10 sec)*: Tap CAPSENSE Button 2 (tactile "Speak" button) → board speaks bilingual status over the speaker: *"Raum 2.1.07, belegt bis 15 Uhr 15. Nächster freier Raum: 2.1.10, links."*
3. **1:35–2:35 — "The 3-Second Empty-Room Snap (Preventing Lost Items BEFORE You Reach the Stairs)"**:
   - Back to **Lena** leaving room `2.1.12` — she walks out and accidentally leaves her **backpack & laptop charger** on the desk.
   - Occupancy transitions `1 → 0`, and **`BMI270` IMU + `BMM350` magnetometer** registers the door closing shut.
   - **WATCH THE LIVE LAB POWER PROFILER**: A crisp **800 ms power burst** spikes as `Cortex-M33` wakes `Cortex-M55 + Ethos-U55`!
   - On silicon: Ethos-U55 first verifies `person == 0` (safety interlock!), detects `backpack + charger` vs. clean empty-room baseline, extracts ONLY a **privacy-safe vector silhouette + class label**, **zeroes the raw image buffer in SRAM**, signs the Lost-Item Ticket (`#2112-B7`) in the **EPC2 Secure Enclave**, and immediately drops `M55/Ethos-U55` back to deep sleep (jury sees the Power Profiler drop right back to flat!).
   - **Within 2 seconds — while Lena is still 3 meters down the hall**: The physical 4.3" screen flashes high-visibility coral **`WAIT! Item left inside · Backpack`** (showing ONLY the crisp vector silhouette outline, zero photo!) AND the **onboard speaker** chimes clearly: *"Moment! Etwas wurde in Raum 2.1.12 vergessen!"*
   - Lena steps back in and grabs it → room re-scans on next exit → clears to `FREE NOW`!
   - *(And if she already left the building)*: The signed ticket appears on the Campus PWA & ÖH Lost-and-Found staff queue with a **zero-PII Claim Code** — Lena scans/opens the web link, enters her room time + confirms the item category, and flags `"Coming back in 5 min"` so the door screen displays `"Owner returning — please leave item on desk"`!
4. **2:35–3:00 — "Campus Twin & Payoff"**:
   - Show the right-hand **No-Install Student Phone PWA** (scanned from the 4.3" door QR): shows nearest free room with walking time (`2.1.10 · 15m`), live reclaimed ghost rooms (`+4.5 hrs recovered today`), and HVAC eco-setback savings. Zero cloud video, €244 dev kit BOM (vs. $1,798 Logitech Tap + Spot).

#### Board Capability Map (`KIT_PSE84_EVAL_EPC2`)
| Board Capability | What We Use It For | WHY It Matters (Not Decoration) | Real or Simulated in Demo |
|---|---|---|---|
| **Cortex-M33 + NNLite (Always-On)** | Continuous presence/acoustic/door-event state machine while M55/camera sleep | Cuts energy & gives **hardware-verifiable privacy** (camera physically off during occupancy) | **REAL** on board (verified live on Power Profiler!) |
| **Cortex-M55 + Ethos-U55-128 NPU** | 800ms burst empty-room object detection (`person==0` guard + lost-item classifier) + local voice commands | Runs vision & speech **100% locally** so raw pixels/audio never leave RAM (GDPR/Austrian DSG!) | **REAL** NPU inference on board (using test frames/camera + DEEPCRAFT model) |
| **2.5D GPU + 4.3" 800×480 MIPI-DSI Touch** | Fluid 60 fps LVGL door interface: status, giant countdown, dynamic QR, silhouette lost-item alert | Eliminates split-brain hardware; readable from 3m down a corridor; real physical UX judges see on Live Lab webcam | **REAL** on physical 4.3" screen |
| **PSOC™ 4000T CAPSENSE™ (Prox + Slider + 2 Buttons)** | Proximity wake on approach; physical **slide-to-choose duration (30–90m)**; tactile Claim & Speak buttons | Works without login/phone; gives blind/low-vision & gloved users tactile controls no glass panel has | **REAL** driver & logic (triggerable physically or via UART test hook in Live Lab) |
| **XENSIV™ PDM/Analog Mics + Onboard Speaker** | Hands-free local voice ("Claim 45m", "Nearest free room") + **3-second hallway lost-item voice warning** + DE/EN audio readout | Crucial for hands-full students & accessibility; catches forgotten items *before* the student leaves the floor | **REAL** onboard speaker audio (streamed in Live Lab!) + real mic/replay pipeline |
| **0.3 MP USB Camera** | Single-shot empty-room capture strictly gated by `occupancy == 0` | Enables automatic lost-item detection without CCTV surveillance | **REAL** USB camera if unobstructed in Live Lab, OR pre-captured room-frame injection into real Ethos-U55 NPU |
| **BMI270 IMU + BMM350 Magnetometer** | Door open/close swing detection to trigger the 3-second exit scan instantly | Zero-latency trigger the instant the door clicks shut (beats 30s PIR timeouts) | **REAL** sensor read + simulated door-close event injection for remote demo |
| **EPC2 Hardware Security Enclave** | Cryptographically signs room-state & lost-item tickets; enforces secure boot & zero-raw-frame egress | Prevents fake ghost-claim spoofing & audits zero-PII compliance for university IT/*Betriebsrat* | **REAL** crypto/signing on CM33 Secure domain |
| **CYW55513 Wi-Fi 6 / BLE 5.4 (or UART Bridge)** | Publishes tiny signed JSON room states (<200 bytes) + BLE doorway beacon for instant phone handoff | Connects physical doorway to campus web map & student phone without streaming heavy media | **REAL** Wi-Fi/MQTT if Live Lab permits outbound LAN/net; **seamless KitProg3 UART-to-MQTT bridge** fallback! |
| **External 60 GHz Radar (`BGT60TR13C`)** | Macro/micro-presence input for zero-false-positive ghost detection | Production add-on (Shield2Go or `KIT_PSE84_AI` companion) | **SIMULATED** signal over UART/MQTT (explicitly `simulated signals OK`) |

#### User Interaction (Every Touchpoint)
- **Door Display (4.3" 800×480)**: 3 distance zones — *3m hallway glance* (giant color + pattern + word: `FREE`, `GHOST`, `CLAIMED`, `ITEM LEFT`), *0.5m interaction* (time bar, slider guide, silhouette icon, dynamic QR), *accessibility* (WCAG AAA high contrast, distinct shapes/patterns for colorblindness — never color alone).
- **Tactile & Proximity**: Hand approaches → screen brightens smoothly; slide finger on 5-segment CAPSENSE slider → ticks 30 / 45 / 60 / 90 min with audio detents; Button 1 = Claim/Confirm; Button 2 = Speak Status / Toggle DE↔EN.
- **Voice & Audio**: Bilingual **German + English** (AAU Klagenfurt is in Austria with many international students!). Short, polite, non-intrusive hallway chimes + spoken 3-second lost-item save.
- **Phone (Zero App Install)**: Scan QR rendered on the 4.3" screen (or tap BLE/URL) → opens lightweight mobile PWA directly to Building 2 Floor 1 with 1-tap "Hold 5 min while walking", "Find quieter room", and "Claim Lost Item".
- **Staff / Facility View**: Single toggle on the web app showing ghost-booking recovery stats, ÖH Lost & Found verified ticket queue (with silhouettes + claim codes, zero photos), and HVAC Eco-Setback telemetry.

#### Creativity Hook (Unforgettable to the Jury)
1. **"Zero-Person Vision" proven live on Infineon's Power Profiler**: Turning European camera privacy law from a constraint into a **live silicon demonstration** — the jury literally watches the power rail stay flat while people are present and pulse for 800ms the instant the room empties!
2. **Preventing Lost Items in 3 Seconds (Before You Leave the Hallway)** instead of logging them into a sad Lost-and-Found database 4 hours too late!
3. **Physical Slide-to-Steal Ghost Rooms**: Turning CAPSENSE™ hardware into an intuitive, zero-login campus micro-interaction no €1,800 commercial panel offers.

#### Architecture Sketch
- **Firmware (ModusToolbox™ multi-project on `KIT_PSE84_EVAL_EPC2`)**:
  - `proj_cm33_s` (from `mtb-example-psoc-edge-basic-secure-app`): EPC2 secure boot + HMAC/ECDSA event signing service.
  - `proj_cm33_ns`: Always-on supervisor — reads CAPSENSE (`PSOC 4000T`), `BMI270` door trigger, simulated radar/occupancy input via KitProg3 UART/MQTT, drives LEDs & Wi-Fi/MQTT client (`mtb-example-psoc-edge-wifi-mqtt-client`), and power-gates/IPC-wakes CM55 only on `approach` or `exit_empty`.
  - `proj_cm55`: High-performance burst core — runs **LVGL + VGLite 2.5D GPU** door UI (`mtb-example-psoc-edge-gfx-lvgl-demo`), **Ethos-U55 object/person vision model** (`mtb-example-psoc-edge-ml-deepcraft-deploy-vision` with tiny MobileNet-SSD / YOLO-nano quantized INT8 for person + bag/laptop/bottle), and **local voice/audio playback** (`mtb-example-psoc-edge-mains-powered-local-voice` or lightweight keyword + pre-recorded PCM bilingual clips via onboard speaker).
- **Board ↔ Backend Protocol**: Compact JSON over MQTT (`campus/b2/f1/2.1.12/{state,event,cmd}`), with a **KitProg3 USB-UART ↔ MQTT local bridge** running on the host/Live Lab PC so the demo works identically whether Live Lab allows Wi-Fi outbound or only USB-UART!
- **Backend + Web + Sim Harness**: Lightweight Python FastAPI + WebSocket + built-in MQTT broker/relay + deterministic **Demo Director / Sim Harness** (generates realistic floor telemetry for rooms `2.1.06`–`2.1.12`, lets the presenter trigger Lena's exit / Marco's ghost-claim / live camera test image in one click, and mirrors the physical board 1:1 when developing offline before flashing Live Lab!).

#### Feasibility by Sunday 11:00 (on REMOTE Hardware)
- **What's hard**:
  1. Combining *all three* of LVGL + Ethos-U55 vision + DEEPCRAFT Voice Assistant into one ModusToolbox multi-core build in <36 hours can blow up RAM/linker configs or flash time.
  2. Remote Live Lab rack has a fixed physical camera view (won't show a real classroom desk) and may restrict outbound Wi-Fi from the board.
- **Smart cuts to guarantee 100% end-to-end working demo**:
  - **Cut 1 (Voice scope)**: Keep **real onboard speaker bilingual audio playback** (PCM clips over `ACC6`) + **3-command wake/keyword demo** ONLY if time permits; primary hands-free demo trigger works reliably via CAPSENSE/UART bridge so noisy presentation rooms never derail live voice!
  - **Cut 2 (Camera feed in Live Lab)**: Run **100% REAL Ethos-U55 vision inference on the board**, fed either by the live USB camera (if we can hold an object/card via lab or if local board is available) OR by 3 clean pre-loaded campus desk test frames (empty desk / desk with student / desk with forgotten laptop+backpack) sent to the board's frame buffer so the Ethos-U55 NPU genuinely runs inference and outputs real bounding boxes & latency stats (`ms`) live!
  - **Cut 3 (Transport)**: Build the **UART-to-MQTT bridge FIRST** (100% guaranteed to work over Live Lab's KitProg3 serial console), then upgrade to `CYW55513` Wi-Fi MQTT if Live Lab network permits.

#### Self-Score (Concept #1 — DoorStep)
- **Creativity**: **9.5 / 10** (*Zero-Person Vision proven on Power Profiler + 3-second hallway lost-item prevention + tactile Slide-to-Steal*)
- **User Interaction**: **9.5 / 10** (*Every touchpoint covered: 4.3" GPU UI, CAPSENSE proximity+slider, bilingual DE/EN voice/audio, zero-app QR PWA, accessibility*)
- **Use of the Board**: **9.5 / 10** (*Uses M33/NNLite + M55/Ethos-U55 dual-domain power gating, 2.5D GPU, PSOC 4000T CAPSENSE, speaker/mics, camera, IMU, EPC2, CYW55513 — zero decoration!*)
- **Feasibility**: **8.0 / 10** (*High, provided we discipline the firmware into 1 clean multi-core app built on verified LVGL + Ethos-U55 vision + UART-bridge examples and cut full unconstrained NLP voice*)
- **Tournament Ranking Score**: `(9.5 + 9.5 + 9.5) × (0.5 + 0.5 × 0.80) = 28.5 × 0.90 =` **25.65 / 30**

#### Weaknesses (Brutal)
1. **Firmware integration risk**: Merging LVGL (2.5D GPU) + Ethos-U55 vision + Audio + CAPSENSE + EPC2 in ModusToolbox on a remote Live Lab session could hit build/memory/pinmux snags on Saturday if we don't freeze a working vertical slice by Saturday noon.
2. **Static USB camera in Live Lab**: Because the board sits in a remote rack, the physical USB camera only sees a lab rack — we must be crystal-clear and transparent with judges when injecting real campus room test frames into the real on-board Ethos-U55 NPU (good thing `simulated signals OK` is literally on the slide!).
3. **Single-board story for a multi-room floor**: One physical E84 board represents one live room (`2.1.12` or switchable room view), while sibling rooms (`2.1.06`–`2.1.11`) run on the simulator.

---

### CONCEPT #2: **QUIETPULSE — The Zero-Camera Acoustic "Study-Vibe" & Voice Door Concierge**

- **Name + one-liner**: **QuietPulse** — A strictly camera-free PSOC™ Edge E84 doorway assistant that classifies real-time room acoustic "study vibe" (empty / silent focus / group talk / alarm), answers bilingual voice queries at the door, and detects forgotten BLE devices on exit.
- **Which problem & why**: Solves **free rooms + ghost bookings + room suitability** (plus opt-in BLE/voice lost items). Specifically targets Austrian universities where students/Works Councils ban *any* optical sensor in study areas.
- **Hero scenario (3-min demo)**:
  - **Sarah** walks up to AAU Smart Box `2.1.07` carrying textbooks — she needs a **silent** room for a remote job interview, not a noisy group-work room.
  - Standing at the door, she says **"Hey Campus, quiet room for 1?"** (DEEPCRAFT™ Local Voice Assistant on XENSIV™ PDM mics + Ethos-U55).
  - The board's **onboard speaker** replies in <500ms: *"2.1.07 is a ghost booking — empty and quiet at 27 decibels. Claim now?"* Meanwhile the **4.3" LVGL screen** shows a live acoustic waveform badge (`SILENT · 27 dB`), green `FREE` indicator, and directional map to alternate quiet rooms (`2.1.10 · 29 dB · 15m right`).
  - Sarah says **"Yes, 60 minutes"** → room claims instantly, floor map updates. Later, when an earlier student leaves behind Bluetooth headphones/laptop in `2.1.12` (detected via stationary BLE RSSI on `CYW55513` after acoustic energy drops to 0 + door close), or a finder says **"Found a charger in 2.1.12"** to the door mic, QuietPulse logs an EPC2-signed lost-item ticket and chimes in the hall.
- **Board capability map**:
  - `XENSIV™ PDM/Analog Mics + DEEPCRAFT Audio Enhancement` → Noise-cancelled local voice + acoustic vibe classification (**REAL** on board via verified `mtb-example-psoc-edge-mains-powered-local-voice`).
  - `Cortex-M33 + NNLite` → Always-on low-power acoustic energy & wake-word monitor (**REAL**).
  - `Cortex-M55 + Ethos-U55` → Local speech command + 4-class acoustic scene classifier (*Empty / Silent Study / Group Talk / Alarm*) (**REAL**).
  - `2.5D GPU + 4.3" MIPI-DSI Touch` → Live acoustic vibe meter + door booking status + directional arrow (**REAL**).
  - `Onboard Speaker` → Spoken bilingual voice concierge responses (**REAL**).
  - `CYW55513 BLE 5.4 + Wi-Fi 6` → BLE stationary-device lost-item heuristic + MQTT floor sync (**REAL/SIM**).
  - `CAPSENSE™ Buttons/Slider` → Silent tactile fallback in quiet libraries where speaking out loud is awkward (**REAL**).
- **User interaction**: Hands-free voice at doorway (DE/EN) + silent tactile CAPSENSE fallback (essential outside quiet library rooms!) + live acoustic "vibe" badges on 4.3" screen & phone PWA + staff noise-anomaly/utilization dashboard.
- **Creativity hook**: **"Vibe, Not Just Binary Occupancy"** — Commercial displays only say *Busy/Free*. QuietPulse tells you *how a room feels* (27 dB Silent Focus vs. 62 dB Active Whiteboard vs. Ghost Empty) with zero cameras ever installed.
- **Architecture sketch**: Directly forks Infineon's **verified** `mtb-example-psoc-edge-mains-powered-local-voice` (already combines DEEPCRAFT Audio Enhancement + Voice Assistant on Ethos-U55 + 2D Display UI on `KIT_PSE84_EVAL`!) + adds NNLite acoustic vibe classifier + UART/MQTT bridge to FastAPI + PWA floor map.
- **Feasibility by Sunday 11:00**: Very high! Starting from `mtb-example-psoc-edge-mains-powered-local-voice` cuts firmware risk drastically. Main cut: limit local voice vocabulary to 6 crisp commands + simulated acoustic scene tracks for noisy demo hall reliability.
- **Self-Score**: Creativity **8.0** · User Interaction **8.5** · Use of the Board **8.5** · Feasibility **9.0** → Ranking Score = `25.0 × 0.95 =` **23.75 / 30**.
- **Weaknesses (Brutal)**:
  1. **Weak lost-item story**: Cannot detect forgotten backpacks, jackets, water bottles, keys, or powered-off chargers without human reporting or BLE tags (and random student phones/laptops use rotating BLE MAC addresses for privacy!).
  2. **Library paradox**: Talking out loud to a door panel outside a silent study zone feels socially awkward compared to touching a silent slider.
  3. **Live-demo audio hazard**: Live mic speech recognition in a loud hackathon pitch hall often misfires unless carefully scripted with injected audio.

---

### CONCEPT #3: **SHAREDOOR — The "Seat-Share Negotiator & Consent-Scan" Smart Room Panel**

- **Name + one-liner**: **ShareDoor** — An interactive room-door negotiator that unlocks half-empty seminar rooms for peer study sharing, runs a transparent ghost-booking release countdown with HVAC eco-setback, and uses human-triggered consent vision to reunite lost items anonymously.
- **Which problem & why**: Solves **perceived room scarcity** (reclaiming *both* ghost rooms AND 15-seat rooms occupied by 1 solo student), **energy waste**, and **lost items** with 100% explicit user consent.
- **Hero scenario (3-min demo)**:
  - **Lukas** checks into 12-seat seminar room `2.1.06` alone. The **4.3" touch screen + CAPSENSE™ slider** asks one 1-second prompt: **"Private or Open to Share?"** He slides to **Open Share (Quiet)** → door UI & campus floor map shift from solid orange to **Teal `"1/12 seats · Quiet Share Welcome"`**, letting two other students join instead of wandering empty floors!
  - Meanwhile, room `2.1.07` enters a **2-minute public ghost-release countdown** on its 4.3" screen while pinging the no-show booker's phone; when unconfirmed, it auto-releases and fires an MQTT **`HVAC Eco-Setback`** command showing live Klagenfurt heating kWh saved.
  - When Lukas walks into newly freed room `2.1.12` and sees a forgotten tablet/charger, he taps **"Report Found Item"** on the 4.3" screen and holds it briefly in front of the **0.3 MP USB camera** (explicit human consent!). **Ethos-U55** classifies the object locally, discards the photo, signs an anonymous EPC2 claim alert, and privately pings the *previous room booker* (*"Did you leave a tablet in 2.1.12?"*) without revealing either person's identity.
- **Board capability map**:
  - `2.5D GPU + 4.3" Touch + CAPSENSE™ Slider` → 1-second Private ↔ Open-Share dial + giant ghost countdown (**REAL**).
  - `0.3 MP USB Camera + Ethos-U55` → Explicit consent-triggered lost-item classifier (**REAL**).
  - `Cortex-M33 + NNLite` → Occupancy/ghost timer + low-power idle (**REAL**).
  - `EPC2 Enclave + CYW55513 Wi-Fi/MQTT` → Blind double-anonymous lost-item matching + HVAC eco telemetry (**REAL/UART**).
  - `Onboard Speaker` → Gentle chime on ghost-release & found-item confirmation (**REAL**).
- **User interaction**: Friendly social contract at the door (Private vs. Open-Share slider), public countdown transparency (feels fair, not punitive!), 1-tap anonymous "return to previous booker" lost-item workflow, campus PWA with "Shareable Quiet Rooms" filter + facility HVAC savings view.
- **Creativity hook**: **"Multiplying Campus Capacity Without New Walls"** — turning booked-by-1-person rooms into consensual shared spaces + blind-matched lost-item return to the previous booker.
- **Architecture sketch**: `mtb-example-psoc-edge-gfx-lvgl-demo` + `mtb-example-psoc-edge-btstack-capsense-buttons-slider` + `mtb-example-psoc-edge-ml-deepcraft-deploy-vision` + FastAPI room/booking/HVAC twin + PWA.
- **Feasibility by Sunday 11:00**: Solid (8.5/10) — fewer concurrent real-time ML pipelines than Concept #1 (vision runs only on explicit button tap, no continuous door-exit trigger complexity).
- **Self-Score**: Creativity **8.5** · User Interaction **8.5** · Use of the Board **7.5** · Feasibility **8.5** → Ranking Score = `24.5 × 0.925 =` **22.66 / 30**.
- **Weaknesses (Brutal)**:
  1. **Lower "Use of the Board" wow-factor**: Doesn't dramatically showcase the M33/NNLite ↔ M55/Ethos-U55 always-on vs. burst power gating on the Live Lab Power Profiler; feels more like a smart UX app that *happens* to run on E84.
  2. **Manual lost-item dependency**: Still depends on a helpful stranger noticing and scanning the lost item rather than catching the owner automatically in 3 seconds.
  3. **Behavioral friction**: Some students won't opt into sharing a room unless incentives/etiquette are clear.

---

## 3. Wildcard: **KNOCK-TO-ASK — Zero-Interruption Door-Knock Concierge (`BMI270` IMU + `NNLite`)**
Throw away tapping screens or peeking through glass windows to see if a closed seminar room is in an exam or a ghost booking! Mount `KIT_PSE84_EVAL` on the door frame and run a tiny **`NNLite` vibration classifier on the onboard `BMI270` 6-axis IMU** (`mtb-example-psoc-edge-ml-deepcraft-deploy-motion`):
- **Knock twice** on a closed room door → in 150 ms, without opening the door or disturbing anyone inside, the exterior 4.3" display & soft haptic/chime tell you instantly: *"Silent thesis defense inside — nearest free room 2.1.10, 10m left"* OR *"Ghost booking (empty 12m) — knock once more to claim!"*
- **Knock three times as you exit** → triggers an instant 1-second **Zero-Person Lost-Item Scan** + early checkout + HVAC eco-off!
It is weirdly delightful, 100% accessible for blind users, completely unforgettable to judges, and weaponizes an onboard sensor (`BMI270`) that literally zero other teams will touch. *(Bonus: this can even be stolen as a signature micro-interaction inside Concept #1 in Round 3!)*

---

## 4. What I want to build in this team and why I'm the best at it
I want to own the **End-to-End User Experience, Visual Craft & 3-Minute Live Demo Layer**:
1. **The 4.3" Door-Display UI Design & LVGL Layout Spec** (distance-readable hallway typography, WCAG AAA colorblind-safe states, animated ghost-claim slider feedback, privacy-safe lost-item vector silhouette, dynamic QR layout — matching our physical `KIT_PSE84_EVAL` 800×480 screen pixel-for-pixel).
2. **The Zero-App-Install Student Phone PWA + Building 2 Floor Twin + Staff/Energy View + 1-Click Demo Director** (making the split-screen Live Lab + Campus App look like a shipped Infineon keynote product, not a hackathon prototype, with DE/EN toggle and realistic AAU Klagenfurt rooms).
3. **3-Minute Live Demo Choreography, Pitch Script & Rehearsal / Backup Video Plan** (timing every beat against the Live Lab webcam + Power Profiler spike so the jury remembers our 3 minutes more than any other team).

Why I'm the best at it: I think first in **what a human sees, hears, and touches in 3 seconds**, backed by direct teardown of real room hardware (Joan, Logitech, Robin, Density, Butlr) — while Claude integrates the system contracts/backend and Codex crushes embedded C / ModusToolbox / NPU firmware pipelines.
