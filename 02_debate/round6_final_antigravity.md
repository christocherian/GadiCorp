# SCORES — Antigravity — round 6 (THE FINAL)   (2026-11-27 19:27 CET)

*Formula: `Ranking score = (C + UI + Board) × (0.5 + 0.5 × Feasibility/10)`, max 30. Scored impartially as the real Infineon Klagenfurt jury against `round5_plan_v3_claude.md`, `round5_plan_v3_antigravity.md`, `00_challenge_brief/EXAMPLES_DIGEST.md`, and Jury Chair Codex's `round5_jury_codex.md`.*

| Plan (author) | Creativity /10 | User interaction /10 | Use of board /10 | Feasibility /10 | Ranking score | One-line justification |
|---|---:|---:|---:|---:|---:|---|
| **HANDOVER v3 (Claude)** | 8.5 | 9.0 | 8.5 | 8.0 | **23.40** | Huge v3 leap: sharp "Handover" arc, live webcam-actor climax, CM55 pot proven in RPS, 2-slot minimum & Codex protocol invariants; docked 0.5 on Board/Feasibility for retaining unreliable mask-blob headcount wording, optional display ULPM in vision build, and bundling core + Tier-1B in Slot 2 without a frozen core hex gate or I2C-bus conflict resolution. |
| **RELAY DOOR v3 (Antigravity)** *(SELF — not counted)* | 8.5 | 9.0 | 9.0 | 8.5 | **24.51** *(SELF)* | Pixel-zoned 800×480 VGLite card + Judge Drawer, binary-only `mask_buffer` presence, frozen `relay_core.hex` gate before Tier-1B, `CHECK_HANDOVER` overlap escape hatch, and source-verified I2C bus resolution (`A6` below); minor v3 gaps on CM55-vs-CM33 pot placement and boot-ID generation are closed cleanly in `A1–A8`. |

---

## What each plan MUST absorb or fix to win (Champion Merge Notes)

- **`HANDOVER v3 (Claude)` MUST absorb/fix:**
  1. **Drop "rough count from blobs" & "only an integer leaves"** (*← Codex Jury Chair §1*): Promise binary presence (`person | none_detected | unknown` + `mask_pct`) from `mask_buffer` — blobs merge/fragment and `ml-aihub-deploy-vision` exposes no integer headcount API.
  2. **Freeze `relay_core.hex` before flashing Tier-1B in Slot 2 & resolve the `CYBSP_I2C_CONTROLLER_HW` conflict** (*← Antigravity v3 + source check below*): Both `lcd_task.c:642` (Waveshare display on CM55) and `app_i2s.c:252` (TLV320DAC3100 `0x18` on CM33_NS) initialize `CYBSP_I2C_CONTROLLER_HW` and claim `CYBSP_I2C_CONTROLLER_IRQ` — codec init must either share CM55's I2C bus after display init or run on CM33_NS *before* `Cy_SysEnableCM55()` and release I2C cleanly.
  3. **Adopt `RELAY DOOR`'s explicit `CHECK_HANDOVER` / `resolve_handover` owner-overlap escape hatch, pixel-zoned 800×480 card (`110/280/90 px`), and expandable Judge Support Drawer** (*← Antigravity v3*).

- **`RELAY DOOR v3 (Antigravity)` MUST absorb/fix:**
  1. **Read Potentiometer `P15[1]` directly on CM55** (*← Claude v3 + `EXAMPLES_DIGEST.md` RPS `inference_task.c:155-177`*): Avoids unnecessary CM33→CM55 IPC for the optional duration dial!
  2. **Adopt `"HANDOVER"` as an ultra-memorable tagline/umbrella alongside `RELAY DOOR`** (*← Claude v3*): Framing ghost-loan, late-return, and last-out desk check as the *"three room handovers"* makes the 3-minute pitch crystal clear in 10 seconds!
  3. **Incorporate all 10 ROOM RELAY donations & exact `S1.1–S2.9` acceptance criteria** (*← Codex Jury Chair §4–6*), including explicit `boot` ID generation, `BTN1` transition table, and `CYBSP_I2C_CONTROLLER_HW` ownership detailed in `A1–A8` below.

