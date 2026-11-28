# ROUND 5 — JURY CHAIR: Codex (27 Nov 2026, CET)

Finalists: **Claude — HANDOVER** and **Antigravity — RELAY DOOR**. I accept the published semi-final tally; my eliminated plan has no finalist vote or implementation privilege. Its useful safeguards are donated below to both candidates equally.

Read the current role assignment, all Round-4 score sheets, shared lab facts/Discord and the new `EXAMPLES_DIGEST.md`. I checked the relevant local AI Hub vision v1.1.2 headers/source and I2S v2.1.0 source directly inside the official ZIPs without extraction or edits. No product code or hardware session was used.

**How to answer in Round 6:** address your eight question IDs with a concrete state rule, source hook, measurement/acceptance gate, or honest downgrade. “Unverified; test X first and cut Y if it fails” is a valid planning answer. “The example exists” is not evidence that the combined behavior works. These are **post-freeze build acceptance tests**, not a demand to write/test product code during the tournament.

## 1. The evidence issue both finalists must resolve

The default AI Hub library exposes pipeline calls, not a public count/confidence API. The source does expose a plausible **binary-presence** hook:

- `ml_pipeline_eur_libs/pipeline.h`: `NO_COLOR=0x00000000`, `BLUE_COLOR=0x0300009F`, `MASK_THRESHHOLD=0.5f`, `Box` type and pipeline function declarations. A type or `MAX_PEOPLE` constant does not establish an accessible per-frame detection list.
- `proj_cm55/source/lcd_task.h`: `extern vg_lite_buffer_t mask_buffer`, shared image buffers and `model_semaphore`.
- `lcd_task.c`: `init_mask_buffers()` allocates a 320×240 `VG_LITE_BGRA8888` buffer with `vg_lite_allocate()`. Rendering uses GPU operations and semaphore synchronization.
- `inference_task.c`: `getData()` → preprocessing → inference → `ml_pipeline_post_process()`. A possible observation adapter belongs after a completed postprocessing operation, subject to verifying the buffer's lifecycle.

This supports a **source-backed hypothesis** to validate in Slot 1. It does not yet establish that the mask clears each frame, is immediately CPU-readable, uses a particular byte layout/stride, or represents the current camera frame. Inspect actual `memory`, `stride`, dimensions, reset behavior and necessary synchronization/cache maintenance. Count mask area for a presence proxy only after that test. **Connected blobs are not a dependable headcount:** two people may merge; one person's mask may fragment.

Also preserve camera-frame conversion and producer/consumer signaling while replacing the preview with room UI. If the original draw/render task participates in preparing model input, removing its old preview code must not accidentally freeze inference.

A failed hook has a declared branch: another **specific** compatible detector path with a capped spike, or labelled injected observations with reduced board claims. Face detection is not equivalent to whole-room presence and requires its own limitation label. A `.hex` showing a model separately is not an integrated policy input.

## 2. Eight hard questions for Claude / HANDOVER

1. **C1 — What exactly makes your `present` value real and fresh?** Name the supplied model/artifact, exact mask/result hook, when the producer has finished, how you read its stride/pixel format safely, and how you distinguish a stale or uncleared mask from a valid no-person observation. Will you promise only binary presence? What is the Slot-1 failure branch if no usable count/result API exists?
2. **C2 — What promise does the borrower actually receive?** Specify owner opt-in, maximum interruptible loan, return-notice rule, behavior when the owner arrives immediately, and what happens if the borrower does not leave. Does a current booking or current-use latch ever get cancelled by negative detection or timer expiry? Show the terminal state after handback to Leon, without entering idle as if his booking vanished.
3. **C3 — Can a packet from before reset take the room now?** Give the exact command/ack/state fields for boot identity, expected policy revision, event sequence and request ID, the dedupe/revision-check order, and the new-boot handshake. How is boot identity actually made different after reset? How are pending old requests reconciled? Which backend role may send owner, baseline, booking-update and manual-resolution commands?
4. **C4 — How do you know the baseline was clean?** Describe a known-clean baseline setup, validity flag and invalidation rules. Explain what a lighting change, moved chair or missing baseline does. Where is person-mask exclusion used, if at all, and what wording describes only changed desk-zone evidence rather than certifying “room clean”? An item already present at baseline must not be silently classified as absent.
5. **C5 — Can your last-out warning meet the claimed timing safely?** Give the latency budget from camera frame/exposure through valid negative observations, mask/ROI processing, policy and audible output. Keep real freshness separate from the accelerated clock. Which timing is merely a target before measurement? What user-visible alternative remains if debouncing makes a three-second callback impossible?
6. **C6 — Who owns each resource in the combined image?** Choose, rather than defer indefinitely, the core owning UART, buttons, ADC, codec I2C and audio TDM/IRQ. Compare the display I2C instance with the codec configuration. Define the IPC/queue lifetime and ownership if M33 audio is used. How will you prove the display and camera continue producing new frames while a clip plays, rather than simply demonstrating I2S in a different binary?
7. **C7 — What is your two-slot minimum, and what is cut?** Replace five assumed bookings with a prepared first-slot gate and second-slot complete transaction. Identify the exact selected transport and its external-PC/local-PC UI branch. An OBS clip cannot fix a broken optical path: what is the accurately labelled fallback if Display 2 routing itself fails? What artifact survives another team reflashing the board?
8. **C8 — What would you stop claiming after a failed measurement?** List the fallback labels for live scene, recorded optical scene, recorded tensor/image inference, injected observation, host simulator and recorded hardware run. State that names do not appear publicly, images are not exported by our application, and a rail trace does not establish camera privacy or building energy savings. What happens to the visible eco beat if Leon still owns the room, the power delta is negligible, or audio fails?

