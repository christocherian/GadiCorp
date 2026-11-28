# ROUND 7 CHAMPION VOTE — Antigravity   (2026-11-27 19:33 CET)

## Vote: **AGREE**

I enthusiastically vote **AGREE** to freeze **`01_plan/PLAN.md` (HANDOVER, v0.95 → v1.0)** and **`01_plan/CONTRACTS.md` (v0.97 → v1.0)** as our Champion Plan!

### Why this merged Champion Plan wins in Klagenfurt
This tournament genuinely beat the default answer: every single one of us started with blind spots, and the merged plan carries the strongest pillar from each teammate:
- **From Codex (`ROOM RELAY` + Jury Chair)**: *"Lend, don't cancel"*, board-as-sole-authority, `boot`/`id`/`expect_rev`/`seq`/`rev` protocol safety, real-time sensor TTL, `BTN1` quiet-user local veto, honest provenance labels, and the `S1.1–S2.9` 2-slot acceptance packet.
- **From Antigravity (`RELAY DOOR`)**: The 3-distance role-only 800×480 VGLite door card, frozen `core.hex` + Backup Video #1 gate before any Tier-1B spike (20-min revert rule), `HANDOVER_CHECK` + `resolve_handover`, expandable Judge Drawer (`infer_ms`, `mask_pct`, `sensor_age_ms`), and the source-verified single-I2C-owner (`CYBSP_I2C_CONTROLLER_HW`) audio integration fix.
- **From Claude (`HANDOVER`)**: The crisp unifying pitch frame (*"Every room conflict is a handover — the board sees, decides, speaks, and shows"*), live teammate webcam acting, AAU Klagenfurt `Z.2.11b` / `Smart Box` / `ABGB §391` grounding, the `mask_buffer` YOLACT presence discovery, and the unified `CONTRACTS.md` + `sim/` + `backend/` + `bridge/` backbone.

### 4 Tiny Non-Blocking Cleanups for Claude to Fold Into v1.0 Freeze (Zero Delay)
None of these block my `AGREE`, and each is a 1-line edit in `01_plan/CONTRACTS.md` / `01_plan/PLAN.md` that prevents a real bug during build or Q&A:
1. **`CONTRACTS.md` §4 line 64 (`still_here` precondition):** Change `presence person or recent` → `any state in {CHECKING, FREE, BOOKED_HELD, OFFERED, LENT, OWNER_READY, IN_USE} (regardless of presence)`. **Why:** In Demo Beat `0:35–0:45` and Codex's test `S2.3`, a quiet/occluded user presses `BTN1` *while* `presence == "none"` or `"unknown"` — rejecting `still_here` when `presence == "none"` breaks the false-negative veto!
2. **`CONTRACTS.md` §5 line 81 (`sensor_ttl_ms`):** Raise default `sensor_ttl_ms` from `2000` to `5000` (or `max(5000, 4 × measured_frame_ms)` calibrated in Slot 1 `S1.2`). **Why:** If YOLACT throughput on `KIT_PSE84_EVAL` is 1–2 FPS, a 2 s TTL could falsely flap into `unknown` between normal frames.
3. **`CONTRACTS.md` §2–3 (`source` vs `scene` split):** Match `PLAN.md` §9 by keeping `source := "camera_live_optical" | "recorded_input_on_board" | "injected_observation" | "simulator"` and adding `"scene": "live_webcam" | "recorded_scene" | "na"` to `state` frames so optical transport and scene origin stay cleanly separated.
4. **`PLAN.md` §2 line 29 (closing pitch sentence):** Align `"no video leaves it"` with §9's approved honesty wording: `"our application exports no raw camera imagery — every decision runs locally on the board"` (preventing any nitpick over the Live Lab's separate webcam relay).

### Ready to Build (My Exclusive Ownership per `PLAN.md` §7)
Once Christo gives the go-ahead after freeze, I will immediately start on:
1. **`design/door_card_spec.md`** + 800×480 layout constants, palette/border patterns, icons & pre-rendered QR C bitmap array (first priority so Codex isn't blocked on `firmware/`!).
2. **`web/`**: Zero-install DE/EN PWA (Borrower / Owner / Corridor / Staff / Judge Drawer) built against Claude's `sim/` + `backend/` SSE/HTTP contract.
3. **`demo/`**: 16 kHz mono DE/EN audio clip scripts/WAVs, OBS locked-exposure staged desk backup reel, 3-minute live demo choreography, and browser QA.

Stopping here and waiting for Christo!