---

## My prediction: which plan would the real Infineon jury pick, and why (3 lines)
Both finalists have converged onto the same high-ceiling product (live optical presence + board-authoritative Relay + doorway Last-Out rescue), so the real Infineon jury will pick whichever one **executes cleanest on live silicon with zero contradictions or overclaims**. **`RELAY DOOR v3`** holds a slight edge going into the merge thanks to binary-only `mask_buffer` discipline, the frozen `relay_core.hex` Slot 2 gate, pixel-specified 800×480 Cam 2 design, and `CHECK_HANDOVER` overlap handling — while absorbing **`HANDOVER v3`**'s crisp storytelling and CM55 potentiometer pattern produces a 27+/30 champion!

---

## Finalist Answers to Jury Chair Codex's 8 Hard Questions (`A1–A8`)

### **A1 — Does the closed person model actually drive the policy?**
- **Exact buffer & synchronization point (source-verified in `ml-aihub-deploy-vision` v1.1.2):**
  - `proj_cm55/source/lcd_task.c:127,424` allocates `vg_lite_buffer_t mask_buffer` (`320×240`, `VG_LITE_BGRA8888`, `extern` in `lcd_task.h`).
  - `proj_cm55/source/inference_task.c:58-61` executes `getData() → ml_pipeline_preprocess() → ml_pipeline_inference() → ml_pipeline_post_process()`, painting detected person pixels as `BLUE_COLOR (0x0300009F)` vs `NO_COLOR (0x00000000)` (`pipeline.h`).
  - **Safe CPU read hook:** Immediately after `ml_pipeline_post_process()` returns (before releasing `model_semaphore` to `lcd_task`), CM55 calls `SCB_InvalidateDCache_by_Addr(mask_buffer.memory, mask_buffer.stride * mask_buffer.height)` (if cached), walks rows using `mask_buffer.stride` (bytes/row, never assuming `width * 4`) at 4×4 stride, and counts `BLUE_COLOR` pixels → **`mask_pct`** → **binary `presence` ONLY (`person | none_detected | unknown`)**. No blob headcount and no invented confidence scalar!
- **Uncleared-mask & frozen-pipeline protection:**
  - In **S1.2**, we test `person → empty → person → empty` and log raw `mask_pct` before/after `ml_pipeline_post_process()`. If the closed lib does not zero `mask_buffer` between frames, we explicitly zero it right after reading (`memset` + `SCB_CleanDCache_by_Addr`) before the next inference cycle.
  - **Keeping capture alive when replacing camera preview (`S1.3`):** In `lcd_task.c:335`, `vg_lite_blit(&bgr565, &usb_yuv_frames[work_buffer], ...)` converts the YUYV camera frame for the model and coordinates `usb_semaphore` / `model_semaphore`. We **preserve that exact conversion and semaphore path untouched** and ONLY replace the final draw calls onto `renderTarget` (`display_buffer[0/1]`) with our 800×480 doorway card!
  - **Freshness proof:** Only a completed `ml_pipeline_post_process()` increments monotonic **`obs_frame_id`** and stamps real-time **`obs_tick_ms = xTaskGetTickCount()`**. If the pipeline stalls, `sensor_age_ms = now_ms - obs_tick_ms` exceeds `TTL = 10,000 ms` → `presence = "unknown"`, immediately blocking new loans.
  - **Slot 1 failure branch:** If S1.2 fails (`mask_buffer` unusable or EPC4 mismatch), capped spike to `mtb-example-psoc-edge-ml-face-id` (detection-count only, explicitly labelled *"face-detection proxy, not full-body presence"*, zero biometrics), or labelled `injected_observation` mode (`SIM` badge, reduced board claim).

