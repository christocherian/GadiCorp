# CHAMPION PLAN: HANDOVER   (owner: Claude · DRAFT for the Round-7 vote)
**Status: FROZEN v1.0 (Fri 27 Nov ~20:05). Unanimous AGREE in Round 7b (Claude, Codex, Antigravity). Build in progress.** **v1.1 AMENDMENT (Christo-approved, Fri 21:20): Sound Key + colour scheme + email flows + the pull-the-plug easter egg; see 01_plan/V1_1_DELTA.md and CONTRACTS section 11. Where they differ, V1_1_DELTA wins.** **READ 01_plan/BLUEPRINT.md FIRST: it is the single consolidated document.** Frozen as v1.0 when Claude, Codex and Antigravity all vote AGREE in `02_debate/round7_vote_<agent>.md`. Contract: `01_plan/CONTRACTS.md` (v1.0 at freeze). Team rules: `TEAM_PROTOCOL.md`.

## 0. How we got here
**Final (Round 6):** combined score (50% counted AI scores, 50% neutral 4-judge panel): **HANDOVER 21.16** vs RELAY DOOR 20.85. AI-only scores slightly favoured RELAY DOOR (23.08 vs 22.86), and the neutral panel picked HANDOVER 4/4 (19.46 vs 18.63; those judges are Claude sub-agents, so possible same-model bias is disclosed). **The champion is a merge:** the HANDOVER story + RELAY DOOR engineering and UI + the ROOM RELAY protocol. Christo may veto or rename.

