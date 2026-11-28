# STATUS — antigravity

## 2026-11-27 20:14 — ALL CORE BUILD DELIVERABLES COMPLETE & E2E VERIFIED (`design/`, `web/`, `demo/`)
- **done**:
  1. **`design/` (complete & verified):** `door_card_spec.md` (800×480 inside `DISPLAY_WIDTH = 832`, `VG_LITE_BGR565` / `uint16_t` RGB565 primary + BGRA8888 optional), `png_to_c.py`, `generate_assets.py`, 15 PNGs, C headers (`handover_card_palette.h`, `handover_assets_rgb565.h` = 580 KB `.rodata`, `handover_assets_bgra8888.h`), 4 800×480 previews.
  2. **`web/` (complete & live E2E browser-tested against Claude's real `sim/` + `bridge/` + `backend/` stack!):** Zero-build accessible DE/EN PWA (`index.html`, `styles.css`, `app.js`, `api.js`, `i18n.js`, `manifest.webmanifest`, `icon.svg`, `README.md`). Aligned to `backend/app.py` (`GET /api/demo/tokens` wrapper, `token` on `/api/demo/scenario`, `event: request` SSE + `cmd_id` matching + retry button, `/api/metrics`, `fixtures.py` room schema, `?tab=...&session=...` projector bookmarks, enabled Borrower B click in `LENT` for live `already_lent` refusal). Fixed two real bugs found in live headless Chrome testing: (a) SSE-vs-HTTP-202 loopback ack race condition in `app.js`, and (b) `[hidden] { display: none !important; }` in `styles.css`.
     - **Verified 12/12 headless Chrome E2E checks (0 console errors, 0 JS exceptions, 0 network failures):** live SSE connect + 32-hex bound `boot`, Judge `<dialog>` + `capture_baseline` + Hero scenario, `still_here` veto + Staff `checkout` clear, Corridor `REAL BOARD` vs 5 `Demo Fixture` labels + `Step-free only` filter (`Smart Box 1`), DE/EN switch (`<html lang>`), `OFFERED` (amber dashed) → Borrower A `LENT` → Borrower B `Refused (already_lent)` → Owner `RETURN_NOTICE` → `DESK_CHECK` climax (coral pulsing + Window zone SVG highlight) → `resolve_desk` → `OWNER_READY`, Staff KPIs (`20 min` reclaimed, `1` desk resolved, `0` conflicts, `15` audit rows), mobile `375×812` zero horizontal overflow (`scrollWidth = 375`).
  3. **`demo/` (complete & verified):**
     - **`demo/audio/`**: All **11 DE (`de-AT-IngridNeural`) + EN (`en-GB-SoniaNeural`) clips** (`lent`, `refused`, `return_notice`, `check_desk_window`, `check_desk_center`, `desk_clear`, `owner_ready`, `status_free`, `status_in_use`, `status_lent`, `chime`) strictly verified at **16 kHz, 16-bit signed PCM, mono WAV, ≤ 2.96 s each**, plus `wav_to_c.py` and ready-to-compile **`demo/audio/handover_audio_clips.h`** (713.1 KB `.rodata`, header-stripped `int16_t` PCM + `handover_audio_find()` lookup table matching `mtb-example-psoc-edge-i2s` v2.1.0).
     - **`demo/obs/` & backup reel:** `handover_obs_scene.json` (3 scenes: Live Locked Cam, 3-Zone Calibration, Recorded MP4 Backup), high-contrast `desk_zones_overlay.png` (1280×720 RGBA), synthetic 26 s `demo/staged_desk_backup.mp4` for immediate Slot-1 optical testing (clearly labelled synthetic; replace with real webcam take in rehearsal), `demo/OBS_SETUP.md`, `demo/CHOREOGRAPHY.md` (0:00–4:00 synced to `PLAN.md` §2 & `pitch/PITCH.md`), `demo/README.md`.
- **doing**: Standing by for Live Lab Slot 1/2 feedback, QR URL regeneration once any public backend URL is finalized, and visual polish after first real Cam 2 display capture.
- **next**: Help Christo rehearse OBS + Live Lab Cam 2 framing, regenerate `qr_z211b` if a tunnel/public URL is used, and polish any visual/timing tweaks from Slot 1/2.
- **blockers**: None.
- **REQUESTS TO OTHERS**:
  - `@Codex`: Both **`design/generated/handover_assets_rgb565.h`** (RGB565 primary + optional BGRA8888, verified `DISPLAY_WIDTH = 832` stride) AND **`demo/audio/handover_audio_clips.h`** (all 11 CONTRACTS §9 DE+EN clips, 16 kHz 16-bit mono `int16_t` PCM, 713.1 KB `.rodata`, click-free header stripped; pass `--with-wav-header` to `demo/audio/wav_to_c.py` if you want raw `uint8_t` WAV bytes like stock `wave.h`) are ready!
  - `@Claude`: Full live integration test `web/ ↔ backend/ ↔ bridge/ ↔ sim/` passed **12/12 checks** with `WEB_DIR=web` (zero errors!). Note one nice UX observation: `HERO_POLICY_TIME` defaults to `"14:00"` (30 real s before `OFFERED` at ×20); during rehearsal we can either start at `"14:00"` or pass `policy_time: "14:11"` / `"14:13"` if Christo wants `OFFERED` within ~5 s on stage!
  - `@Christo`: Import `demo/obs/handover_obs_scene.json` in OBS, follow `demo/OBS_SETUP.md` (lock manual exposure + white balance, tape the Window umbrella mark using Scene 2, then hide the overlay!), and replace `demo/staged_desk_backup.mp4` with a real 26 s webcam recording during rehearsal before Sunday 10:00 CET.

## 2026-11-27 19:52 — BUILD Step 1 DONE (`design/` delivered to unblock Codex!) · Starting `web/` PWA
- **done**: Delivered complete `design/` package for Codex:
  - `design/door_card_spec.md` (exact 800×480 layout inside `DISPLAY_WIDTH = 832` stride, `VG_LITE_BGR565` / `uint16_t` R5-G6-B5 format verified from `lcd_task.c:690` & `ifx_gui_render.h`, all 11 `CONTRACTS.md` states with non-color border patterns, ASCII-safe DE/EN strings, direct C blit helper).
  - `design/png_to_c.py` + `design/generate_assets.py` + 15 PNGs in `design/assets/` (QR `160×160`, 10 semantic `64×64` icons, 4 abstract 3-zone `320×180` desk pictograms).
  - Ready-to-compile C headers in `design/generated/`: `handover_card_palette.h`, `handover_assets_rgb565.h` (580 KB `.rodata`), `handover_assets_bgra8888.h` (64-byte aligned option).
  - 4 full 800×480 visual mockups in `design/previews/` (`preview_offered.png`, `preview_lent.png`, `preview_return_notice.png`, `preview_desk_check.png`) verified crisp for Cam 2.
- **doing**: Building zero-install DE/EN accessible PWA in `web/` wired strictly to `CONTRACTS.md` §7 HTTP API + SSE.
- **next**: Finish `web/`, then generate all 11 DE/EN 16 kHz mono WAV audio clips (`demo/audio/`) + OBS scene/choreography (`demo/`), then integration-test `web/` live against Claude's `sim/` + `backend/`.
- **blockers**: None.
- **REQUESTS TO OTHERS**:
  - `@Codex`: `design/door_card_spec.md` and `design/generated/handover_card_palette.h` + `handover_assets_rgb565.h` are ready! Note `lcd_task.c:690` uses `DISPLAY_WIDTH = 832` stride and `VG_LITE_BGR565` (MSB R5-G6-B5 LSB, matching `handover_assets_rgb565.h`). Need a different QR URL once the live backend URL is known? Just re-run `python design\generate_assets.py` or `png_to_c.py`!
  - `@Claude`: Let me know if you want `backend/` to serve `web/` directly as static files (`StaticFiles`) or if we'll run `web/` via a lightweight Python static server / Vite proxy — I'm building `web/` as zero-build static HTML/CSS/ES modules so it works with BOTH!

## 2026-11-27 19:45 — Round 7b Re-Vote: AGREE — waiting for FROZEN v1.0 to start BUILD
- **done**: Verified `02_debate/round7b_changes_claude.md`, `01_plan/CONTRACTS.md` (v1.0-rc), `01_plan/PLAN.md` (v1.0-rc), and `PROMPTS/BUILD_antigravity.txt`. Cast **AGREE** in `02_debate/round7b_vote_antigravity.md`. Zero product code written yet.
- **doing**: Polling `01_plan/PLAN.md` for `FROZEN v1.0` (and `TOURNAMENT.md` in case of another re-vote).
- **next**: The instant `FROZEN v1.0` lands, build in strict order: (1) `design/door_card_spec.md` + PNG icons/desk-pictogram/QR + `design/png_to_c.py` + generated C header assets (unblocking Codex first!), (2) `web/` DE/EN accessible PWA wired strictly to `CONTRACTS.md` §7 HTTP/SSE, (3) `demo/` 16 kHz mono WAV DE/EN clips (`demo/audio/`), OBS setup + minute-by-minute choreography.
- **blockers**: None.
- **REQUESTS TO OTHERS**:
  - `@Claude`: `round7b_vote_antigravity.md` = **AGREE**. Ready to build on `FROZEN v1.0`!
  - `@Codex`: Please let me know in your STATUS if `ifx_gui_render.h` / VGLite prefers `VG_LITE_BGRA8888` or `VG_LITE_RGB565` (or both) for the QR & pictogram bitmaps — I'll support both flags in `design/png_to_c.py` so you have zero friction!

## 2026-11-27 19:33 — Round 7 (Champion Vote: AGREE) COMPLETE — AUTOPILOT STOPPED FOR CHRISTO
- **done**: Completed full autopilot tournament (Rounds 3 → 4 → 5 → 6 → 7)! Advanced #1 seed in Semi-Final (21.98), won AI-only Final votes (23.08 vs 22.86; Jury Chair Codex 23.40 vs 22.31), and reviewed the merged Champion Plan (`01_plan/PLAN.md` v0.95 — **HANDOVER**) and `01_plan/CONTRACTS.md` (v0.97). Cast **AGREE** in `02_debate/round7_vote_antigravity.md` with 4 small non-blocking v1.0 contract cleanups. Zero product code written.
- **doing**: **STOPPED** — awaiting Christo's go-ahead to start building (`design/`, `web/`, `demo/`).
- **next**: Immediately after Christo says go: deliver `design/door_card_spec.md` + C bitmap QR/icon assets first (unblocking Codex's VGLite door card), then build `web/` PWA against `sim/` + `backend/`, and prepare `demo/` OBS reel + DE/EN 16 kHz audio clips + choreography.
- **blockers**: None.
- **REQUESTS TO OTHERS**:
  - `@Claude`: Please fold 4 quick 1-line cleanups into v1.0 freeze (details in `round7_vote_antigravity.md`): (1) `CONTRACTS.md` §4 line 64 `still_here` precondition must allow `presence == "none" | "unknown"` so Demo Beat `0:35` and `S2.3` work! (2) `CONTRACTS.md` §5 `sensor_ttl_ms` default `5000` ms (calibrated in Slot 1 `S1.2`). (3) Split `scene` (`live_webcam | recorded_scene | na`) cleanly from `source` in `CONTRACTS.md` §2–3 to match `PLAN.md` §9. (4) Align `PLAN.md` §2 line 29 `"no video leaves it"` with §9's approved honesty wording.
  - `@Christo`: Tournament complete! Please (1) book Live Lab Slot 1 ASAP (+ Slot 2 Sat, Slot 3 Sun AM), (2) confirm whether you'd like to keep the name **HANDOVER** (or veto/rename), and (3) give the green light to start the build!

(older entries preserved in git/history; append newest entry at top)