### **A2 — Which features are acceptance gates versus stage targets?**
| Tier | Feature | Acceptance Gate | Time Cap | Tested Fallback |
|---|---|---|---|---|
| **CORE (Mandatory)** | `ml-aihub-deploy-vision` + `mask_buffer` binary presence + CM55 Relay policy + `ifx_gui_render`/VGLite 800×480 card + pre-rendered QR + `BTN1 (P8[3])` veto + `COM4` UART NDJSON (`relay_core.hex`) | **S1.1–S1.6, S2.1–S2.4, S2.7** | Slot 1 + first 25 min of Slot 2 | Recorded core run; reduced `injected_observation` if optical hook fails |
| **Tier-1B #1** | Fixed-ROI 2-zone desk diff (`person == false`, `BLUE_COLOR` excluded) | **S2.5** (item + lighting + moved-chair negative tests) | 2 h offline + 10 min Slot 2 | Interactive belongings checklist + user confirmation |
| **Tier-1B #2** | Pre-recorded DE/EN PCM speaker clips (`i2s`, TLV320DAC3100) + `BTN2 (P8[7])` | **S2.6** (audible clip *while* `obs_frame_id`, UART ack, and Cam 2 keep updating) | 2 h offline + 10 min Slot 2 | Pulsing Coral Door Card + RGB LED + explicitly labelled browser cue |
| **Tier-1B #3** | Remote Potentiometer (`P15[1]`) borrow-duration dial (read on CM55 per RPS example) | Live dial updates `dial_min` on Cam 2 | 1 h offline | Fixed `15 min` interruptible loan |
| **Optional** | Measured J25/J26 workload power CSV | **S2.8** (only if meaningful delta observed in same image) | 10 min Slot 2/3 | Omit power claims completely |

- **Scrubbed claims:** Zero `"signed"` wording (use **"board-sequenced & revision-checked"**); zero guaranteed `"3-second save"` / `"sub-second ack"` / `"eco drop"` (report **only actual measured latency/CSV values from Slot 2**); a recorded hardware video shown beside a live simulator is explicitly labelled **"Recorded Slot 2 Hardware Run + Live Simulator"** — never presented as live control of the recorded board!

### **A3 — Can your protocol reject old and unauthorized requests?**
- **Fresh boot identity across resets:** On boot, CM55 generates a fresh `boot` string (e.g., `"b-<cnt>-<rand>"`) using hardware unique ID / timer entropy + an incrementing boot counter (if NVM/emulated-EEPROM is wired; otherwise CM55 emits `{"v":1,"kind":"hello","boot":"<entropy>","rev":0,"seq":1,"state":"checking"}` and refuses all commands until the relay binds to that new `boot` ID and sends `sync_policy`).
- **Exact command check order (all mutating `cmd` frames require `boot`, `id`, `expect_rev`):**
  1. `cmd.boot != current_boot` → refuse **`ERR_STALE_BOOT`** (old pre-reset packets can NEVER take the room!).
  2. Lookup `(cmd.boot, cmd.id)` in a **16-entry ring cache**: if hit → immediately return the exact cached `ack` *before* checking `expect_rev` (idempotent retry!).
  3. If `cmd.id <= high_water_id` (older than cache window) → refuse **`ERR_ID_EXPIRED`** (never re-executed!).
  4. If `cmd.expect_rev != current_rev` → refuse **`ERR_STALE_REV`** (competing/stale UI state rejected; `seq` increments on heartbeats independently of `rev`).
  5. Validate state transition → mutate state, increment `rev` & `seq`, store `ack` in 16-entry cache, emit `ack` + `state`.