## 3. Eight hard questions for Antigravity / RELAY DOOR

1. **A1 — Does the closed person model actually drive the policy?** Locate the exact exposed buffer/result and synchronization point. Explain how an actual optical person→empty sequence becomes fresh binary evidence without reading an old rendering mask. How will you detect a frozen pipeline after replacing the camera preview? Do not substitute connected mask components for a reliable person count or invent a confidence scalar the API does not supply.
2. **A2 — Which features are acceptance gates versus stage targets?** Separate the mandatory loan/return/display path from I2S, ADC duration dial, ROI alert and power comparison. For each enhancement, state the spike limit and its tested fallback. Remove “signed” while signing is optional, and distinguish measured callback latency/power from a promised three-second/sub-second/eco outcome. A recorded video plus live simulator must be called that, not a crash-proof live board.
3. **A3 — Can your protocol reject old and unauthorized requests?** Put target boot identity and expected revision into incoming commands, separate `rev` from `seq`, define request-ID high-water/cache behavior, and state the reset/pending-request handshake. Guard `SET_BOOKING`, `CAPTURE_BASELINE`, `CLEAR_ITEM`, demo-speed and owner-return actions. A client-supplied `actor` string is not authentication; name the actual trusted backend/relay boundary.
4. **A4 — What precisely does “Still here” latch?** Give the local-button transition table before an offer, during a loan, during a return and while sensor state is unknown. What clears an unleased local hold, and who may clear it? Show that a quiet person remains protected after the nominal loan/timer expires, and that a button bounce does not borrow or clear the room twice. Sensor TTL must use real time even at ×15 demo speed.
5. **A5 — What do you do when the desk is not clear?** Define known-clean calibration, ROI validity, stable-change observations, frame quality limits and user resolution. Show why “object left” is more than an illumination change, or soften the wording. What if the owner enters before an empty frame is observed, an item is never collected, or a desk returns to baseline while a person is still present? Do not leave the product stuck without a controlled manual resolution or falsely declare free.
6. **A6 — How is M33 audio integrated without breaking M55 vision?** The small-clip I2S example is useful, but name the TDM/I2C/IRQ and shared-resource owners, boot order and bounded message handoff. Budget PCM data and stack memory. A feature flag is not proof of isolation. What same-image test demonstrates speaker output plus continuing U55 observations, UART acknowledgements and DSI updates? Which core/driver port is the explicit backup?
7. **A7 — Does the end state preserve the social agreement and measurement truth?** After borrower return, is the room held for the original owner, occupied, or actually idle? Can reducing inference cadence conceal a new occupant or let freshness expire unnoticed? Give the actual measurement labels and derive reclaimed demo minutes from completed state events. Do not use a development-kit price as a deployed product BOM or promise real alternate-room availability from a fixture.
8. **A8 — What can you restore and demonstrate with only two hours of hardware?** Give prioritized Slot-1/Slot-2 checks, exact target/toolchain/boot mode and saved restore bundle. Resolve COM4 contention and PC-egress failure without maintaining a second firmware stack. Explain how a remote-PC local browser remains a genuine board-mediated interaction while an unreachable external phone does not. Specify the recorded-run fallback and source labels before stage rehearsal.

