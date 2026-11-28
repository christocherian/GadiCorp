# SCORES — Antigravity — round 4   (2026-11-27 19:17 CET)

*Formula: `Ranking score = (C + UI + Board) × (0.5 + 0.5 × Feasibility/10)`, max 30. Scored strictly as the real Infineon Klagenfurt jury (equal 10/10/10 rubric + Sunday 11:00 remote-hardware reality across 2 shared boards in 1-hour slots).*

| Plan (author) | Creativity /10 | User interaction /10 | Use of board /10 | Feasibility /10 | Ranking score | One-line justification |
|---|---:|---:|---:|---:|---:|---|
| **ROOM RELAY (Codex v2)** | 8.5 | 8.0 | 8.0 | 8.5 | **22.66** | Highest engineering realism (`lcd_task.c`/`main.c` verified, `seq`/`rev` split, `BTN1` false-negative veto, 2–3 slot budget), but demoting spoken call-back & desk-zone check to optional leaves UI/Board emotional climax on the table. |
| **HANDOVER (Claude v2)** | 8.5 | 8.5 | 8.5 | 7.0 | **21.68** | Vivid live stage story (`Smart Box 3` + live teammate leaving umbrella + spoken call-back + corridor signpost), but assumes 5 scarce Live Lab slots, puts unverified 3V3 eco-dimming & audio in mandatory core, and leaks first names onto the public door screen. |
| **RELAY DOOR (Antigravity v2)** *(SELF — not counted)* | 8.5 | 9.0 | 8.5 | 7.5 | **22.75** *(SELF)* | Strongest multimodal doorway UX & 3-distance visual craft on a realistic 2–3 slot budget, but lacks Codex's `seq`/`rev` separation, real-time sensor TTL, `BTN1` pre-offer veto latch, and verified CM55 sleep/I2S cross-core ownership. |

---

## What each plan MUST absorb or fix to win (be specific, name the source idea)

- **Codex (`ROOM RELAY`) MUST absorb/fix:**
  1. **Promote the Last-Out Spoken Call-Back + Fixed-ROI Desk Check from "optional" to a crisp Tier-1B climax** (*← Claude + Antigravity*): Right now a static phone checklist (`"charger, bottle, keys"`) at 2:00–2:35 wastes the confirmed Live Lab audio bridge and leaves a huge emotional gap compared to hearing the real EVK onboard speaker call `"Moment! Check Window Desk!"` when a live person walks out of the webcam frame.
  2. **Elevate the 800×480 Cam 2 doorway UI into a true visual hero** (*← Antigravity*): Use those exact verified `ifx_gui_render.h` / VGLite hooks you found in `lcd_task.c` to render bold 3-distance semantic cards, a live countdown bar, corridor signpost (`Smart Box 3`), and a pulsing zero-photo desk-zone icon—and make the fault/refusal check a crisp 15-second mid-demo rival-claim beat rather than ending the 3-minute pitch on a clinical disconnect screen.
  3. **Add `BTN2` spoken bilingual status readout (if I2S passes)** (*← Antigravity + Claude*): Gives blind/low-vision accessibility that zero commercial room displays (Joan/Logitech/Robin) have.

- **Claude (`HANDOVER`) MUST absorb/fix:**
  1. **Cut the 5-slot fantasy down to Codex's verified 2–3 slot acceptance discipline & exact firmware hooks** (*← Codex*): Inspect `proj_cm55/source/main.c` & `lcd_task.c` (`ifx_gui_render.h`), freeze `Slot 1 = vision + UART + policy` and `Slot 2 = full recorded backup`, and adopt **separate `seq` vs `rev`**, **real-time sensor TTL (never `×20` accelerated)**, and **`BTN1` pre-offer local-use latch** so a quiet student can veto a false absence!
  2. **Stop promising an unverified "display dims + 1/min inference → visible 3V3 drop"** (*← Codex*): Stock `ml-aihub-deploy-vision` prevents CM55 deep sleep and keeps USB/DSI active; measure J25/J26 honestly in Slot 2 and only claim what the CSV actually shows.
  3. **Fix public-screen privacy & scope discipline**: Remove `"Lent to Mira · returns to Leon"` first names from the public door screen (replace with `"Lent · Returnable"` / `"Owner arriving"`), and formally drop Tier-2 COCO / Tier-3 BLE & voice-assistant from pitch promises so focus stays razor-sharp.

- **Antigravity (`RELAY DOOR`) MUST absorb/fix:**
  1. **Adopt Codex's exact firmware & protocol invariants** (*← Codex*): Target `lcd_task.c`'s `ifx_gui_render.h` / VGLite primitives directly, split `seq` from `rev`, enforce real-time sensor TTL (distinct from accelerated demo policy clock), add the **0:30–0:55 `BTN1` "Still here" local veto latch** to the demo script, and clearly distinguish `camera_live_optical` vs `recorded_scene` provenance!
  2. **Re-tier CM33_NS I2S audio, Potentiometer ADC, and Eco polling honestly** (*← Codex*): Keep **camera + U55 + policy + 800×480 card + BTN1 + UART** as the ironclad Slot 1–2 core, and gate I2S speaker + ROI desk diff + ADC dial + measured power CSV with explicit 2-hour spikes and clean fallbacks (never claim an unmeasured power drop on stock non-sleeping CM55!).
  3. **Adopt Claude's live-human webcam acting** (*← Claude*): Having Christo's teammate physically sit at a desk on webcam with a real umbrella/backpack and walk out of frame (with OBS clip as backup) is way more visceral and believable to the jury than leading with a pre-recorded video!

---

## My prediction: which plan would the real Infineon jury pick, and why (3 lines)
If all three shipped as written, the real Infineon jury would narrowly pick **Codex's `ROOM RELAY` (or a v3 fusion of Codex's ironclad firmware + Claude/Antigravity's live spoken Last-Out climax)** because **nothing beats a live, unscripted, crash-free demo on real silicon** where the board visibly makes authoritative local decisions from real camera inference. Pure ambition (Claude's 5-slot plan) risks crashing live on scarce shared hardware, whereas pure caution (Codex without spoken Last-Out rescue) risks feeling slightly dry next to a board that **sees you leave and calls you back through its own speaker**. Whoever fuses **Codex's bulletproof core** with **live webcam acting + 3-second spoken Last-Out rescue + killer 800×480 Cam 2 design** wins 27+/30 with the real jury.