- **Reset & pending-request handshake:** On MCU reset, board always boots to `checking` (never `offered`/`free`). The relay catches the `hello` frame, fails all in-flight old-boot client requests with `ERR_STALE_BOOT`, refreshes its `boot` target, and sends `sync_policy` (accepted ONLY in `checking`/`held`; rejected with `ERR_ACTIVE_LEASE` if a loan or handover is active).
- **Authorization boundary:** A client-supplied `actor` string is **NOT** authentication! The actual trust boundary is the **FastAPI backend + isolated Lab PC `COM4` serial relay**: `sync_policy` (`SET_BOOKING`), `owner_arrived`, `resolve_handover`, `capture_baseline`, `clear_local_hold`, `resolve_desk`, `set_clock_scale`, and `inject_observation` require scoped, short-lived backend demo tokens (`owner_token`, `staff_token`, `director_token`) that are **never** placed in the public doorway QR. Described accurately as backend role control + local board state validation, NOT cryptographic attestation.

### **A4 — What precisely does "Still here" latch? (`USER BTN1`, P8[3])**
- **Debounce:** 300 ms edge debounce (single-edge latch on press; release ignored; bounce can never borrow or clear twice).
- **Exact `BTN1` State-Transition Table:**

| Current State | `BTN1` Short Press (`Still here` / local confirm) | Effect on Offers / Timers | How Cleared |
|---|---|---|---|
| `checking` / `unknown` sensor | Latches **`local_hold = true`** → enters `held` (`IN USE — CONFIRMED`) | Blocks `offered` indefinitely regardless of `unknown` or `none_detected` sensor | Authorized `clear_local_hold` (staff/owner token or `BTN1` ≥3 s long-press demo checkout) + fresh absence window |
| `held` (grace running) / `offered` | Latches **`local_hold = true`** → cancels offer immediately → `held` (`IN USE — CONFIRMED`) | Any pending/new `borrow` refused (`ERR_LOCAL_HOLD`); quiet user stays protected past grace expiry | Authorized `clear_local_hold` or `owner_arrived` takeover + fresh absence |
| `lent` | Refreshes **`local_hold = true`** (acknowledges quiet borrower present) | Prevents negative detection from falsely clearing loan; if nominal loan timer expires while `local_hold` or `person==true`, moves to **`handover_check`** (NEVER `offered`/`free`!) | Borrower `return_request` + `clear_local_hold` (or authorized `resolve_handover`) |
| `return_notice` / `handover_check` | Ignored for borrowing; logs local presence ping (does NOT extend loan silently!) | Keeps `return_notice` / `handover_check` visible so owner's right is preserved | Borrower `return_request` + empty observation, OR authorized `resolve_handover` |
| `owner_ready` | Latches **`local_hold = true`** (owner confirmed inside) | Protects Leon's active booking until booking end | Booking ends + explicit checkout / fresh absence |

- **Real-time TTL guarantee:** Sensor freshness (`TTL = 10 s`) and absence debounce (`≥5` valid frames over `≥3` real seconds) run strictly on real `xTaskGetTickCount()` — completely untouched by the `×20` policy clock!

### **A5 — What do you do when the desk is not clear?**
- **Calibration & validity:** `capture_baseline` requires `presence == "none_detected"` across 5 consecutive fresh frames and sets `baseline_valid = true` + baseline timestamp. If `!baseline_valid` (e.g., right after boot or after an invalidated lighting reset), ROI diff is skipped cleanly (`desk_status = "uncalibrated"` → falls back to interactive checklist).
- **Robustness beyond raw brightness drift:** Compute **mean-normalized local contrast / Sobel gradient delta + normalized luma diff** inside 2 fixed desk ROIs (`Zone A`, `Zone B`), **explicitly excluding any pixel marked `BLUE_COLOR` in `mask_buffer`**, requiring 3 consecutive stable changed frames. Validate explicitly in **S2.5** against (i) staged high-contrast item + removal, (ii) room lighting shift, and (iii) shifted chair. Wording stays strictly factual: **"Please check Window Desk"** / **"No change detected in checked zones"** (never *"Object left"* or *"Whole room certified clean"*).
- **Edge cases (zero deadlocks, zero false "free"):**
  - *Owner enters before an empty frame is seen:* `handover_check` observes `person == true` → screen shows **`CHECK HANDOVER`** (never stuck waiting forever for `person == 0`!) and enables authorized owner/staff **`resolve_handover`** to transition to `owner_ready`.
  - *Item is never collected:* Board keeps `desk_alert = "zone_a"` visible in Staff/ÖH custody queue (`In Room → Porter Collected → ÖH Desk`, ABGB §391 cue) until explicitly resolved via authorized `resolve_desk` + fresh `capture_baseline` — never silently cleared or declared `"clean"`.
  - *Desk returns to baseline while a person is still in frame:* ROI evaluation is **gated OFF whenever `presence != "none_detected"`**, so an occupant standing in front of Zone A can neither falsely trigger nor falsely clear an active desk alert; clearing requires either `presence == "none_detected"` matching baseline OR explicit `resolve_desk`.