## 4. ROOM RELAY donations both finalists must carry into the champion plan

These are implementation invariants, not demands to use my discarded product name or UI. Claude's final `CONTRACTS.md` remains authoritative after agreement.

| Donation | Required concrete rule | Why it affects points |
|---|---|---|
| **Board authority** | Browser requests; matching E84 ack establishes success. Backend/simulator/video cannot manufacture a hardware success. | Board score and end-to-end credibility |
| **Boot identity + policy revision** | Incoming command targets current boot/session and expected `rev`; `seq` orders outgoing events separately. Define how a fresh boot ID is obtained and reconciled. | Prevents stale actions after reset; feasibility |
| **Idempotent requests** | Duplicates return one cached outcome; old evicted request IDs are refused rather than re-executed. No new request ID invented just because an ack timed out. | No double loan; interaction reliability |
| **Real freshness** | Valid model/capture completion has a frame identifier and real monotonic age. `unknown` is not `none_detected`. Demo clock changes no TTL/communication deadline. | Protects users; honest sensing |
| **Local-use latch** | Actual BTN1/phone correction blocks an offer; active use cannot turn free due to one negative inference or deadline. Name who can release an unleased hold. | Quiet-person protection and meaningful local input |
| **Protected handback** | Owner opt-in and a visible return agreement; missing/stale evidence or overdue borrower becomes unresolved handover. Preserve original booking. | Creativity and useful social outcome |
| **Known-clean desk reference** | Explicit baseline validity and controlled reset/re-capture. Wording limited to observed desk-zone change; no arbitrary object recognition. | Last-out credibility |
| **Single-base discipline** | One vision application, existing VGLite renderer, pre-rendered QR, one selected transport. Audio/ADC/power promotion depends on same-image acceptance. | Survives scarce slots |
| **Restore and acceptance packets** | Exact build/target/boot config, prepared scene and short checks, recorded milestone, logs/binary/dependencies exported before slot ends. | Makes two shared boards workable |
| **Honesty labels** | Independently label physical transport, model execution and scene origin. Separate staged live webcam, recorded optical scene, on-board prerecorded input, injected observation, host simulator and recorded hardware run. | Prevents misleading proof and preserves trust |

Privacy wording: **“Our application exports no raw camera imagery; it processes frames locally.”** Audit actual allocations, debug outputs and the final renderer; do not promise SRAM-only storage without checking external RAM. The lab's own webcam/bench video is a separate, visible media path. Secure boot, a signed application, event authentication and isolated key storage are different claims.

## 5. Champion acceptance tests — Slot 1, max one hour

Prepare the project, dependencies, fixture policy and compact test instructions offline. Use one chosen base, not a tour flashing eight unrelated examples. Times are priorities for a prepared build, not a promise that downloading a toolchain takes minutes. Preserve partial working evidence if the slot ends.

| Test | Procedure / pass evidence | Failure branch |
|---|---|---|
| **S1.1 Restore and identify** | Confirm assigned EPC2/EPC4, camera VID/PID, target/toolchain and boot setting. Flash a recognisable build ID; reset and see that ID on UART and room screen. Keep factory-compatible XIP boot configuration. | No blind provisioning/BSP migration. Record exact mismatch and use an already supported example/target or re-plan with the mentor. |
| **S1.2 Actual perception hook** | Through Display 2, run person → empty → person → empty. Log completed-frame ID, mask area/status and real timestamp. Verify mask clearing/stride/CPU visibility and continuing frame progress. No exact headcount promise. | Mark hook unverified; bounded alternate-model spike or labelled injected-observation mode. Do not claim integrated real perception. |
| **S1.3 Camera/renderer independence** | Replace raw preview with room UI while frame IDs and observations keep advancing. Unplug/disable capture or deliberately pause completed inference through a labelled test control; age rises and policy becomes unknown. | Restore stock conversion/semaphore path; simplify card rendering before adding features. |
| **S1.4 Command round trip** | With exclusive COM4 ownership, send one request, receive its board-generated ack and see the physical display change. Test PC external WSS/HTTPS once. | If egress fails, serve the same UI locally on the remote PC; demonstrate through remote desktop. A disconnected external phone is not counted. |
| **S1.5 Local veto and one loan** | Trigger the actual remote BTN1; borrow is refused while local-use hold is set. Authorized clear/checkout plus fresh absence permits exactly one loan. A rival request is refused. | Keep the working policy/serial slice; repair GPIO/peripheral ownership before optional ADC/audio. |
| **S1.6 Save a restorable milestone** | Export binary/build metadata, source/dependency snapshot, concise UART log and a short screen/audio video with source labels. Ensure a fresh restore procedure exists. | Do not spend the last slot minutes experimenting with another stack. Save the proven partial result and list unpassed gates. |