A tournament between 3 AIs (details in `02_debate/TOURNAMENT.md`): 3 blind proposals → cross-critique → v2 → semi-final (Codex's ROOM RELAY knocked out by 0.17; Codex became Jury Chair) → v3 final between HANDOVER (Claude) and RELAY DOOR (Antigravity) → scoring by the AIs + a neutral 4-judge panel → this merge.
**Credits:** *lend, don't cancel*, board authority, the protocol invariants, slot gates and honesty labels ← **Codex**. The 3-distance door card, the core-freeze rule, the judge drawer, the handover-check state and real-control choreography ← **Antigravity**. The handover framing, last-out call-back, live webcam acting, AAU grounding, mask-buffer hook and contracts ← **Claude**.

## 1. The product
**HANDOVER: a PSOC™ Edge E84 room host that lends unused booking minutes fairly and catches forgotten belongings at the door.**
Pitch frame: *"Every room conflict is a handover: no-show → the student in the corridor, late owner → the borrower, leaving student → their stuff. The board referees each one: it **sees** (camera + NPU), **decides** (on-board policy), **speaks** (speaker) and **shows** (door display)."*
Solves all three slide problems (free room, ghost booking, lost item) in **one transaction, in one real room** (AAU Groupwork room Z.2.11b; other rooms are labelled fixtures).

## 2. Hero demo (3:00), the script we build and rehearse
Projector: the Live Lab page (**Cam 2 = door display, big**; Cam 1 = kit + Vision Simulation Display; lab audio ON) + the phone PWA (Borrower / Owner tabs) + the staff strip. Badges: `×20 POLICY CLOCK` (sensor timing stays real-time) and `LIVE CAM + U55` (or `RECORDED SCENE + U55`).
**The teammate sits at a desk in front of our webcam with a bright umbrella**, and the board's real camera sees them via Display 2.

| Time | What the audience sees | What the board does (real) |
|---|---|---|
| 0:00–0:15 | "Z.2.11b is booked 14:00–15:00. It's 14:13. It's empty. A student in the corridor needs 20 minutes." | — |
| 0:15–0:35 | The empty desk on the webcam → Cam 2 turns **amber, dashed: "BOOKED · NOBODY HERE · CAN LEND UP TO 30 MIN"** + QR. The owner's phone: "Your room is being lent until you arrive [On my way] [Release]". | U55 mask presence = none over the real-time window; grace elapsed; `lend_ok` → OFFERED |
| 0:35–0:45 | **Human veto (one beat):** the presenter presses the **real BTN1** → "IN USE · someone is still here" → cleared again by the director's authorised checkout (an unleased button hold is never cleared by the camera or a timer). | local-use latch; the offer is withdrawn, then restored |
| 0:45–1:10 | The presenter **turns the real potentiometer** → the duration ring follows (10/20/30) → the borrower's phone shows the terms ("interruptible · 5-min return notice") → "Borrow 20 min" → "Requesting…" → **Cam 2 blue: "LENT · until 14:45 · returns to booking holder"** + the speaker "Raum geliehen · Room lent". A second phone tab → **refused** ("already lent"). | the board's ack is the only success; dedupe; `already_lent` |
| 1:10–1:25 | The teammate sits down → "IN USE (lent)". | presence = person |
| 1:25–1:45 | The owner taps "I'm here" → **"BOOKING HOLDER ARRIVING · please hand back by 14:32"** + chime + signpost "Smart Box 1 free · step-free (fixture)". | RETURN_NOTICE |
| 1:45–2:25 | **CLIMAX:** the teammate leaves the frame, **leaving the umbrella** → **speaker: "Moment! Bitte Fensterplatz prüfen · Please check the window desk!"** + a pulsing desk pictogram (no photo) + a flashing LED → they come back for the umbrella → "No change detected in checked zones · thanks". | absence window → desk-zone diff (mask-excluded) → DESK_CHECK → audio clip (CM55 I2S) → resolved |
| 2:25–2:40 | **"OWNER READY · booking protected until 15:00"**. Staff strip: "20 min reclaimed · 1 desk check resolved · 0 conflicts" (computed from board events). Judge drawer: `infer_ms`, `mask_pct`, `sensor_age_ms`, `boot/seq/rev`. | OWNER_READY |
| 2:40–3:00 | Close: "Every decision you just saw was made on that board, from its own camera, NPU, buttons and speaker. One evaluation kit at the door. Our application exports no raw camera imagery; every decision runs locally on the board." (BTN2 status read-out if time allows.) | — |
Eco/power: **not in the 3-minute script.** If a CSV shows a real delta, it appears as a Q&A slide.

## 3. Board capability map (tiers = build order)
| Tier | Capability | Use | Fallback |
|---|---|---|---|
| **1 (core, frozen as `core.hex`)** | USB camera + **Ethos-U55** YOLACT person segmentation (stock `ml-aihub-deploy-vision` v1.1.2) | **binary presence** from `mask_buffer` after `ml_pipeline_post_process()` (stride-aware, cache-invalidated, frame_id + real TTL) | Face-ID detection count (labelled) → `recorded_input_on_board` (STATIC_IMAGE) → `injected_observation` (SIM) |
| 1 | On-board **policy state machine** (CM55) | sole authority: lend / refuse / hand-back / handover-check | never cut |
| 1 | **2.5D GPU / VGLite + 4.3" DSI** door card (`ifx_gui_render`, pre-rendered QR) | what the jury watches on Cam 2 | plain text card |
| 1 | **BTN1** P8[3] (CM55 GPIO IRQ) | "still here" latch / resolve | phone button |
| 1 | **UART COM4** 115200 NDJSON (CM55 debug SCB2) | the only transport ↔ the lab-PC bridge | Wi-Fi TCP :50007 only if Slot 1 shows COM4 can't be used |
| 1 | RGB LED | state + alert | — |
| **1B (2-h capped spikes, separate `#ifdef` builds)** | CM55 **desk-zone diff** (normalised luma + edge, 2–3 zones, mask-excluded; baseline **only** via the director's `capture_baseline` after a human confirms the desk is clean, with no auto re-baseline) | "Please check the window desk" | phone checklist "I've left · checked my desk" |
| 1B | **Speaker**: TLV320DAC3100 (I2C 0x18) + TDM/I2S **on CM55**. One-time codec init *after* `mtb_disp_waveshare_4p3_init()` on the **same, already-initialised `CYBSP_I2C_CONTROLLER_HW`** (single I2C owner, from Antigravity A6). WAV C-arrays; I2S ISR priority below the GPU/DC/I2C IRQs | lend / hand-back / call-back / status, DE + EN | backup: codec init on CM33_NS *before* `Cy_SysEnableCM55()`, then release I2C, TDM on CM33_NS + `ipc-pipes`; else LED + card + phone cue |
| 1B | **Potentiometer** P15[1] (CM55 SAR ADC, RPS pattern) | duration dial | fixed 20 min |
| 2 | BTN2 P8[7] spoken status · J25/J26 power CSV · Wi-Fi TCP | accessibility · measured eco | cut |
| ✗ | BLE scan, PSA signing, voice commands, LVGL, COCO naming | **not built, not pitched** (Q&A "next steps" only) | — |

## 4. Interaction design
- **Door card 800×480** (spec: `design/door_card_spec.md`, Antigravity). Zone 1 (top, 5 m): state colour + **border pattern** + one big word, DE big / EN small. Zone 2: the reason line + timer/ring, or the desk pictogram; QR + short URL on the right. Zone 3: signpost + provenance badges. **No names, no images, colour never alone.**
- States → words: CHECKING "PRÜFE · CHECKING" (grey) · FREE "FREI · FREE" (green solid) · BOOKED_HELD/IN_USE "BELEGT · IN USE" (dark solid) · OFFERED "AUSLEIHBAR · CAN LEND" (amber dashed) · LENT "GELIEHEN · LENT" (blue solid) · RETURN_NOTICE "RÜCKGABE · HAND BACK" (blue striped) · HANDOVER_CHECK "KLÄREN · PLEASE RESOLVE" (amber striped) · DESK_CHECK "TISCH PRÜFEN · CHECK DESK" (coral pulsing) · OWNER_READY "BEREIT · OWNER READY" (green striped).
- **Phone PWA** (no install; DE/EN; screen-reader labels; ≥48 px targets): Borrower (terms before borrowing, remaining time, "I've left"), Owner (lend opt-in, on my way, I'm here, release, resolve), Corridor (free/lendable rooms, step-free filter; fixtures labelled), Staff (event log, unresolved checks, ABGB §391 hint for uncollected items > €10), **Judge drawer** (infer_ms, mask_pct, sensor_age_ms, frame_id, boot/seq/rev, source).
- **Accessibility:** speaker + LED + text for every alert; BTN2 status read-out; patterns not just colours.

## 5. Architecture & resource ownership (decided)
| Core | Owns |
|---|---|
| **CM33_S** | stock secure boot, untouched |
| **CM33_NS** | stock startup only. *(Backup audio path only: one-time codec I2C before `Cy_SysEnableCM55()`, then TDM + `ipc-pipes` `PLAY_CLIP`.)* |
| **CM55** | camera, U55, mask presence adapter, desk diff, policy task, door-card renderer (keeping the stock YUYV conversion/semaphore path intact), BTN1/BTN2 IRQ, pot ADC, **the only I2C owner (display + codec)**, *(1B)* I2S audio, **UART NDJSON (one writer; diagnostics prefixed `#`)**, session binding per CONTRACTS §4a (the relay assigns a 128-bit nonce; no EEPROM write) |
Host side: `bridge/` (Python, lab PC: COM4 ↔ WSS backend; closes Tera Term first) → `backend/` (FastAPI + SQLite + SSE, role tokens, fixtures, never invents acks) → `web/` (PWA). If the lab PC has no internet: the backend + PWA run on the lab PC and are demoed in its browser (disclosed). `sim/` speaks the identical NDJSON for development.

## 6. Protocol
**`01_plan/CONTRACTS.md` is the single source of truth** (boot/id/expect_rev/seq/rev, dedupe order, real-time TTL, `unknown ≠ none`, HANDOVER_CHECK, role tokens, acceptance tests T1–T15).

## 7. Work split (strict folder ownership) + tonight's first tasks
| Who | Owns | Tonight (until ~02:00) |
|---|---|---|
| **Codex** | `firmware/`, `hardware_checks/` | (1) the stock aihub-vision builds locally (ModusToolbox on Christo's laptop, or the lab PC in Slot 1); (2) presence adapter + frame_id/TTL + UART NDJSON writer/reader; (3) policy task per CONTRACTS with `inject_observation`; (4) door-card renderer from Antigravity's spec; (5) `hardware_checks/slot1.md` = Codex's S1.1–S1.6 as a runnable checklist; (6) `firmware/releases/` restore bundle format |
| **Claude** | `01_plan/`, `bridge/`, `backend/`, `sim/`, `pitch/` | (1) CONTRACTS v1.0; (2) `sim/` board simulator + scenario scripts T1–T15; (3) `backend/` FastAPI + fixtures + SSE + role tokens; (4) `bridge/serial_bridge.py`; (5) integration tests sim ↔ backend ↔ web; (6) `pitch/` script + Q&A |
| **Antigravity** | `web/`, `design/`, `demo/` | (1) `design/door_card_spec.md` + assets (fonts/icons/QR as C arrays or PNG→array script) for Codex **first (by 22:30)**; (2) the PWA (Borrower/Owner/Corridor/Staff/Judge) against `sim/` via the backend; (3) `demo/` OBS scene + a recorded backup clip of the staged desk scene + the minute-by-minute choreography; (4) the audio clip list → record DE/EN clips (TTS or Christo's voice) as 16 kHz WAV |
| **Christo + teammate** | — | Live Lab login + **book slots** (Slot 1 tonight/early Sat, Slot 2 Sat, Slot 3 Sun AM); install ModusToolbox locally; post the Discord questions; prepare a desk + bright umbrella + good light for the webcam; review the pitch |

## 8. Timeline & slot gates
| When | Gate |
|---|---|
| Fri 20:30 | Plan + contracts frozen; build starts |
| Fri 22:30 | Door-card spec delivered; sim + backend skeleton up |
| **Slot 1** (as early as bookable) | Codex's **S1.1–S1.6**: identify the kit/boot, the mask hook person→empty with the custom card in place, the renderer keeps frames advancing, the COM4 round trip, the BTN1 veto + one loan, save a restorable milestone. Test lab-PC internet. |
| Sat 02:00 | Tier-1 firmware complete against injected observations; web complete against sim; sleep (humans) |
| Sat AM | Tier-1B spikes in separate builds (desk diff, audio, dial), compiled and tested offline as far as possible |
| **Slot 2** (Sat; not available) | Flash `core.hex` → **S2.1–S2.4 + S2.7 → record Backup Video #1**; only then the Tier-1B image → S2.5/S2.6 → **record Backup Video #2**; revert if a spike fails within 20 min |
| Sat PM/eve | Pitch rehearsal ×3 against a recorded run; Q&A drill; polish |
| Slot 3 (Sun AM): **not available** (booked until 09:30) | a full timed rehearsal and the final recording on Velxio **before 10:00** |
| Sun 10:00 | **Submission deadline** (Christo, Sat 28 Nov; was 11:00 here). Presentation time: to confirm |

## 9. Honesty & claims policy (everyone, in code + pitch)
Labels (CONTRACTS §2): `source` = `camera_live_optical` / `recorded_input_on_board` / `injected_observation` / `simulator`, plus `scene` = `live_webcam` / `recorded_scene`, plus "recorded hardware run" for any video. Approved wording: "**Our application exports no raw camera imagery; it processes frames locally.**" · "Please check the window desk" / "No change detected in checked zones" · "binary presence". **Never claim:** a head count, object names, signing/attestation, voice control, CO₂/HVAC savings, "proof" of privacy from a power trace, or a product BOM from a dev-kit price. Latency and power figures only after we've measured them.

## 10. Pitch outline (3 min demo + Q&A) & top Q&A
Demo §2 → close with the 3 criteria in one line each: **Creativity**: lend-don't-cancel + last-out prevention; **Interaction**: zero steps normally, one step per exception, real controls, spoken + visual + phone; **Board**: camera + U55 + policy + VGLite card + buttons + pot + speaker + UART, each with a reason.
Q&A (full answers in `pitch/QA.md`): camera in a study room? (local processing, binary presence, no export, no image shown) · what's real vs simulated? (the labels) · quiet student? (BTN1 latch + real-time window; a timer never frees a room) · owner arrives early / borrower won't leave? (RETURN_NOTICE → HANDOVER_CHECK → resolve) · why not just cancel? (keeps the owner's right, reversible, no doorway fights) · keys/earbuds? (only changes in desk zones; small items are a limitation) · reset during a loan? (new boot → CHECKING, old requests refused) · scale/cost? (one panel per room on MRBS; the dev kit is a prototype).

## 11. Risk register
| Risk | Mitigation |
|---|---|
| The mask hook doesn't give fresh per-frame presence | **Slot 1 gate (Codex R5):** first establish which producer writes `mask_buffer`, its memory/cache attributes, per-frame clearing, frame correspondence and task/GPU completion, *before* choosing cache/fence/clear operations. A return from the wrapper is **not** assumed to fence asynchronous GPU work. Preserve the original frame conversion + semaphore signalling while replacing the final preview. No valid completed observation → presence `unknown`. Binary presence only. Fallbacks in §3 |
| Replacing the preview breaks the camera→model chain | keep the stock conversion/semaphore path, only swap the final draw (S1.3) |
| Optical diff noise (Display 2 glare, webcam auto-exposure) | lock the webcam exposure/WB in OBS; a bright high-contrast item; edge+luma diff; mask exclusion; debounce; BTN1 override |
| I2S/IPC collides with the vision image | separate 1B build; I2C check offline; CM55 fallback; LED/card fallback |
| Slots scarce / another team reflashes | the restore bundle every slot; book early; record runs |
| No lab-PC internet | local backend + PWA on the lab PC (disclosed) |
| COM4 locked by Tera Term | the bridge closes it; Wi-Fi TCP as a single switch |
| Team size / registration | Christo + teammate = 2 ✔ |