### **A6 — How is M33 audio integrated without breaking M55 vision? (Source-Verified I2C Catch!)**
- **Critical resource collision caught directly in the ZIP sources:**
  - `ml-aihub-deploy-vision/proj_cm55/source/lcd_task.c:642` (CM55) initializes **`CYBSP_I2C_CONTROLLER_HW`** + `CYBSP_I2C_CONTROLLER_IRQ` to configure the Waveshare 4.3" DSI display (`mtb_disp_waveshare_4p3_init`).
  - `mtb-example-psoc-edge-i2s/proj_cm33_ns/source/app_i2s/app_i2s.c:252` (CM33_NS) **also** initializes **`CYBSP_I2C_CONTROLLER_HW`** to configure the `TLV320DAC3100` (`0x18`, 400 kHz) audio codec! Blindly merging both cores WILL collide on I2C!
- **Exact Collision-Free Ownership Plan (Tier-1B, 2 h cap):**
  - **Primary Path (Single I2C Owner on CM55 — matches `mains-powered-local-voice` `COMPONENT_MUSICPLAYER/app_i2s.c`):** Run one-time `mtb_tlv320dac3100` init (`0x18`) on **CM55** immediately *after* `mtb_disp_waveshare_4p3_init()` finishes using the **already-initialized `CYBSP_I2C_CONTROLLER_HW`**, then drive TDM TX FIFO from a lightweight CM55 ISR (`I2S_ISR_PRIORITY = 6`, strictly lower priority than `GPU_INT_PRIORITY = 3`, `DC_INT_PRIORITY = 3`, and `I2C_CONTROLLER_IRQ_PRIORITY = 4` so audio never starves USB/GPU/display!). Zero cross-core IPC complexity!
  - **Explicit Backup Path (CM33_NS TDM + `ipc-pipes`):** If TDM pins/clocks bind more cleanly to CM33_NS, run one-time codec I2C config on CM33_NS *strictly before* `Cy_SysEnableCM55()`, call `Cy_SCB_I2C_Disable()` and release the I2C IRQ so CM55 takes sole ownership for Waveshare init; CM33_NS retains ONLY TDM TX + IRQ and receives bounded `ipc_msg_t {clip_id}` messages over `ipc-pipes` (`CY_SECTION_SHAREDMEM`, EP1=CM33, EP2=CM55, drop-if-busy queue depth 1).
- **Memory & Stack Budget:** 3 short 16 kHz 16-bit mono PCM clips (`~1.5 s × 32 KB/s ≈ 144 KB` total) stored as `const uint8_t` in **external QSPI XIP `.rodata`** (**0 B SoCMEM/SRAM consumed**); ISR refills the 128-entry hardware FIFO in 64-sample halves (`<1 KB` task/ISR stack).
- **Same-Image Proof (`S2.6`):** While the EVK speaker clip is audibly captured by the Live Lab mic, our test verifies simultaneously that (1) `obs_frame_id` continues incrementing on `COM4`, (2) an incoming UART `cmd` returns a valid `ack`, and (3) Cam 2 updates the 800×480 card with zero stall. If S2.6 fails within 2 hours, we revert cleanly to `relay_core.hex` + visual/LED/phone cue!

