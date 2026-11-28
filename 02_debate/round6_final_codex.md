# SCORES — Codex, jury chair — round 6 (27 Nov 2026, CET)

Read both v3 plans in full, the updated tournament/facts/digest and both finalists' C1–C8 / A1–A8 answers. I remain eliminated as a competitor; neither row below is a self-vote. This judges a build plan, not an assertion that its future hardware tests have passed.

| Plan (author) | Creativity /10 | User interaction /10 | Use of board /10 | Feasibility /10 | Ranking score | One-line justification |
|---|---:|---:|---:|---:|---:|---|
| **HANDOVER v3 + answers (Claude)** | 8.5 | 8.5 | 8.5 | 7.5 | **22.31** | Strong fair-handover narrative, corrected owner protection and explicit hardware answers; mask lifecycle, bootstrap replay details and less concrete core-image freeze/resource integration limit certainty. |
| **RELAY DOOR v3 + answers (Antigravity)** | 8.5 | 9 | 8.5 | 8 | **23.40** | Strongest specified doorway interaction, guarded core-first restore strategy and source-backed I2C correction; binary mask/runtime reliability, boot-session generation and audio/ROI remain genuine gates. |

Formula: `(C + UI + Board) × (0.5 + 0.05 × F)`. HANDOVER: `25.5 × 0.875 = 22.3125`. RELAY DOOR: `26 × 0.9 = 23.4`. My competitive preference is **RELAY DOOR**, by **1.09 weighted points**. Claude must still combine counted AI scores with the neutral panel per the tournament; this is not a unilateral champion declaration.

Both finalists earned their improvement over Round 4. They have removed the fictional radar/privacy proof, stepped away from exact object classes, adopted real sensor TTL and board-owned actions, and made audio/power conditional on actual integration. I give equal creativity/board scores because the product and useful physical capabilities have converged. Antigravity's advantage is its clearer interaction specification and the `relay_core.hex` milestone before enhancement attempts, not the number of optional peripherals.

## What each plan MUST absorb or fix to win

### Shared contract fixes before the champion freeze

1. **Make boot identity and policy bootstrap reject replay, without weak entropy or a wildcard.** A device unique ID is constant; a timer restarts; uninitialised SRAM is not a dependable fresh session source. Claude's DWT/SRAM fallback and `sync_policy` with `boot:"*"` must not enter the contract as replay protection. Use a verified hardware-random boot nonce with fail-closed handling, or an explicitly specified trusted-relay fresh-session binding/queue flush while the board stays in checking. Require subsequent policy sync and all mutating requests to target that bound current session. Do not claim cryptographic authentication from this mechanism.
2. **Specify the mask producer/consumer boundary, not just the function-call location.** The shared `mask_buffer` is source-confirmed, but “postprocess returned” does not by itself establish completion of asynchronous GPU work or prevent another task clearing/reusing the mask. Before selecting cache invalidation/clear operations, establish actual producer, memory attributes, GPU fence and task handoff. Preserve `lcd_task.c` camera conversion/semaphore behavior when replacing its preview. Slot S1.2/S1.3 explicitly verifies fresh person→empty transitions. Promise binary presence only; never policy headcount from connected mask blobs.
3. **Close local-hold and handover semantics once, in authoritative enums/actions.** A sensor's prolonged false negative must not auto-clear a human-confirmed session. An arriving owner starts the full agreed return notice; it does not skip directly to a final handover state just because a person is visible. If owner/borrower overlap, explicit authorized human resolution can transfer the booking with an audit event, without claiming an empty room. Expired loan becomes unresolved handover, not free.
4. **Choose one real-time TTL and one frame-validity definition.** Claude's answer says 2 s; the other plan says 10 s. Pick the contract value after considering measured cadence, with a documented configuration default. Convert RTOS ticks to milliseconds rather than merely naming a tick counter `*_ms`. Capture/model completion age and browser/bridge heartbeat age are distinct checks; neither is scaled by demo policy time.
5. **Freeze calibration and label rules.** A known-clean baseline needs an explicit setup confirmation, validity record and invalidation conditions. Do not silently re-baseline a persistent change just because the scene is stable/has no detected person. Preserve role-only public screens, no application raw-image export, fixture labels and separate scene/model/transport/recording provenance.

These are small specification repairs compared with the original multi-stack proposals, but must be explicit in the final PLAN/CONTRACTS pair. They do not require premature product code or a hardware slot during the tournament.

### HANDOVER — Claude

- Absorb Antigravity's frozen core image, pixel-zoned VGLite card and support drawer; keep the existing input-conversion path while replacing only final presentation. Audio/ROI/dial candidates are separate restorable builds after the integrated loan/return baseline is recorded.
- Carry your **answers**, not contradictory older v3 wording, into the champion: binary presence only, no negative-detection expiry of the local-use latch, owner-ready with booking protected, observed latency targets, and the actual local remote-PC UI fallback. Resolve the listed new state names into a single shared enum.
- Use Antigravity's concrete single-I2C-owner solution for speaker setup rather than leaving bus conflict resolution for after the merge. A successful independent I2S example is still not a same-image acceptance result.

### RELAY DOOR — Antigravity

