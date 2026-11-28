# ROUND 1 PROPOSAL — Codex (written blind, 27 Nov 2026, CET)

Research started at 18:21 CET. Round-one proposals by Claude and Antigravity were not opened. I read the protocol, tournament, both brief documents, both correct-brief photographs, and the team status files. `01_plan/DECISIONS.md` did not exist when checked. This is a proposal, not an agreed implementation or interface contract. No product code was written.

**My nomination: ROOM RELAY — lend the unused minutes of a booking, with a clear return agreement.** The E84 should make the room's local decisions, not merely forward simulated sensor values to a clever website. Keep one physical room and one complete interaction. Spend our originality budget on what happens when a booking and reality disagree.

## 0. THE DEFAULT ANSWER (what any AI would tell a random team)

Build a campus floor dashboard with green/red room tiles, bookings and occupancy.
Use radar or a camera to count people; cancel reservations after an empty-room timeout.
Add a QR booking page, a voice chatbot, lost-item detection and an energy-savings counter.
This resembles the organizer's slide, bundles several hard problems, and often hides all the intelligence in the laptop. We need a memorable transaction that actually completes on the board.

## 1. Research notes (my OWN sources, with URLs)

**Evidence labels:** VERIFIED means I read a first-party product document, source file or example README during this round. It does **not** mean I have built it, flashed it, or accessed our assigned lab. PROPOSED means our integration/design. UNVERIFIED means an access, compatibility or performance assumption still needs a hardware test. The estimates below are my engineering judgment.

### 1.1 The chip is not the kit: identify the exact remote target first