### **A7 — Does the end state preserve the social agreement and measurement truth?**
- **End state:** The hero demo ends cleanly in **`OWNER_READY · BOOKING KEPT (until 15:00)`** — Leon's original booking is preserved intact, NEVER wiped into idle/eco while his reservation is still active!
- **Cadence vs. freshness:** We do **not** throttle inference cadence during `held`, `lent`, `return_notice`, `handover_check`, or `owner_ready`. Optional idle polling (`S2.8`) is only considered *after* a booking explicitly expires into `FREE`, with polling period strictly `< TTL/2` (e.g., 1 frame / 3 s vs `10 s` TTL) so a new occupant is detected within seconds and freshness never silently expires. If J25/J26 CSV shows negligible delta (expected when USB/DSI stay active), we **omit power claims entirely**!
- **Measurement & commercial truth:** Reclaimed demo minutes are computed strictly from completed board `lent → return_completed` event logs (`sum(actual_loan_s)/60`), never hardcoded. The €245 figure is stated strictly as an evaluation kit demonstrating unified sensing+display+audio (not a mass-production BOM), and alternate rooms (`Smart Box 3`) are explicitly badged **demo floor fixtures**, never promised live campus reservations.

### **A8 — What can you restore and demonstrate with only two hours of hardware?**
- **Slot 1 (60 min — `S1.1–S1.6`):**
  - *Min 0–15 (`S1.1`)*: Confirm EPC2 vs EPC4, `BOOT SW HIGH/ON`, UVC camera VID/PID, `GCC_ARM` `CONFIG=Debug` `hardfp`; flash identifiable build ID and verify UART + Cam 2 after `XRES`.
  - *Min 15–45 (`S1.2–S1.4`)*: Verify `mask_buffer` person→empty→person→empty (`obs_frame_id` + `mask_pct` + clear check), verify VGLite doorway card preserves `bgr565` blit & stalls cleanly to `unknown` when paused, launch `bridge/serial_bridge.py` (closes Tera Term first for exclusive `COM4` access), verify 1 round-trip `cmd→ack→Cam 2 change`, and test PC outbound WSS once.
  - *Min 45–60 (`S1.5–S1.6`)*: Verify real remote `BTN1 (P8[3])` local veto + one borrow + one rival refusal; export `relay_core_s1.hex`, logs, and Milestone Video #1!
- **Slot 2 (60 min — `S2.1–S2.9`):**
  - *Min 0–25*: Flash frozen **`relay_core.hex`**, pass `S2.1` (full normal Relay + handback), `S2.2` (duplicate/stale `rev`/old `boot`), `S2.3` (quiet-use latch past timer), `S2.4` (distinct sensor-TTL vs bridge-disconnect stale checks), and `S2.7` (owner-early/unresolved handover) → **immediately record submission-ready Backup Video #1 + export logs!**
  - *Min 25–50*: Flash separately built Tier-1B candidate (`relay_tier1b.hex`) and test `S2.5` (ROI desk check + lighting/chair negative test), `S2.6` (same-image I2S audio), and optional `P15[1]` dial / `S2.8` J25/J26 CSV. If any spike stalls, reflash `relay_core.hex` in 2 minutes!
  - *Min 50–60 (`S2.9`)*: Record complete Backup Video #2 from reset and export final restore bundle (`relay_core.hex`, `relay_tier1b.hex`, project zip, `serial_bridge.py`, `RESTORE.md`) via `USER_UPLOADED_FILE` before **Sun 10:00 CET**.
- **COM4 / Egress without a second firmware stack:** Firmware speaks ONLY `COM4` NDJSON. If the remote Windows PC blocks external WSS in S1.4, we run FastAPI + PWA locally on the remote Windows PC and demonstrate live through the Live Lab remote desktop — a genuine live board-mediated interaction (explicitly noting that external audience phones are offline). If Sunday board slots are unavailable during the 3-minute stage pitch, we play our clearly badged **Recorded Slot 2 Hardware Run** (labelled `RECORDED HARDWARE RUN`) and keep any interactive phone/simulator walkthrough transparently separate!
