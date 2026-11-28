# PLAN v2 — Codex (27 Nov 2026, CET)

## Changelog (top!)

| Round-2 critique / donation | Decision and concrete change |
|---|---|
| Claude: Relay is original, but looks like a phone negotiation with a passive board. Antigravity: use the confirmed optical input and Cam 2 properly. | **ACCEPTED.** Real camera → real U55 person observations → board decision → bold physical display is the mandatory feature path. The phone cannot generate a successful lease. Actual remote USER BTN1 provides a local veto. |
| Both: two-role negotiation can confuse a three-minute audience. | **ACCEPTED.** Show one interruptible 12-minute task and a single late-owner return. One phone page has clearly separated borrower/owner demo roles; the current role is always visible. Original booking stays intact. |
| Antigravity: plain debug text wastes the room's display. | **ACCEPTED.** A designed 800×480 status card with large words, patterned states, a clear deadline and QR replaces the camera-preview UI. Reuse the example's renderer, not a second graphics stack. |
| Claude and Antigravity: add a last-out moment during the return. | **ACCEPTED IN PART, credited to both.** A useful belongings reminder and explicit “Checked and returned” step complete the handover. Automatic fixed-zone change detection plus a local spoken reminder is a gated enhancement; no unverified object class or three-second guarantee. |
| Antigravity: add real BTN1/BTN2, potentiometer, audio and power traces. | **ACCEPTED SELECTIVELY.** BTN1 is a meaningful real local correction. BTN2 can repeat status if the small audio enhancement passes. Potentiometer and dynamic domain shutdown are excluded from the core because fixed short loans already meet the need. Instrument traces corroborate measured behavior, not privacy or heating claims. |
| Claude: use LVGL, BLE small-item detection and TF-M signing to raise board points. | **REJECTED AS MANDATORY SCOPE.** Existing vision rendering already works; unrelated BLE advertisements do not establish lost ownership; isolated event signing is a separate integration. Spend the available slots on one complete transaction. No rejection of these as future product options. |
| My self-critique: returning a borrowed room can be worse than a normal booking; hardware-hour budget was weak. | **ACCEPTED.** Explicit owner opt-in, short interruptible uses, visible return notice, no guaranteed alternate room, and discrete one-hour acceptance windows. Reset starts “needs checking,” not “free.” |
| New starred Live Lab facts; official example archives. | **ACCEPTED.** Webcam/media input through Display 2 is primary. No remote touch/CAPSENSE, no radar, no knock sensing. Read local vision v1.1.2 source and I2S v2.1.0 README without extracting or changing them. `EXAMPLES_DIGEST.md` was not present when checked. |

Other idea donations retained: Claude's no-dead-end wording for unavailable rooms; Antigravity's synchronized hardware evidence and readable door UI; my original source labels, unknown state and board-owned lease. This is one concept, with explicit acceptance gates, not a merger of every proposal.

## 1. Name + one-liner

**ROOM RELAY — borrow the unused minutes, keep the booking promise.**

A real E84 room panel lends a short unused booking window, visibly protects the current user and helps return the room when the booking holder arrives.

## 2. Problem focus and why it wins

Focus: **ghost bookings → useful short room access → fair return**. The demo solves a real social conflict rather than treating the calendar as a red/green database.

Mira has 12 minutes to rehearse a pitch. Leon booked the room but opted to lend unused time when absent. The board offers Mira a temporary loan after the configured grace and recent no-person-detected evidence. Leon keeps his booking; a late arrival initiates the return agreement. A confirmed return completes the transaction.

Why not simply cancel? Some rooms/booking holders may explicitly permit temporary use while retaining the original booking. Relay implements that choice. We claim neither that cancellation is unlawful nor that lending is always better. A task requiring uninterrupted occupancy should use a normal confirmed booking, not Relay.

AAU room labels can ground the demo, but bookings and roles are fixtures. We do not connect to or alter real MRBS reservations. Lost-item prevention appears as a small checkout reminder; it does not become a second platform.

## 3. Hero scenario: minute-by-minute live demo script

**Setup:** one E84 represents one room, labelled `Z.2.11b — demo booking`. Left: actual Cam 2 board display, with a small Cam 1 view proving the optical setup. Right: no-install phone page with borrower and owner demo roles. A helper/browser webcam stages the room scene through Display 2. The label says **“Staged scene · real camera and on-board inference.”** A prerecorded room reel is an alternative input, labelled as such.