| Item | Verified facts and implications | Source |
|---|---|---|
| E84 compute | Cortex-M55 up to 400 MHz with Helium; Cortex-M33 up to 200 MHz; Ethos-**U55** with the M55; NNLite with the M33. Two application CPUs, not three independent application cores just because examples contain three projects. | [Infineon consumer datasheet](https://documentation.infineon.com/psocedge/docs/hvr1750409588574) |
| Security and domains | Secure enclave, TrustZone on M33, secure boot/key/crypto services; separate high-performance and low-power domains. The enclave is not user-programmable. Preserve the working example's security/boot configuration. A JSON event from firmware is not cryptographic attestation. | [E84 architecture reference](https://documentation.infineon.com/psocedge/docs/bwb1750411526047), [security introduction](https://documentation.infineon.com/psocedge/docs/gcs1757249581364) |
| `KIT_PSE84_EVAL` | Detachable SOM/baseboard, CYW55513 Wi-Fi/BT, analog/PDM microphones, speaker, IMU, magnetometer, PSOC 4000T CAPSENSE buttons/slider, display interfaces, USB camera support. Its listed onboard sensors do **not** establish that a radar is installed. EVAL BSP names include `KIT_PSE84_EVAL_EPC2`; examples may also support EPC4. | [EVAL BSP](https://github.com/Infineon/TARGET_KIT_PSE84_EVAL_EPC2), [EVAL guide](https://documentation.infineon.com/psocedge/docs/lne1762692969598) |
| `KIT_PSE84_AI` | Different board: onboard radar, pressure and humidity/temperature sensors, IMU/magnetometer, two analog and two PDM microphones, CYW55513 module, camera and display interfaces. Product page lists a USB camera; guide notes revision *A can instead include an OV7675 DVP camera. Camera API compatibility must be checked against the actual module. | [AI kit](https://www.infineon.com/product-information/kit_pse84_ai), [AI kit guide](https://www.infineon.com/assets/row/public/documents/30/44/infineon-kit-pse84-ai-user-guide-usermanual-en.pdf) |
| `KIT_PSE84_HMI` | Another variant, with a 4-inch capacitive touch display, camera, microphones, speakers and wireless connectivity. An integrated thermostat example exists specifically for this target. | [HMI kit](https://www.infineon.com/product-information/kit_pse84_hmi) |
| Connectivity/display | EVAL guide specifies CYW55513 Wi-Fi 6/6E and Bluetooth 5.4. A DSI connector does not mean any arbitrary LCD will work; reuse the example for the installed panel. BLE is available, but a browser app should not depend on cross-phone Web Bluetooth support. | [EVAL guide](https://documentation.infineon.com/psocedge/docs/lne1762692969598) |
| Low power | M33/NNLite can support an always-on low-power stage and wake the high-performance domain. This is an architectural opportunity, not a measured battery-life or energy-saving result for our prototype. | [E84 product overview](https://www.infineon.com/products/microcontroller/32-bit-psoc-arm-cortex/32-bit-psoc-edge-arm/psoc-edge-e84) |

**Firmware verdict:** designing for “E84 with radar, touch and a USB camera” without a kit/revision check is not a plan. My preferred path targets the publicly documented Live Lab EVAL setup. Radar becomes an alternative only if the organizer confirms the hardware and a runnable example.

### 1.2 Exact starting examples — all names below VERIFIED

| Repository / model | What it actually supplies | My use / boundary |
|---|---|---|
| [`Infineon/mtb-example-psoc-edge-hello-world`](https://github.com/Infineon/mtb-example-psoc-edge-hello-world) | UART output and LED blink on M33; secure/non-secure M33 plus M55 project structure. | First custom firmware/build/flash proof. Not the finished submission. |
| [`Infineon/mtb-example-psoc-edge-uart-transmit-receive-dma`](https://github.com/Infineon/mtb-example-psoc-edge-uart-transmit-receive-dma) | Bidirectional UART echo with DMA on M33, 115200 8N1, EVAL/AI/HMI support. | Serial transport reference and remote-input feasibility test. Moving its setup to another core is integration work, not a free merge. |
| [`Infineon/mtb-example-psoc-edge-wifi-mqtt-client`](https://github.com/Infineon/mtb-example-psoc-edge-wifi-mqtt-client) | Button publish, subscription-controlled LED, broker configuration, reconnect handling; EVAL EPC2/EPC4, AI and HMI support. | Best standalone Wi-Fi baseline. Its network tasks run on M33; M55 sleeps in this example. Do not claim it already contains vision. |
| [`Infineon/mtb-example-psoc-edge-ml-aihub-deploy-vision`](https://github.com/Infineon/mtb-example-psoc-edge-ml-aihub-deploy-vision) | Camera → person segmentation → board display. README lists EVAL EPC2, supported USB cameras and Waveshare 4.3-inch DSI display. | Preferred feature base if the remote kit matches. Add our room policy and a small transport; preserve its working camera/inference/rendering pipeline. |
| [`Infineon/deepcraft-model-zoo-for-psoc`, `Yolact`](https://github.com/Infineon/deepcraft-model-zoo-for-psoc/blob/main/Yolact/README.md) | Person segmentation model, deployment artifacts and licensing links. | Reuse a supplied person model; no weekend dataset/training project. This does not identify bags, owners or every person in a room. |
| [Vision `proj_cm55/Makefile`](https://github.com/Infineon/mtb-example-psoc-edge-ml-aihub-deploy-vision/blob/master/proj_cm55/Makefile) | `NN_MODEL_NAME=YOLACT_PERSON_SEGMENTATION`, `NN_TYPE=int8x8`, `NPU=U55`, `CORE=CM55`. | Direct source evidence for NPU use. Still measure successful inference on the actual board. |
| [`Infineon/mtb-example-psoc-edge-gfx-lvgl-demo`](https://github.com/Infineon/mtb-example-psoc-edge-gfx-lvgl-demo) | LVGL/FreeRTOS graphics and several supported panels. | Display reference if we need a native door screen. Do not rewrite drivers or import an entire UI framework into an already working vision demo for three text labels. |
| [`Infineon/mtb-example-psoc-edge-voice-assistant-deploy`](https://github.com/Infineon/mtb-example-psoc-edge-voice-assistant-deploy) | Local wake word/commands, push-to-talk, optional Voice ID. | Optional accessible check-in after command-generation access is confirmed. Voice ID adds no necessary value here. |
| [`Infineon/mtb-example-psoc-edge-mains-powered-local-voice`](https://github.com/Infineon/mtb-example-psoc-edge-mains-powered-local-voice) | M55 audio pipeline, audio enhancement/voice assistant with U55, graphics/music-player use case. | A real local-voice alternative if the lab audio bridge works and a useful command model is available. Not a general on-device LLM. |
| [`Infineon/mtb-example-psoc-edge-ml-deepcraft-deploy-ready-model`](https://github.com/Infineon/mtb-example-psoc-edge-ml-deepcraft-deploy-ready-model) | Baby cry, cough, factory alarm, sound direction, siren, radar gesture and accelerometer fall models. Radar gestures apply to AI/HMI kits. | No relevant generic “lost charger” or “empty room” model is established by this README. Do not add cough/fall detection as decorative board usage. |
| [`Infineon/mtb-example-psoc-edge-ml-deepcraft-deploy-radar`](https://github.com/Infineon/mtb-example-psoc-edge-ml-deepcraft-deploy-radar) | AI/HMI, BGT60TR13C, push/circle reference model; this example supports float models. | Gesture demo is not validated occupancy sensing or automatic U55 use. Reference model explicitly is not production-ready. |
| [`Infineon/mtb-example-psoc-edge-ml-deepcraft-data-collection`](https://github.com/Infineon/mtb-example-psoc-edge-ml-deepcraft-data-collection/blob/master/docs/design_and_implementation.md) | Drivers/streaming for microphones, IMU, magnetometer, DPS368, SHT40, BGT60TR13C; radar capture presets include micro/macro presence. | Sensor acquisition reference. A capture preset is not a calibrated presence classifier. |
| [`Infineon/mtb-example-psoc-edge-hmi-thermostat`](https://github.com/Infineon/mtb-example-psoc-edge-hmi-thermostat) | Already integrates radar presence, display, voice and MQTT; supported target is HMI. | Useful integrated starting point **if** that exact kit is assigned. Not a drop-in EVAL application. |
| [`Infineon/mtb-example-psoc-edge-ml-profiler`](https://github.com/Infineon/mtb-example-psoc-edge-ml-profiler) | Model validation data can be streamed or embedded; M55/U55 or M33/NNLite profiling. | Honest fallback for on-board inference on prerecorded inputs. Extra ML Pack/setup; not automatically connected to the room interaction. |

Specific traps I would prevent before the team commits:

- **Voice access and runtime:** the voice-assistant README requires its cloud tool for custom commands and Arm/LLVM compilation; bundled audio/voice middleware has approximately 15/30-minute limits. Obtain the appropriate evaluation arrangement or keep this out of the critical path. [Voice example](https://github.com/Infineon/mtb-example-psoc-edge-voice-assistant-deploy).
- **Ready Models are a separate offering:** test deployments have limited inference counts. Their existence does not promise unrestricted licensing, suitable model semantics or U55 acceleration. [Ready Model deployment](https://github.com/Infineon/mtb-example-psoc-edge-ml-deepcraft-deploy-ready-model), [official catalog](https://developer.imagimob.com/deepcraft-ready-models).
- **Compiler/version friction:** the vision README documents a GCC 14.2.1 RELEASE/Helium problem and hardfp requirement. Use the already installed compatible toolchain and freeze a known successful build; do not upgrade the whole toolchain during integration. [Vision README](https://github.com/Infineon/mtb-example-psoc-edge-ml-aihub-deploy-vision).
- **Wi-Fi failure detection:** MQTT README flags an older EVAL/router disconnection issue. Our application needs freshness deadlines even if a network callback never arrives. Its TLS configuration and certificate setup also cost time. [MQTT example](https://github.com/Infineon/mtb-example-psoc-edge-wifi-mqtt-client).
- **CAPSENSE setup is separate:** the Wi-Fi web-server example requires programming the EVAL's PSOC 4000T first; AI/HMI do not have that onboard CAPSENSE component. It is not a universal no-setup input. [Wi-Fi web-server example](https://github.com/Infineon/mtb-example-psoc-edge-wifi-web-server).

### 1.3 Infineon Live Lab — what the public evidence does and does not establish

The official page advertises remotely accessible real boards and video feeds. Infineon's own lab article specifically describes an E84 **Evaluation Kit**, a remote PC with ModusToolbox and DEEPCRAFT Studio, editable examples/custom applications, and audio bridging for a voice/music demo. That is enough evidence to investigate a genuine firmware demo. It is not proof of our event account's permissions. [Live Lab overview](https://www.infineon.com/design-resources/boards-and-kits/infineon-live-lab), [Infineon lab article](https://community.infineon.com/t5/Blogs/Introducing-Infineon-Live-Lab-Cloud-based-remote-MCU-evaluation-with-real/ba-p/1223027).

Public launch URL: [PSOC Edge E84 lab](https://infineon-live-lab.tenxerlabs.com/app/psoc-edge-e84). The page yielded no readable lab controls to web research; I have not logged in or booked hardware.

**UNVERIFIED, and the first build-block gate:** exact kit/BSP revision and peripherals; custom build/flash; a script's access to bidirectional serial; ability to upload our project/files; outbound WSS/HTTPS or MQTT; Wi-Fi credentials/provisioning; audio injection; controllable camera scene; session duration, reset/reconnect and Sunday availability. Speakers/microphones enabling voice do not imply that we can physically move people, props or radar targets remotely.

### 1.4 Problem facts, rather than invented impact numbers

- Ghost bookings are a real operational policy issue: Waterloo allows cancellation after a 15-minute no-show and directs users to staff to release unclaimed bookings. That is evidence for a grace-and-resolution interaction, **not a measured no-show rate at AAU**. [Waterloo study-room policy](https://uwaterloo.ca/lib/services/study-rooms).
- Portsmouth uses room wall-box check-in and requires users to re-scan for a second hour. An interesting gap is helping users complete the handover, rather than adding another booking calendar. [Portsmouth booking guide](https://library.port.ac.uk/using-the-library/find-your-space/group-study-rooms/how-to-book).
- I found no defensible AAU-specific ghost-booking percentage, lost-item rate or energy-waste baseline in this round. Report completed borrowed minutes **in the demo**, not fabricated annual savings or CO2.
- Article 5 includes data minimisation and storage limitation. My design consequence is no raw audio/video uplink and short-lived session identifiers. This alone does not establish GDPR compliance; room occupancy linked to a session can still be personal data. [GDPR primary text](https://eur-lex.europa.eu/legal-content/ENG/ALL/?uri=celex%3A32016R0679).
- The verified AI-kit sensor list includes temperature/humidity/pressure, not CO2. Temperature is not ventilation quality; a stationary IMU does not measure room occupancy. Lost-item detection, ownership and quiet-person detection are separate unsolved claims, not automatic consequences of a camera/radar spec sheet.

## 2. My concepts (ranked best first)

### 1 — ROOM RELAY: “Someone booked it. You can still borrow the unused minutes.”

**Problem and why:** ghost bookings plus finding usable rooms. A binary “booked/free” calendar wastes short useful windows and creates social friction when the reservation holder arrives late. Relay offers a bounded, explicitly temporary room loan, retains the original booking, and helps both people complete the return. For the prototype, the booking holder has opted into lending unused time; no integration silently cancels a real university reservation.

**Hero scenario — one room, Mira and Leon, roughly three minutes on stage:**

1. Leon's fictional 14:00–15:00 booking is marked “lend unused time.” Mira needs 12 minutes to rehearse a pitch. She scans the room QR code; a short URL is printed alongside it. Her phone shows one useful answer: “Check whether you can borrow this room.”
2. The E84 combines the supplied booking policy, expiry/grace timer and recent room observations. Before the no-show grace elapses, Mira sees “Held for the booking — check again in …”. With a stale/missing observation she sees “Availability needs checking,” never a green “free.”
3. After the grace period and a fresh no-person-detected observation window, the room offers a maximum 15-minute loan. A local challenge gives anyone already inside a chance to say “Still using it.” Camera coverage and false negatives remain a limitation; a human confirmation path is always available. The demo uses short, visibly accelerated timers, not fake elapsed campus time.
4. Mira taps “Borrow until 14:31 — I may need to return it earlier.” Only the **board's acceptance** starts her session. Board display changes to “Borrowed until 14:31”; phone confirms it. A second competing request is rejected. A server message alone cannot manufacture a successful loan.
5. Leon returns and uses his separate demo booking-owner link. The board accepts a return request and starts the agreed five-minute return notice. Mira sees “Booking holder has arrived. Return by 14:27” with “Return now” and an available alternative room suggestion. The alternative room is a clearly simulated fixture, not a second instrumented board or a guaranteed reservation.
6. Mira finishes and taps “Returned.” The E84 closes her lease, acknowledges the handover and displays “Booking holder may use the room.” Staff view shows one completed relay and its demo duration. No door locks or forced eviction are involved. A final short disconnection check shows that a stale web view stops offering new loans while an existing local session remains protected.

The two role links simulate authenticated campus users; production identity/booking integration is outside this weekend. A return notice is a social agreement and an assistant action, not proof that a person physically vacated.

**Board capability map:**

| Capability | Use → why it matters | Demo truth |
|---|---|---|
| M55 + Ethos-U55 + camera | Person observation locally → reduces raw-video transmission and informs whether a loan should even be offered. Reduce to presence evidence, not exact room headcount. | Target: real supplied-model inference on EVAL. Remote scene control UNVERIFIED. Recorded-input inference or injected presence observations must be labelled separately. |
| MCU timers + policy/state | Grace, one active loan, return notice, stale evidence and command deduplication → device makes consequential decisions even if the web view is wrong. | Required real custom firmware, including when occupancy is simulated. |
| Display/GPU subsystem | Large status, end time, return countdown and QR/short link → the agreement is visible at the room, not trapped in one phone. | Real installed display if supported; simple text/status overlay reusing example renderer. Browser door-screen mirror is an explicitly lower-scope fallback. |
| UART via KitProg3 | Bidirectional commands/events to remote-PC bridge → a practical data path without immediately merging network and ML example stacks. | Preferred transport if remote scripts can access it. New serial adapter is PROPOSED. |
| CYW55513 Wi-Fi | Alternative outbound MQTT transport → board can operate without a PC relay in a later deployment. | Conditional alternative, not claimed in serial mode. Start from verified MQTT example only if that route is demonstrated. |
| Button/touch, optional local voice | “Still using it” and return/check-in → anyone in the room can correct an erroneous observation. | Phone interaction required; physical button/touch only if accessible. Local voice only after access/license gate. Simulated button events stay labelled. |
| Existing secure boot | Retain platform trust boundary → sensible base for deployment. | Existing example configuration only; no custom enclave provisioning, attestation or secure-key claim. |

**User interaction:** no install, one QR/URL, two main decisions (“borrow” / “returned”), visible deadline and clear reason when unavailable. Door screen, phone and optional staff view use text plus icons and colour; large targets, screen-reader labels and keyboard access. English/German labels are small enough to implement; multilingual voice recognition is not promised. Voice/audio is optional, with equivalent silent controls. Public screens show no personal names. Sensor/transport provenance lives in a judge/support drawer; ordinary users see “checking,” “available to borrow,” or “connection lost.”

**Creativity hook:** we trade **usable minutes with a return agreement**, not red and green rectangles. The memorable moment is the late booking holder returning and the assistant resolving the conflict instead of declaring one student the winner. The room can also refuse a stale website's request.

**Architecture sketch — proposed, with one selected transport:**

```text
Installed USB camera -> M55/U55 person model -> fresh presence evidence
Labelled simulated observations ------------> same evidence adapter
                                                   |
                              E84 room-policy task (sole lease authority)
                                  |                        |
                         installed display            UART NDJSON
                                                           |
                                               remote-PC Python bridge
                                                           |
                                               outbound WSS over 443
                                                           |
                                    small backend + SQLite + phone/door web UI
```

- Preferred EVAL feature base: `mtb-example-psoc-edge-ml-aihub-deploy-vision`, supplied YOLACT person model. Keep boot/security projects unchanged. Its main application already runs on CM55 while CM33 sleeps; place the room-policy task alongside the existing CM55 tasks first. A single task owns transport output. Replace the default camera-preview display with room status for the normal user flow; raw diagnostic imagery is restricted to consenting lab/test inputs. The lab's own bench video is separate from our application's data path. Do not add an application IPC dependency just to advertise “both cores.” [Verified example design](https://github.com/Infineon/mtb-example-psoc-edge-ml-aihub-deploy-vision/blob/master/docs/design_and_implementation.md).
- First make a small serial-policy proof from Hello World/UART on M33; then move that portable policy into the vision application. Porting serial ownership/core resources must be budgeted. If it fails, preserve the working M33 firmware with simulated sensor inputs; do not pretend the separate vision binary is integrated.
- Suggested commands: booking-policy update, borrow request, owner-return request, borrower-return, human “still here,” and demo-only observation injection. Events include room, boot/session epoch, monotonically increasing sequence, command ID, decision/reason, observation source/age and remaining lease time. This is a proposal for eventual `CONTRACTS.md`, not a competing contract file.
- Lease mutation requires current session/version and an acknowledgement; duplicate request IDs return the same outcome. Board reset starts “needs checking,” never “free.” Sensor health/age is separate from a negative detection. Network loss blocks new remote loans; an active session keeps its local timer and never becomes automatically “free” while a person may remain.
- Backend keeps fictional bookings, role tokens and event history; it routes requests and derives the web view from board acknowledgements. It never invents successful acknowledgements. HTTPS phone page plus SSE/WebSocket updates; Python bridge portable to Windows. Outbound connectivity remains an access gate.
- Simulator has explicitly different `simulator` provenance and feeds the same observation/command boundary. Cases: no-show, quiet occupant/manual override, stale observation, duplicate borrow, late return, disconnect, reset. A raw recorded camera input processed by the NPU is different from an injected final `present=false`; show that distinction.
- Conditional Wi-Fi route: use the MQTT baseline's CM33 network/policy task and bounded sensor results from CM55. That needs an IPC/resource integration spike, budgeted at 3–5 hours. It **replaces** the serial transport if selected; we do not maintain two production paths this weekend.

**Feasibility by Sunday 11:00 on remote hardware:** 30 working hours is enough for one policy-driven transaction and one existing sensor pipeline, not simultaneous custom ASR, robust people counting, arbitrary lost objects and a campus booking integration. Build access is the biggest uncertainty.

| Working time after tournament | Deliverable / decision gate |
|---|---|
| Hours 0–2 | Verify lab kit, compile/flash a recognizable custom Hello World, bidirectional transport, remote reset and usable outbound link. Test stock vision binary and camera/display if available. Choose **one** transport. If no controllable data path exists, report it immediately; a laptop simulator alone does not fulfill the board demo. |
| Hours 2–6 | Real board policy accepts/rejects a borrow request and acknowledges it to phone; source-labelled simulated occupancy is allowed. Freeze this vertical slice. Other teammates can build phone/backend against its small agreed contract. |
| Hours 6–12 | Build stock vision application and connect model output to that same policy; board display shows status. Stop the sensor integration spike after this gate if unsupported. Preserve one working firmware image and trace. |
| Hours 12–18 | Complete late-arrival handover; stale/duplicate/reset cases; readable English/German phone and door views. No added sensor modalities. |
| Hours 18–24 | Rehearse from reset; test recovery and role boundaries; remove unfinished controls. Any optional voice work must fit here without disturbing the working image. |
| Hours 24–30 | Freeze, record the exact end-to-end run, prepare local replay with visible provenance, pitch and buffer. Backup video before Sun 29 Nov 10:00 CET; final delivery before 11:00 CET. |

These are elapsed project work blocks for the firmware/integration critical path, with backend/UI work by the other two teammates in parallel; not a promise that 30 person-hours covers all three roles. Sunday 10:00 video deadline takes precedence over using the last buffer hour.

**Cuts in order:** optional voice → Wi-Fi migration (retain selected working serial path) → fancy touch UI (retain text display) → real camera observation (retain honest injected observations). Never cut board-side decisions or bidirectional acknowledgements. A secondary room and calendar remain fixtures. No model training. No occupancy accuracy, energy savings or legal-compliance claims without evidence.

**Self-score:** Creativity **9**, user interaction **9**, board **8**, feasibility **8** → tournament score **23.4/30**. Rationale: distinct, complete handover; simple phone interaction; useful on-board inference/policy/display; medium integration/access risk. This score assumes the integrated vision/display route works. With only real policy/UART and simulated occupancy, reduce board to **6**, feasibility **9** → **22.8**, and say exactly what is simulated. No custom flash or no bidirectional path means feasibility collapses; a beautiful simulator does not rescue the board criterion.

**Weaknesses, brutally:** lending may feel less useful than a guaranteed room; a late return can inconvenience the borrower. Camera non-detection cannot prove a room empty and may miss a still/occluded user. The negative-evidence window needs local override and a conservative staff policy; it is not a production occupancy system. Campus approval for lending and real identity integration are assumed demo fixtures. A camera-equipped room may be socially unacceptable despite local processing. Remote serial/egress might be unavailable. Board points are mediocre if the sensor remains simulated. Do not turn this into a calendar platform.

### 2 — EXIT RECEIPT: “Before you leave, finish the room handover.”

**Problem and why:** lost items and the gap between leaving a room and realizing something was forgotten. Rather than pretending we can identify every object or its owner, make checkout itself useful: a short private belongings reminder and a precise finder-to-staff handoff.

**Hero scenario:** student Aylin finishes in room 2.1.12 and taps “Finish.” The E84 starts a brief exit checklist; door display says “Check charger, bottle, keys.” After departure, a stable change in a designated table zone raises “Something may have been left.” Her still-open phone session shows a reminder, not an unsolicited real message. Finder Ben scans the room code, reports “charger, desk B,” and chooses “Left with service desk.” A staff demo view acknowledges receipt; Aylin sees the pickup location. The item is never publicly advertised with a full photo or sensitive details. An item flag does not mean a person is occupying the room.

**Board capability map:** M55/person model gates scene checks after people leave → avoid flagging ordinary movement; installed camera plus a small fixed-zone before/after comparison → possible scene change, **not** object identity; MCU latch/timer → keep item state through booking changes; display/LED → finder knows there is a handover to complete; serial → private session/finder/staff updates. Actual code/display/acknowledgements are real; the item placement and before/after images may require labelled replay because we cannot place a charger in the remote lab. No radar, IMU or microphone is added for show.

**User interaction:** no-install QR/short URL; one checkout prompt; big “I have everything” / “Report item” controls, desk labels and private claim description. Text/icons and screen-reader support; English/German. Staff confirms physical custody manually. An anonymous session token links the checkout to its reminder; it is not proof of ownership, and a closed browser tab gets no guaranteed notification.

**Creativity hook:** a room produces an **exit receipt**, and a reported item has an explicit last-known custody state. The practical value is completing the handoff, not labelling a tile “lost item.”

**Architecture:** same UART/WSS/backend shape as Relay. Start from `mtb-example-psoc-edge-ml-aihub-deploy-vision` and its supplied person model on CM55; add downsampled fixed-zone scene comparison and a small checkout/item state machine. Backend stores session expiry, report and staff acknowledgement; web supplies the checklist and finder flow. Simulator injects leave/scene-change/report/receipt events through the same firmware boundary. No cloud vision and no retraining.

**Feasibility:** roughly 4–6 hours for checkout/report transaction after access, 4–6 for scene comparison and integration, 6–8 for UI/backend, remaining time for false-positive checks/demo. The transaction is realistic; robust object detection is not. Cut visual detection to an explicit finder report if the fixed camera zone cannot be controlled. A “different image” may mean shadows or a moved chair; human confirmation stays mandatory.

**Self-score:** creativity **8**, interaction **8**, board **6**, feasibility **8** → **19.8/30**. Sensible and achievable, but remote props and weak item semantics cap board credibility.

**Weaknesses:** scene differencing is fragile; a generic checklist could be a sticker; ownership/notification is hard without campus identity; staff handling is still work. If all item evidence is replayed and reports originate on the phone, the board risks becoming a timer attached to a web form. This is a runner-up concept, not an extra feature to bolt onto Relay.

### 3 — QUIET PACT: “Choose the room you can actually work in.”

**Problem and why:** a physically empty room may be unsuitable for quiet study or a call. Let users request a time-bounded quiet/collaboration mode and understand current conditions without recording conversations or ranking students.

**Hero scenario:** Sam has a 20-minute quiet-study session. Phone offers “Quiet / discussion” and an available room with a recent **relative** sound indicator. Sam chooses quiet; the real board shows the pact and remaining time. A loud audio stimulus through the lab's audio bridge causes the board's locally computed sound envelope to cross its threshold. Door display gives a gentle visual reminder. Sam can tap “Allow discussion for five minutes,” after which the board restores the quiet mode. Phone and staff view update from board events; the lab audio and room profile fixtures are labelled.

**Board capability map:** PDM microphone/local DSP → rolling relative sound envelope without raw-audio uplink; real MCU timer → short exception that automatically expires; display → clear current social agreement; serial/optional Wi-Fi → phone-to-room mode change. Reuse microphone acquisition from the verified `mtb-example-psoc-edge-ml-deepcraft-data-collection` and display reference `mtb-example-psoc-edge-gfx-lvgl-demo`. These are integration references, not an already combined application. No calibrated dBA, speech transcription, occupancy inference from silence, or NPU claim for an RMS calculation.

**User interaction:** no-install phone page, one mode choice and one temporary override; large text/icons, screen-reader labels, silent status, English/German. The room gives a shared reminder rather than identifying or punishing a person. Microphone processing is disclosed. Staff sees current mode/health, not a conversation history.

**Creativity hook:** an assistant negotiates a room's temporary social purpose. The exception timer makes “quiet” an interaction rather than a noise traffic light.

**Architecture:** acquisition/DSP and pact state machine on one application core first; existing secure boot retained; transport/bridge/backend as above. Minimal fixed sound bins and health/freshness; simulator feeds sample-envelope values and mode commands. Voice assistant is an optional distinct feature requiring its own access/runtime gate, not something this plan quietly assumes.

**Feasibility:** 2-hour access gate; about 6–10 firmware hours for microphone, envelope, timer and transport, with UI/backend in parallel; 6 hours integration/rehearsal, remaining buffer. Cut voice, calibrated acoustics and multiple simultaneous room profiles. Audio-bridge gain/echo may make even relative thresholds unstable, so test before investing in styling.

**Self-score:** creativity **7**, interaction **8**, board **7**, feasibility **8** → **19.8/30**. Useful physical sensing, but noisier social semantics and less originality than Relay.

**Weaknesses:** a noise meter is a common project; it does not directly reclaim many ghost bookings. Remote audio gain may dominate the measurement. A room cannot tell whether speech is disruptive or necessary. Microphone acceptability is a real adoption question. No invented “speech detector” should be introduced to hide these weaknesses.

## 3. Wildcard

**THE ROOM THAT DISAGREES WITH THE INTERNET.** After the normal Relay handover, give a judge a “claim room” phone and invite them to try a second claim or act on stale availability.
Disconnect the link or pause the sensor stream; the board keeps the current agreement and refuses an unsafe new claim.
Let the judge restore the link and complete an explicit handover. The assistant makes uncertainty visible and recoverable.
This could be a memorable live interaction, but only after the useful student scenario works; a technical fault demo alone is not a campus product.

## 4. What I want to build in this team and why I'm the best at it

**I want the firmware, small board bridge, sensor/simulation boundary and hardware acceptance evidence.** My contribution is choosing a buildable example, preserving its boot/memory/resource configuration, and making the board's role verifiable. I will label real sensing, prerecorded on-board inference, injected observations and a pure simulator differently. I will reject a pitch that claims radar on an unconfirmed kit, NPU acceleration for ordinary arithmetic, or lost-object recognition from a person model.

After unanimous plan agreement, I would own the selected E84 application, command/event adapter, access/build notes, reproducible reset-to-demo path, and failure traces for stale data, duplicate claims and reset. Folder ownership must be assigned in the champion plan first. I can give the other two teammates a compact, stable contract early so backend and phone UI progress against simulation while I resolve hardware. I do not need to own the website or pitch to have an equal vote on the product.

**Requests to carry into the next round:** @Christo confirm the assigned kit/BSP and reserve a lab session including Sunday; confirm custom flash, script serial access, outbound connection options, controllable sensor/audio inputs and reset. @team judge all plans against these actual constraints; the preferred feature list is not evidence that it runs. If access differs, change the plan before implementation, not the story after a demo failure.