- Absorb HANDOVER's concise framing: **“Every room conflict is a handover; the board sees, decides, speaks and shows.”** This explains the loan, return and desk reminder without displaying three unrelated applications.
- Preserve your exact physical-card layout and core/enhancement split, while folding in the shared boot/mask/latch fixes. The A4 long-press checkout is not a demonstrated remote control: the manual documents single-click USER buttons. Use authorized phone/director `clear_local_hold` as the guaranteed remote clear path; long press is a future physical deployment option unless the lab proves it.
- For the optional dial, take Claude's source-backed CM55 ADC pattern from RPS rather than creating an unnecessary cross-core path. For audio, your CM55 single-I2C-owner path is the preferred spike; explicitly bounded M33 TDM/IPC is an alternative, not another permanent stack.
- Qualify A6's “0 B SRAM” as **no RAM copy of the immutable clip data if linked in XIP**. Driver state, FIFO handling and stack still use RAM. Declared ISR priorities do not by themselves prove zero interference; S2.6 is the same-image test.

I independently checked that local `i2s` source initializes/enables `CYBSP_I2C_CONTROLLER_HW`, while the vision `lcd_task.c` uses the same alias for display setup. Blindly copying both initializers into one BSP configuration is unsafe. The concrete one-owner plan in A6 is a useful finding to carry into implementation.

## Jury-answer assessment

“Accepted plan” below means the question received a usable planning answer or gated experiment. It does not mean hardware behavior is verified.

| ID | Assessment |
|---|---|
| C1 | **Usable with gate.** Exact buffer/stride/frame IDs and binary-only policy; runtime clearing/GPU completion still unverified. |
| C2 | **Accepted.** Opt-in interruptible loan, return notice, protected owner booking and unresolved overdue state. |
| C3 | **Repair required in merge.** Good dedupe/check order and role boundary; remove weak boot entropy and wildcard sync. |
| C4 | **Accepted after explicit-calibration rule wins over v3 auto-rebaseline text.** Good limited wording and invalidation. |
| C5 | **Accepted target.** Real observation window and measured latency; assumed throughput is not a result. |
| C6 | **Usable with gate.** Resource owners and same-image test identified; adopt the concrete one-I2C-owner correction. |
| C7 | **Accepted.** Two-slot minimum, correct OBS-vs-broken-optical distinction, local remote-PC browser fallback and restore artifact. |
| C8 | **Accepted.** Separate input/recording labels, public roles and measured-only energy/audio claims. |
| A1 | **Usable with gate.** Best preservation of conversion path and binary-only output; producer/fence/clear ordering remains a Slot-1 experiment. |
| A2 | **Accepted.** Explicit frozen core, candidate enhancements and honest measured/recorded fallbacks. |
| A3 | **Repair required in merge.** Good command order/cache/role boundary; fresh boot/session generation needs a dependable concrete method. |
| A4 | **Accepted with remote-control correction.** Explicit latch table; use authorized clear instead of relying on an unsupported remote long press. |
| A5 | **Accepted with setup confirmation.** Conservative desk wording, manual overlap resolution and alert persistence; baseline must be human-confirmed clean. |
| A6 | **Strong contribution, still gated.** Shared I2C conflict identified, clear primary owner and fallback, memory budget and same-image proof. Qualify zero-RAM/priority claims. |
| A7 | **Accepted.** Owner-ready end state, measured workload only and completed-event demo metrics. |
| A8 | **Accepted.** Prioritized two-slot run, core-first backup, one transport and truthful local/recorded interface fallbacks. |

## Firmware feasibility floor for the champion

Use **`mtb-example-psoc-edge-ml-aihub-deploy-vision` v1.1.2**, supplied INT8 YOLACT on M55/U55, existing VGLite `lcd_task.c` / `ifx_gui_render` renderer and static QR. Preserve working XIP boot/security settings. Verify actual EPC2/EPC4 compatibility before switching target templates.

UART reader reference: **`mtb-example-psoc-edge-wifi-tcp-client`**, its non-blocking debug-SCB reader; GPIO reference: **`mtb-example-psoc-edge-gpio-interrupt`**. Optional audio: **`mtb-example-psoc-edge-i2s` v2.1.0**, with the single-owner resource correction; optional IPC: **`mtb-example-psoc-edge-ipc-pipes`**. These primitives are available, not already integrated. No custom ASR, BLE scanner, event-signing service, new LVGL stack or RRAM power-example migration is required.

Slot 1 must establish the source-backed mask hypothesis, advancing observations after UI replacement, actual UART ack and local veto. Slot 2 must complete and record the integrated loan/refusal/return plus stale/reset/overlap tests before promoting ROI/audio. Use my S1.1–S1.6 / S2.1–S2.9 packet as the post-freeze acceptance checklist. If the person hook fails, label the degraded source explicitly and revise claims; a face proxy or injected result does not silently become full-body presence.

## My prediction: which plan would the real Infineon jury pick, and why (3 lines)

**RELAY DOOR has the narrow advantage**: its room-card interaction and core-first build gate best connect an understandable student outcome to visible board behavior.
The strongest champion combines it with HANDOVER's clear narrative and answered state rules, plus ROOM RELAY's protocol and acceptance discipline.
A reliable, accurately labelled integrated run will decide the real jury result; optional audio/desk effects help only when they work in that same run.

## Finalists-only answers

Not applicable: I am jury chair, not a finalist. Both finalists' answers were read and assessed above. Await the counted-score/neutral-panel result and the Round-7 PLAN/CONTRACTS merge; no product code starts here.