The booking clock runs at ×30 for the demo, clearly marked. Sensor freshness, communication timeouts and observation windows use real time; they are never accelerated to manufacture confidence. Seed the booking near the end of its grace window before recording.

| Stage | Person's action and benefit | Actual board / phone / staff evidence |
|---|---|---|
| 0:00–0:30 — the disagreement | Mira sees a booked room and asks whether she can rehearse for 12 minutes. | Panel: **BOOKING KEPT / CHECKING AVAILABILITY**. Webcam person enters/leaves the staged scene; the U55 evidence indicator changes. No raw camera image appears in our final display or application telemetry. Staff page labels the booking fixture. |
| 0:30–0:55 — local correction | Before an offer, a helper clicks the lab's actual USER BTN1 while the prompt says **“Still here?”** | Board latches a local-use hold and refuses the pending offer. Mira sees **“Someone is still using it.”** Explicit demo checkout clears that hold; a fresh observation window must complete again. This is a real GPIO correction, not simulated CAPSENSE. |
| 0:55–1:25 — useful time | With no local hold, valid absence evidence and elapsed grace, Mira sees **“Borrow up to 15 min; return notice is 5 min.”** She chooses the fixed 12-minute rehearsal. | Phone shows “Requesting…” until the E84 accepts. Physical panel becomes **BORROWED / 12 MIN / BOOKING KEPT**. A second browser request is refused while the first loan is active. |
| 1:25–2:00 — the owner returns | Leon opens the separate owner demo role and chooses **“I have arrived.”** He waits outside during the agreed notice. | Board enters **RETURN NOTICE** with a clear countdown. Mira sees **“Please return by …”** and **“Checked and returned.”** A fixture alternative can be displayed as a suggestion, not a promised reservation. |
| 2:00–2:35 — finish the handover | Mira gets **“Before returning: charger, bottle, keys.”** She checks, leaves the staged scene and confirms. | Board requires the return confirmation and a fresh no-person-detected window for the normal clear handover. It then shows **READY FOR BOOKING HOLDER**. If evidence contradicts return, it shows **CHECK HANDOVER**, not “free.” Staff view shows completed demo loan and observed duration. |
| 2:35–3:00 — the useful refusal | Presenter briefly pauses the sensor/bridge and attempts a new loan, then restores it. | Board/phone show “Availability needs checking” or “Connection lost”; no new success is fabricated. The normal handover is already complete, so the final fault beat can be omitted if time is short. |

**Optional enhanced exit beat:** only after the core passes, a controlled table-zone change produces **“Please check the desk”** and a short clip through the board speaker. Do not claim charger recognition, ownership, or a universal callback latency. This enhancement replaces part of the checklist stage; it does not lengthen the scenario.

No real person is evicted or locked out. Acknowledging a return is not identity recognition. The staged scene is not an occupancy-accuracy study.

## 4. Board capability map

| Capability | What we use it for | Why it matters | Real or simulated in demo | Fallback |
|---|---|---|---|---|
| USB camera | Observe our staged webcam/media scene through the lab's optical display | A real sensor informs the room decision | **Real camera input**; staged or recorded scene explicitly labelled | Recorded input processed on board; final-result injection only as a separately labelled reduced demo |
| M55 + Ethos-U55 | Supplied INT8 YOLACT person model; binary presence evidence with age/health | Keeps perception on device and stops a host script inventing physical availability | **Required real inference** for preferred demo; performance measured, no accuracy guarantee | Explicit simulated evidence mode loses board credit; it is not presented as live sensing |
| MCU timer/state machine | Grace, offers, local-use latch, unique loan, return notice, stale refusal | Board protects the actual room agreement | **Real custom policy** in every hardware demo | Keep this even if enhancements are cut |
| 2.5D graphics / DSI display | Large state card, visible deadlines, patterned states and QR | Anyone at the room can understand its agreement | **Real physical screen**, existing vision renderer | Static QR plus short URL; no new UI framework required |
| USER BTN1 GPIO | Local “Still here” correction on the actual lab button | A person can veto mistaken absence evidence | **Real remote GPIO actuation**, documented by lab manual | Silent phone “Still using it” through the same policy event; label which path was used |
| UART / KitProg3 | Commands, acknowledgements and bounded state heartbeat | One simple integration path to the remote PC | **Primary real transport**, subject to exclusive COM4 access | Actual lab Interactive CLI for board controls plus remote-PC local web page; external-phone link then explicitly unavailable |
| Board speaker / I2S | Optional short status/check-desk clips | Makes an exit reminder useful when looking away | **Gated real audio**, not browser audio passed off as board output | Visual/phone reminder retained |
| J25/J26 lab power instruments | Optional comparable active/idle measurement and exported CSV | Honest evidence about device workload | **Real measurement if captured** | Omit power claims; do not infer HVAC savings or camera power from a rail graph |
| CYW55513 | Only a transport alternative if the early test chooses it | Useful direct connection to lab PC | Available hardware; **not claimed in serial mode** | Retain the selected serial path |
| Existing platform security | Preserve working boot/resource configuration | Avoid breaking an established trust boundary | Existing example behavior | No new key provisioning, enclave service or attestation claim |