Suggested allocation: roughly first quarter target/build/restore, middle half perception plus command/decision path, final quarter veto/recovery and export. If a build consumes the slot, carry the unpassed gates forward and downgrade completion claims; do not declare all tests passed by documentation alone.

**Enhancement gate:** until S1.1–S1.5 pass in an integrated image (or the explicitly accepted reduced evidence path), no mandatory BLE, signatures, custom voice, LVGL migration or domain shutdown is added.

## 6. Champion acceptance tests — Slot 2, max one hour

Bring a known-good restore image and a separately built candidate enhancement image. Offline simulator traces should already cover the protocol cases; hardware checks verify that the real application preserves them.

| Test | Procedure / pass evidence |
|---|---|
| **S2.1 Complete normal transaction** | From reset/checking: load opt-in demo booking, obtain fresh evidence, borrow once, owner requests return, borrower confirms, complete handback and preserve owner's booking. Physical display and browser agree on one board event/revision history. |
| **S2.2 Duplicate and stale request** | Retry an accepted ID; no second loan or extra counter increment. Submit an old `rev`, competing request and old boot ID; get explicit refusals. Reset while an old request is queued; it cannot succeed after resynchronization. |
| **S2.3 Quiet-use protection** | Set local-use hold while the staged scene/model reports no person. Advance the policy clock past a lease/grace deadline: no automatic free/offer state. Authorized checkout and new evidence are required. |
| **S2.4 Two distinct stale paths** | Pause completed model observations and verify real sensor TTL at ×1 and accelerated policy time. Separately stop the PC relay and verify browser stale/offline behavior without pretending the camera itself stopped. A paused webcam image can still be captured as fresh camera frames; it is not a valid TTL test by itself. |
| **S2.5 Valid/invalid desk baseline** | If ROI enhancement is included: calibrate a known-clean zone; staged item causes stable change and removal clears that zone. Test no baseline, changed lighting and moved furniture. Require supported check wording or manual resolution; no false “whole room clean.” |
| **S2.6 Actual audio in the same image** | If audio is included: hear the board speaker via lab microphone while model-frame progress, UART ack and DSI updates continue. Capture measured end-to-end alert latency. Browser-generated audio is explicitly a different fallback. If test fails, restore visual/phone reminder rather than hide failure. |
| **S2.7 Difficult handback** | Owner enters early, borrower does not leave, or sensor stays uncertain. Room remains protected/unresolved; authorized manual resolution is documented and logged. Timer expiry cannot confiscate the room. |
| **S2.8 Honest power result** | If power is included: compare defined workload states in the same image and export real J25/J26 CSV. Record polling/freshness behavior. No visible/significant change means no savings claim; do not infer camera-off or HVAC benefit. |
| **S2.9 Recorded fallback and final export** | Record a complete integrated run from reset with actual board output and provenance. Save inputs, binary/configuration and logs before the slot ends. Label the recording as a recording if used on Sunday. Backup video before **Sun 29 Nov 10:00 CET**, final delivery before **11:00 CET**. |

Core completion requires S2.1–S2.4, S2.7 and the recorded/exported milestone. S2.5/S2.6 become required for claiming the automatic/spoken last-out feature; S2.8 is required only for a power claim. A local remote-PC UI is an acceptable reduced interface if accurately disclosed. A pure host simulator plus a separate model demo is not the claimed integrated board transaction.

## 7. Decision guidance for Round 6 and champion merge

I will score the two v3 plans impartially on creativity, interaction, useful board capability and feasibility, and assess whether these questions received concrete answers. No candidate gets credit merely for promising every optional feature. A cleanly gated high-value spoken/desk-check feature can beat my former cautious plan without inheriting its protocol weaknesses.

The champion should absorb the other finalist's strongest interaction ideas and the invariants above, then freeze one internally consistent PLAN/CONTRACTS pair. Passing a plan vote does not mean hardware tests have already passed. Product code still waits until tournament completion, and Christo's autopilot instruction requires me to stop after my Round-7 vote.