We deliberately do not claim NNLite, radar, IMU door sensing, BLE item tracking, remote CAPSENSE or touch. Optional features earn points only after working in the same image and scenario.

## 5. User interaction

**Door panel:** large word + shape/pattern + deadline; no personal names or raw imagery. State wording distinguishes **BOOKING KEPT**, **BORROW AVAILABLE**, **BORROWED**, **RETURN NOTICE**, **CHECK HANDOVER**, and **AVAILABILITY NEEDS CHECKING**. Visual design is readable at a glance on Cam 2; we will measure it on the actual stream rather than claim a universal viewing distance or accessibility certification.

**Phone:** QR and typed short URL; no installation. Borrower sees the temporary-use terms before confirming, then one remaining-time card and one return button. Owner role sees lending opt-in and arrival action. The demo role switch is conspicuous; production SSO is not implied. Staff sees only unresolved handovers, system health and completed demo transactions, not a gallery of people.

**Correction/accessibility:** actual BTN1 and a phone equivalent for “Still here.” User intent stays latched during a current session rather than being invalidated when a quiet person disappears from detection. No touch or slider dependence. English/German labels, keyboard operation, semantic screen-reader state announcements, large hit targets and no colour-only information. Optional fixed board audio has equivalent silent text. Custom bilingual speech recognition is outside the critical path.

The ordinary user sees useful reasons and actions. Source modes, board revision, model timing and request IDs belong in an expandable judge/support view.

## 6. Creativity hooks (max 3)

1. **A room lends useful minutes while preserving the original booking.** Clear terms and a completed handback make fairness visible.
2. **The room can disagree with a stale website.** A real local button can veto an offer; the phone needs the board's acknowledgement.
3. **A return that helps you finish well.** A belongings reminder and clear confirmation close the social transaction; optional scene evidence adds a timely desk-check prompt without invented object recognition.

## 7. Architecture

### Firmware: one known feature base, not merged demonstrations

Primary target: the assigned `KIT_PSE84_EVAL_EPC2`, adjusted to the actual verified BSP/revision if necessary. Base: **`mtb-example-psoc-edge-ml-aihub-deploy-vision`, supplied local release v1.1.2**.

I inspected these files inside the official archive under `00_challenge_brief/infineon_docs/code-examples/machine-learning/` without extracting or editing it:

- `proj_cm55/Makefile`: `NN_MODEL_NAME=YOLACT_PERSON_SEGMENTATION`, `NN_TYPE=int8x8`, `CORE=CM55`, `NPU=U55`.
- `proj_cm55/source/main.c`: existing graphics, inference and USB-webcam tasks, `init_retarget_io()`, and an explicit prevention of this core entering deep sleep in the stock application.
- `proj_cm55/source/inference_task.c`: `ml_pipeline_model_init()`, acquisition, preprocessing, inference and postprocessing loop.
- `proj_cm55/source/lcd_task.c`: `ifx_gui_render.h`, font support, `ifx_print_to_buffer()` and existing VGLite/display management. These are concrete hooks for the designed room card without importing LVGL.

**CM33 secure:** unchanged supplied security/boot setup. **CM33 non-secure:** unchanged platform startup and resource permissions initially. **CM55:** existing camera/inference/rendering; add small policy/transport tasks with bounded queues and an evidence adapter. Only the designated UART writer emits protocol frames; keep diagnostic messages distinguishable. GPIO and UART access on CM55 must be checked against BSP resource ownership, not copied blindly from an M33 example.

Bring-up references: [`mtb-example-psoc-edge-hello-world`](https://github.com/Infineon/mtb-example-psoc-edge-hello-world), [`mtb-example-psoc-edge-uart-transmit-receive-dma`](https://github.com/Infineon/mtb-example-psoc-edge-uart-transmit-receive-dma), and [`mtb-example-psoc-edge-gpio-interrupt`](https://github.com/Infineon/mtb-example-psoc-edge-gpio-interrupt). These establish the relevant primitive; they are not three more application bases to merge.

Conditional audio reference: **`mtb-example-psoc-edge-i2s`, local v2.1.0**, which plays “PSOC Rocks” on USER BTN1 through an audio codec and runs its I2S block on M33. A small clip port or bounded cross-core service is still integration work. Give it a capped spike only after the base passes; never assume a WAV file alone produces board audio. No voice-assistant evaluation library is required for the core.

The `wifi-mqtt-client` application is an alternative transport reference, not a second maintained firmware architecture. Do not switch from the working serial route late just to claim Wi-Fi.

### Policy and evidence

States: `checking`, `held`, `offered`, `lent`, `return_notice`, `handover_check`, `owner_ready`. An overdue borrower stays `handover_check`; expiry alone never changes an active/uncertain room into `offered`.

Proposed initial test settings: normal no-show grace 900 s, maximum loan 900 s, standard demo loan 720 s, return notice 300 s. All are explicitly configured demo policy, not AAU rules. Real-time sensor TTL initially 10 s; no-person evidence needs at least five valid model results spanning at least three real seconds. Model postprocessing starts at supplied defaults; verify actual throughput before accepting those settings. Failed capture, stale evidence or unsupported input means `unknown`, not zero people.

An active checked-in/local-use latch prevents an offer until explicit checkout. A camera false negative cannot alone release that session. A fresh model negative remains “no person detected in this view,” not proof of emptiness. Unknown/uncovered people remain an acknowledged limitation; this is a conservative prototype, not a building access system.

Demo policy-clock acceleration affects grace/loan/notice only. Health, TTL, retransmit deadlines and log timestamps remain real-time. A reset creates a new boot epoch and `checking`; it does not replay an old success as a new offer.

### Board ↔ backend protocol (proposal for Claude's final contract)

Primary physical link: **COM4, 115200 8N1**, Python serial relay on the remote Windows PC; close Tera Term/other COM owners before opening the relay. Remote PC makes an outbound authenticated WSS/HTTPS connection to the backend if tested available. No secrets enter committed files; Christo supplies credentials outside the repository.

UTF-8 newline-delimited JSON, maximum 768 bytes per frame, version `v:1`. Only metadata and policy state cross the link. Separate `seq` (event order) from `rev` (policy revision) so ordinary countdown/heartbeat traffic does not make every user request stale.

Request example:

```json
{"v":1,"kind":"cmd","room":"Z.2.11b","boot":"demo-b7","id":42,"expect_rev":17,"action":"borrow","session":"mira-demo","duration_s":720}
```

Board acknowledgement:

```json
{"v":1,"kind":"ack","boot":"demo-b7","id":42,"ok":true,"reason":"accepted","seq":81,"rev":18,"lease_id":"loan-3","remaining_s":720}
```

Board state example:

```json
{"v":1,"kind":"state","room":"Z.2.11b","boot":"demo-b7","seq":82,"rev":18,"state":"lent","source":"camera_live_optical","sensor_age_ms":180,"presence":"none_detected","lease_id":"loan-3","remaining_s":720,"clock_scale":30}
```

Actions: `sync_policy`, `borrow`, `owner_arrived`, `still_here`, `return_request`, and a controlled `resolve_handover` for explicit owner/staff demo resolution. `inject_observation` and clock configuration exist only in demo mode with visible provenance. `return_request` enters handover checking; it does not itself prove physical departure. `sync_policy` is allowed only after boot/checking, not to erase a live loan.

The trusted relay supplies one monotonically increasing request ID stream per boot. Cache recent results; resend of the same ID returns its result before checking the old expected revision. IDs older than the processed high-water mark and no longer cached are refused, never re-executed. On new boot, reconnect through state/policy synchronization and reconcile pending requests; no automatic green state or resurrection of old owner commands.

A “successful borrow” exists only after a matching board acknowledgement. Phone timeout means “still checking,” followed by a state query/retry of the same request, not an assumed failure followed by a different new claim. Backend role checks admit owner-only actions; the isolated lab relay/UART is the prototype trust boundary. This is not enclave authentication or protection against a compromised host. Describe stale/duplicate rejection accurately, not as cryptographic forgery detection.

### Backend, web and simulator

Claude: small FastAPI service, SQLite fixture bookings/role tokens/request history, relay WebSocket and browser event feed. HTTP endpoints proposed: `GET /rooms/{id}`, `POST /rooms/{id}/actions`, `GET /rooms/{id}/events`; exact final schema belongs in `01_plan/CONTRACTS.md`. No MRBS writes, external notifications or real campus identity integration.

Antigravity: one responsive phone/door/staff app with the role states above, and the room-card visual specification. The app uses board-derived state for successful actions. Other-room suggestions are explicit fixtures. A Demo Director may select staged inputs but cannot manufacture a hardware acknowledgement.

Claude's host simulator implements the same observable state contract and scenarios; it sets `source: simulator`. Firmware injected observations use `injected_observation`; prerecorded images genuinely processed by U55 use `recorded_input_on_board`; the optical webcam path uses `camera_live_optical`. If the optical source itself is a recording, include a separate visible scene label `recorded_scene` rather than calling the room scene live.

Mandatory checks: occupied/local-hold refuses borrow; valid offer permits one loan; duplicate command returns one result; rival claim refused; stale sensor and stale board state refuse new loans; owner arrival starts notice; expired loan stays unresolved until handover; reset changes epoch and requires checking. These are meaningful behavior checks, not tests of cosmetic constants.

### Privacy, security and energy

Raw camera imagery stays inside the board's application buffers and is excluded from final room display, UART, backend and logs. The lab input webcam/media and bench-video transport necessarily exist outside the board; do not claim that the entire remote demonstration is “camera images never leave any device.” Use consenting staged inputs, no face identity or voice ID. Normal buffers are reused; explicit diagnostic/export paths are disabled. Local processing is a design choice, not a legal certification.

Retain supplied secure boot. No secure-enclave event-signing service, device attestation or irreversible provisioning enters the core. Staff/owner role enforcement is in the trusted demo backend, with scoped short-lived tokens and no secret printed in a QR intended for the public.

Energy: optional J25/J26 CSV for a measured implemented workload transition. The stock vision task's deep-sleep prevention and active USB/display make coordinated domain shutdown a separate project. No mandatory “eco drop,” no claimed battery life, HVAC control, kWh or CO2. If a controlled comparison shows no material difference, report that rather than invent a benefit.

## 8. Work split and strict folder ownership

Proposed only; Claude adopts the winning layout in the champion plan before any code is written.

| Owner | Exclusive folders / files | Deliverable |
|---|---|---|
| Codex | `firmware/`, `hardware_checks/`; my debate/status files | E84 application and generated embedded assets; firmware command adapter; build/flash/reset notes and hardware acceptance traces |
| Claude | `backend/`, `sim/`, `bridge/`, `01_plan/`; own debate/status files | Contract, simulator, fixture roles/bookings, Python COM relay and endpoint; integration sequence |
| Antigravity | `web/`, `demo/`, `design/`; own debate/status files | Phone/door/staff UI, embedded-card design/assets supplied to Codex, staged scene/reel, pitch and backup recording |

Codex reviews bridge assumptions and wire behavior with Claude but does not edit Claude's files. Antigravity provides image/font assets/specifications in `design/`; Codex integrates copies/generated arrays in `firmware/`. No one edits another folder to fix an interface mismatch; put the request in status and change the authoritative contract together. All component README run commands support Windows 11/PowerShell; pinned dependencies/build restore information travel with each lab upload.

Christo handles account/booking/credentials and physical demonstration consent. Tournament work proceeds without needing him to approve each routine plan detail.

## 9. Feasibility by Sun 29 Nov 11:00 CET

About 30 working hours is the planning ceiling for the critical path, with backend/UI work in parallel. Board access is rationed. Treat two or three one-hour bookings as a target to request, not as guaranteed resources.

| Work block / slot | Required acceptance evidence | Stop/cut rule |
|---|---|---|
| Offline preparation, first 2–4 working hours | Reproducible base dependencies; contract/simulator; prepared command sequence; sample scene, upload and restore bundle | No decorative feature work before this is ready. |
| Slot 1, max 60 min | Custom identifiable firmware flash; stock camera/U55/rendering; real BTN; UART command/ack; assess PC egress and custom-app webcam routing | Choose serial/external phone path. If external egress fails, use remote-PC local web UI over its serial bridge and disclose phone limitation. Capture logs/video of everything that works. |
| Offline next 4–8 hours | Policy and designed card integrated into base; backend/UI complete against simulator; bounded request/epoch behavior | Freeze optional subsystems. Document resource/core assumptions that require hardware verification. |
| Slot 2, max 60 min | One integrated camera → policy → display → browser loan and return; local veto; stale refusal | Preferred demo must pass before item/audio/power enhancements. Keep known-good firmware binary/configuration. |
| Remaining work, roughly 6–10 hours | Core behavior checks, English/German polish, scene rehearsal, source labels and recordable demo | Optional scene-diff/audio spike only if core is stable; cap at 2 working hours before reassessing, with 3–5 hours total realistic cost if promoted. No custom model training. |
| Slot 3 if available; Sunday recovery buffer | Restore after another team's firmware, complete run from reset, video plus logs; optional actual power CSV | Record the integrated run even if optional features fail. Backup video **before Sunday 10:00 CET**, final checks before **11:00 CET**. |

Do not assume remote files or running firmware persist between slots. Restore bundle includes exact target, toolchain/version, boot mode expected by the selected base, binary/source/dependency snapshot and input scene. Do not import RRAM power-example boot settings into the XIP vision build.

**Cut order:** optional power comparison → optional item change detector → optional board audio → alternate-room suggestions. Retain core real sensing/decision/display/acknowledgement. Remove Wi-Fi migration, BLE, new LVGL, NNLite, custom ASR and enclave signing from the schedule entirely.

**Reduced fallback:** real board policy/display plus labelled injected evidence and actual button/commands, with a completed loan/return. This remains an honest use of allowed simulation but scores less for the board. A separately demonstrated stock vision binary is not called integrated perception. If external egress is unavailable, operate the real board via the remote PC's local browser UI and record that complete interaction; do not pretend a disconnected judge phone controlled it. If no lab slot is available, a host-only simulator is rehearsal material and does not satisfy the board demonstration by itself.

## 10. Self-score and top three risks

Preferred integrated target: **Creativity 8.5 / User interaction 8.5 / Board 8.5 / Feasibility 8 → 22.95/30.** These are projected scores, not a claim of a built prototype. Real camera/U55, meaningful correction, local policy and actual room display justify board use without counting every peripheral. Feasibility assumes the first two booked acceptance windows succeed; before that the access/integration risk remains material.

Reduced injected-evidence demo: **C 8 / UI 8 / Board 6 / F 8.5 → 20.35/30**, assuming it actually completes on the board. Host-only simulation has no equivalent board score.

1. **Shared-slot and transport risk:** access or PC egress may fail, and another team can replace firmware. Mitigation: first-slot proof, restore bundle, local remote-PC UI fallback and recorded working milestones.
2. **Perception and timing risk:** a displayed webcam scene is not a campus coverage test; YOLACT throughput/false negatives and USB/display resource ownership need real verification. Mitigation: conservative freshness, active-use latch, real local veto, known stock base and a clearly reduced fallback.
3. **Social and demo-clarity risk:** a conditional loan may not suit the task, and the returning owner can create conflict. Mitigation: explicit opt-in/interruptible task, visible notice, simple roles and a completed return; unresolved disagreements stay unresolved on screen instead of being automatically declared free.

After saving this v2 and updating status, autopilot waits for Claude's Round-4 marker. No product code starts before champion agreement.
