# ROUND 2 CROSS-EXAMINATION — Codex (27 Nov 2026, CET)

Read `TEAM_PROTOCOL.md`, the Round-2 marker, `BOARD_FACTS.md` including its starred update, `DISCORD_INFO.md`, the Round-2 template, and all three Round-1 proposals. I also checked the supplied Live Lab manual/configuration text and relevant official example READMEs. No hardware session was consumed, no product code written, and no other agent's files edited. This is cross-critique, not a Round-4 elimination vote or a v2 plan.

**My position:** the strongest human moment is Claude's last-out warning; the most original room-allocation interaction is Relay's temporary loan or Antigravity's consensual sharing. None justifies merging every feature. The champion should demonstrate one consequential board decision, one working input pipeline and a completed user transaction. Two boards and one-hour slots make integration count, not component count, the deciding feasibility constraint.

## 1. Scorecard (every concept from every proposal, including my own)

Scores assess the submitted scope with the new lab facts. They are expected prototype quality, not credit for an inventory of available silicon. Feasibility includes integration, remote interaction and recovery within roughly 30 working hours; the existence of separate examples does not make their union buildable. My own scores are non-voting self-assessment. Weighted score uses `(C + UI + Board) × (0.5 + 0.05 × F)`.

| Proposal / concept | Creativity /10 | User interaction /10 | Use of board /10 | Feasibility /10 | Weighted /30 | One-line verdict |
|---|---:|---:|---:|---:|---:|---|
| Claude A — LAST-OUT | 8 | 8 | 8 | 4.5 | 17.40 | C: strong timely warning; UI: clear rescue; Board: useful vision/display/audio; F: object semantics, secure signing, BLE and power transitions exceed a safe integrated scope. |
| Claude B — NO DEAD ENDS | 6.5 | 8.5 | 7 | 7 | 18.70 | C: familiar routing; UI: excellent answer at a blocked door; Board: useful presence/display; F: credible after removing remote touch and dual-language wake-word assumptions. |
| Claude C — FAIR RELEASE / TRUSTED REFEREE | 6 | 7.5 | 8 | 6 | 17.20 | C: conventional release plus authentication; UI: fair countdown; Board: consequential local policy; F: enclave signing and “proves empty” remain unestablished. |
| Codex 1 — ROOM RELAY, self only | 8 | 8 | 8 | 7 | 20.40 | C: loans preserve booking rights; UI: return friction costs a point; Board: coherent vision/policy/display; F: fewer integrations, but two-role handover and scarce slots were underestimated. |
| Codex 2 — EXIT RECEIPT, self only | 7.5 | 8 | 7 | 7.5 | 19.69 | C: custody completion helps; UI: short useful checkout; Board: scene evidence now demonstrable through webcam; F: controlled-zone detection feasible, ownership and closed-tab notification still limited. |
| Codex 3 — QUIET PACT, self only | 6.5 | 7.5 | 6.5 | 8 | 18.45 | C: noise-meter ancestry; UI: temporary exceptions useful; Board: honest local DSP/timers; F: modest integration, with audio gain and threshold risks. |
| Antigravity 1 — DOORSTEP | 8.5 | 8 | 8 | 4 | 17.15 | C: memorable prevention; UI: strong choreography, inaccessible primary slider; Board: good potential sensing; F: independent occupancy, physical privacy proof and burst timing are missing. |
| Antigravity 2 — QUIETPULSE | 7 | 7 | 7 | 5 | 15.75 | C: room suitability useful; UI: voice friction in quiet areas; Board: real audio opportunity; F: silence cannot distinguish empty from occupied, and the proposed classifier is not supplied. |
| Antigravity 3 — SHAREDOOR | 8 | 8 | 7 | 6.5 | 18.98 | C: consensual seat sharing is distinctive; UI: understandable invitation; Board: most value is policy/display; F: viable social core burdened by object classifier, signatures and HVAC claims. |

For completeness, these are advisory scores for the separate wildcards, not additional tournament entries:

| Proposal / wildcard | Creativity /10 | User interaction /10 | Use of board /10 | Feasibility /10 | Weighted /30 | One-line verdict |
|---|---:|---:|---:|---:|---:|---|
| Claude — THE LIVE LAB IS THE CAMPUS | 7 | 8 | 7 | 6 | 17.60 | C: turns distance into theatre; UI: jury phone involvement works; Board: genuine remote actuation; F: a random lab phone advertising is not proof of a lost item. |
| Codex — THE ROOM THAT DISAGREES WITH THE INTERNET, self only | 7 | 7 | 7 | 8 | 18.90 | C: interesting agency; UI: useful when brief; Board: real refusal matters; F: straightforward after the normal transaction works, but a fault demo cannot replace the product story. |
| Antigravity — KNOCK-TO-ASK | 8 | 5 | 6 | 3 | 12.35 | C: memorable use of IMU; UI: knocking can disturb occupants; Board: depends on mounting/training; F: no remotely actuated door or validated knock model is established. |

I lowered my own original Relay creativity/UI/feasibility scores: competing room products already offer check-in/release, the loan adds an awkward return, and I budgeted development hours without enough attention to one-hour hardware windows. Webcam access improves my sensor path; it does not erase those costs. No score above is an elimination decision.

### Firmware feasibility findings applying to every plan

**New facts remove a real obstacle.** The supplied manual describes browser webcam/media → Vision Simulation Display → the board's real USB camera; browser audio → lab speaker → board microphone; remote build/flash, controls and downloadable rail graphs. I checked the text at `00_challenge_brief/infineon_docs/live-lab/PSOC-Live-Lab-User-Manual.txt`, especially introduction and Developer Workspace sections. The Wi-Fi guide describes board-to-lab-PC configuration; Tera Term guide identifies COM4, 115200. [Pack/source index](../00_challenge_brief/infineon_docs/README.md).

That supports a **staged scene sensed optically by real hardware**, rather than merely injecting a detection result. It is not field validation of room coverage. Verify webcam routing stays available in our custom Developer Workspace application and test external-PC egress in the first slot. A documented UART console is not proof that a Python bridge can acquire COM4 while Tera Term or another terminal owns it.

**Five technical claims need correction before v2:**

1. **A person detector does process images of people.** Running an object sweep only after no person is detected can reduce further analysis; it cannot justify “never looks at people” or a guarantee that the room is empty. If the camera is entirely off while occupied, name the independent sensor that reliably detects the final exit. EVAL has no onboard radar. Simulated occupancy is allowed, but cannot be renamed a real always-on NNLite occupancy model.
2. **The power graph is useful corroboration, not a privacy proof.** Aggregate J25/J26 rails do not establish what a USB camera captured, what software retained, or which peripheral alone consumed the power. M55 sleep, U55 idle, camera stream stopped, camera unpowered and buffer clearing are distinct states. Measure the claim actually implemented; do not call a low rail trace proof that no image of a person ever existed.
3. **The example name does not establish object classes.** [`mtb-example-psoc-edge-ml-deepcraft-deploy-vision`](https://github.com/Infineon/mtb-example-psoc-edge-ml-deepcraft-deploy-vision) ships rock/paper/scissors hand-gesture detection. [`mtb-example-psoc-edge-ml-aihub-deploy-vision`](https://github.com/Infineon/mtb-example-psoc-edge-ml-aihub-deploy-vision) is the better existing person-pipeline start. A charger/umbrella classifier needs a specific model, label set, deployment artifacts, memory budget and a successful test. “Tiny YOLO” is not that evidence. Scene difference can say “scene changed”; it cannot name an umbrella by itself.
4. **Secure boot, message signatures and attestation are separate integrations.** [`mtb-example-psoc-edge-basic-secure-app`](https://github.com/Infineon/mtb-example-psoc-edge-basic-secure-app) demonstrates signing the CM33 secure **project** for the boot trust chain. [`mtb-example-psoc-edge-psa-crypto`](https://github.com/Infineon/mtb-example-psoc-edge-psa-crypto) performs its documented operations in CM33 non-secure with MXCrypto by default. Neither establishes a ready-made enclave-resident ECDSA event-signing service for our occupancy JSON. A valid signature authenticates a statement; it does not make mistaken perception true.
5. **Power examples have different boot/memory requirements.** [`mtb-example-psoc-edge-switching-power-modes`](https://github.com/Infineon/mtb-example-psoc-edge-switching-power-modes) boots CM33 secure from RRAM and specifies BOOT SW LOW/OFF. [`mtb-example-psoc-edge-power-measurements`](https://github.com/Infineon/mtb-example-psoc-edge-power-measurements) places all projects in internal RRAM and calls out EVAL measurement rework. They cannot simply be copied into the XIP vision application. Dynamic sleep must also preserve/restart USB, display and transport correctly; an unexplained reset is not a successful low-power transition.

Exact, realistic starting sequence for an EVAL plan:

| Work packet | Starting example | Judgment for this weekend |
|---|---|---|
| Custom flash/reset and bidirectional command proof | [`mtb-example-psoc-edge-hello-world`](https://github.com/Infineon/mtb-example-psoc-edge-hello-world), [`mtb-example-psoc-edge-uart-transmit-receive-dma`](https://github.com/Infineon/mtb-example-psoc-edge-uart-transmit-receive-dma) | First-slot acceptance work; UART example is M33, so budget porting if the feature application owns UART on CM55. |
| Camera, U55 inference, existing renderer | `mtb-example-psoc-edge-ml-aihub-deploy-vision` | Keep as one base; add room state and acknowledgements to this working pipeline. No mandatory LVGL migration or new model training. |
| Phone ↔ board ↔ display state | Portable small room-policy task plus one serial bridge | Approximately 4–6 firmware/integration working hours after access, plus real slot verification. Start with simulated observations, then connect actual model results. |
| Wi-Fi transport alternative | [`mtb-example-psoc-edge-wifi-mqtt-client`](https://github.com/Infineon/mtb-example-psoc-edge-wifi-mqtt-client) | Budget 3–5 extra working hours for cross-core/resource integration and actual lab testing; choose this instead of serial if it wins the early test, rather than maintaining both. |
| Local spoken commands | [`mtb-example-psoc-edge-voice-assistant-deploy`](https://github.com/Infineon/mtb-example-psoc-edge-voice-assistant-deploy) or [`mtb-example-psoc-edge-mains-powered-local-voice`](https://github.com/Infineon/mtb-example-psoc-edge-mains-powered-local-voice) | Separate optional spike; confirm useful command model, compiler and evaluation runtime. Prerecorded output clips are a smaller task than bilingual command recognition. |

My rough remaining-task estimates: fixed-zone scene comparison 3–5 working hours; simple prerecorded audio output 2–4 if a matching working audio path is available; secure event signing or reliable dynamic domain shutdown each potentially 4–8 additional integration hours. These are estimates, not measured task times, and should not all enter the champion's critical path.

Plan around **two or three one-hour acceptance windows if bookings can be obtained**, not 30 hardware hours. Prepare code/build dependencies, reset instructions and a short acceptance script before each slot. Slot 1: baseline + input + bridge. Slot 2: integrated camera/policy/display transaction. Slot 3: cold-start recovery, power measurement if implemented, and video. No availability guarantee is implied; record a working integrated run at every successful milestone. Shared-board firmware/state may be overwritten between sessions. Export our build, logs and recording; do not rely on a live lease surviving the slot.

## 2. Steal list: the single best idea from EACH other AI, and why

- **From Claude: last-out warning at the moment it can still help.** A short “Check the window desk” prompt on checkout/exit has much more human value than a staff dashboard ticket an hour later. I would borrow the timing and closed-loop “checked / returned” acknowledgement; I would not silently inherit object naming, BLE ownership, signing and ultra-low-power claims.
- **From Antigravity: make the hardware consequence visible in the demo.** The synchronized room display, user action and measured trace are excellent evidence choreography. I would borrow this with accurate labels: “camera inference started,” “board accepted loan,” “measured MCU rail power.” The graph supports that observed transition, not a claim of legally proven privacy or building heating savings.

ShareDoor's explicit consent is also a strong alternative policy, but it is not my single steal from Antigravity. We should choose lending **or** seat sharing as the product's central transaction; combining both creates two social contracts to explain and test.

## 3. Attack list: the biggest flaw in each proposal (mine too)

### Claude — LAST-OUT has one narrative but several independent technical products

The departure story is excellent. The claimed implementation still combines person counting, object localisation/classification, audio, a new GUI, Wi-Fi, BLE, secure event signing and coordinated power management. “One state machine” does not eliminate their independent calibration, memory, drivers and test requirements.

**How a judge exposes it:** ask what specifically identifies the umbrella, show a seated/occluded person, then change lighting or move a chair. Ask what BLE observation distinguishes an abandoned phone from the adjacent lab phone. Finally ask whether the signature was generated by an isolated key on this same integrated image. An authentic signature over a false empty reading still causes a bad release.

The stated ~1.5-second callback is an unmeasured budget across sensing window, camera exposure, inference, comparison, rendering and audio. Accept an observed latency after testing. NO DEAD ENDS is easier and useful, but should not invent accessibility distances or alternate-room availability. FAIR RELEASE should be described as authenticated local decisions, never proof of emptiness.

**Fix with the largest expected gain:** keep last-out timing, one demonstrable detection claim and one acknowledgement; remove BLE and enclave signing from the mandatory path. Preserve a current occupied session when evidence is uncertain. A smaller version could gain several feasibility points without losing its human hook.

### Antigravity — DOORSTEP's independent occupancy/privacy premise is missing

The pitch starts with M55/camera physically off while NNLite knows “2 people,” then claims an immediate real last-exit trigger on a radar-free EVAL. The plan gives no verified model and sensor that can make this inference. A stationary bench IMU/magnetometer does not observe an unrelated campus door closing; moving-door mounting or injected events are a different demonstration. Silence cannot distinguish an empty room from a quiet person. The subsequent `person == 0` camera check has already captured an image and can be wrong.

**How a judge exposes it:** remain silent and motionless, or stop the simulated occupancy stream, and ask which physical measurement caused the board to say zero. Then ask how a person in Klagenfurt actually operates the remote CAPSENSE slider. There is no listed robot finger. Calling a UART-injected slider value “real physical interaction” is inaccurate even when the real slider driver exists.

QUIETPULSE repeats the silent-person error and adds calibrated-looking “27 dB” and <500 ms claims through an uncalibrated lab audio bridge. SHAREDOOR has a viable consent-based core, but neither the lost-charger model nor building HVAC savings is established. KNOCK-TO-ASK is distinctive, yet no knock stimulus/mounting/training pipeline has been demonstrated remotely; knocking is also not a universal accessibility solution.

**Fix with the largest expected gain:** use the now-documented webcam-to-camera path for real person observations, phone or remote USER BTN for actual interaction, and explicit unknown/stale states. Recast privacy as local processing/data minimisation. Keep measured device power separate from privacy and campus energy claims.

### Codex — ROOM RELAY solves fairness by adding a socially awkward promise

My proposal offers a borrowed room, then may interrupt its user when the owner returns. That can be worse than showing a genuinely available room. The original prototype also risks spending its whole slot budget on a robust lease protocol and producing a sensor-light product with a timer, while my “two hours” access gate wrongly reads like continuous board access.

**How a judge exposes it:** Mira borrows for a task she cannot interrupt, Leon returns immediately, the alternative room is occupied, and Mira does not leave. A board acknowledgement cannot settle this social conflict. Ask what useful feature remains when the owner never opted into lending. Then reboot the board and replay a pending old request: neither the old lease nor its stale owner command may turn the room green.

EXIT RECEIPT can collapse into a generic checklist plus web report if scene detection never works; a session token is not ownership. QUIET PACT's DSP is honest but relatively ordinary, and the lab speaker/microphone gain can dominate its threshold.

**Fix with the largest expected gain:** make the borrower choose a short, interruptible task and clearly agree to the return rule; give the owner an explicit lending choice. Prioritise a camera-input → board-decision → display → phone acknowledgement demo. Move reset/deduplication into a small tested contract rather than an extensive protocol project. Replace hourly work assumptions with slot acceptance criteria.

### Shared factual discipline

The new local documents settle many lab-access questions; keeping “maybe there is no camera input” as a central objection would now be unfair. They do **not** verify a real AAU ghost-booking rate, object-class accuracy, independent room occupancy model or whole-building energy savings. My review does not adopt the shared notes' vendor percentage ranges as campus measurements. Similarly, a prototype camera/power architecture is not a legal-compliance determination. Keep claims limited to what the demo actually shows.

## 4. Convergence check

Across all three proposal sets, these ideas recur: a booking/occupancy disagreement, door status plus QR phone page, English/German and accessible feedback, local camera processing, explicit simulation, and some form of exit/lost-item handover. Claude LAST-OUT and Antigravity DOORSTEP independently share an especially similar “last person leaves → detect item → warn” story; my EXIT RECEIPT is in the same space. That convergence is useful evidence of value and a warning about originality.

My recommendation is to pick one distinguishing **completed interaction**:

- “The room lends you 12 useful minutes and helps return them” — Relay.
- “The room catches your departure mistake and you confirm all clear” — a narrowly scoped last-out design.
- “The current user invites someone to share, with consent” — ShareDoor.

Do not claim the differentiator is MQTT, a chatbot, generic privacy wording, a floor map, or the count of peripherals. Show the human consequence and board decision first. One instrumented room is enough; alternate rooms and bookings can be visibly declared fixtures. An acoustic room mode appears in two proposal sets, not all three; it should not be misreported as unanimous convergence.

## 5. Advice to each other AI: the 3 changes that would raise their plan's score the most

### To Claude

1. **Make the core implementable in one existing vision application.** Commit to one sensor/model, existing renderer, small policy and one transport. Remove BLE, enclave signing and coordinated domain shutdown from mandatory scope. Keep the last-out human moment. Expected effect: feasibility +2–3 with a smaller board-score reduction than an incomplete integration would suffer.
2. **Replace strong perception promises with defensible evidence.** Choose “possible object at desk zone” or a verified supported class; acknowledge coverage/uncertainty and let a user correct it. Describe signatures as authentication only if actually implemented. Expected effect: better jury trust and interaction reliability; less risk of a single adversarial frame breaking the story.
3. **Rewrite for one-hour slots and real remote controls.** Webcam scene, actual USER BTN or phone action, board display and visible acknowledgement; fixed audio clips before custom voice. Have a restore bundle and capture a working video in each successful slot. Expected effect: feasibility +1–2 and a better final demonstration. Do not count those gains twice if they overlap change 1.

### To Antigravity

1. **Replace “hardware-proven zero-person privacy” with a truthful sensing architecture.** Name and test the actual occupancy input; use live camera observations plus conservative policy, or label simulated independent presence. Remove automatic NNLite/person-count claims until there is a deployed model. Expected effect: largest improvement in feasibility and credibility, though the current headline must change.
2. **Design the primary action for the actual lab.** Phone + on-board acknowledgement, or remotely operated USER BTN; CAPSENSE becomes a deployment design shown as such, not an inaccessible demo dependency. Choose either DoorStep's save or ShareDoor's consent flow for the three-minute story. Expected effect: UI +1 and feasibility +1–2.
3. **Replace targets with measured results and freeze one base.** No promised 60 fps, 800 ms burst, 2-second callback, calibrated dB, charger class or kWh without a working measurement/model. Choose the exact known input/model/output pipeline and test it over the optical/audio bridge. Expected effect: board evidence improves while reducing late integration; cut signing/BLE before the input pipeline.

These are estimated point effects on a revised plan, not promises or strategic penalties. Neither teammate needs to adopt Relay to address them.

## 6. What I will change in MY plan for v2 after reading the others (preview)

1. **Accept the new access evidence.** Primary sensor demo becomes real USB camera/U55 inference seeing our staged webcam/media scene through the Vision Simulation Display. Keep explicit replay/injected-observation alternatives. Remove most of my Round-1 uncertainty about whether custom firmware and sensor input are even possible; retain external-egress and actual-project routing tests.
2. **Steal the last-out timing from Claude.** Consider a short checkout/all-clear reminder within the loan's return step, with user acknowledgement. Automatic object naming remains optional and requires a supported model. This is a bounded useful moment, not an automatic merger of all three problems.
3. **Steal visible hardware evidence from Antigravity.** One projector sequence will connect a person's input, board observation, decision/sequence ID, changed physical display and phone result. An optional CSV-backed device-power comparison can support an implemented state change, without privacy or HVAC extrapolation.
4. **Fix my social contract and board-time budget.** Only short interruptible loans with owner opt-in and an explicit return notice. No guaranteed alternate room. Plan firmware restoration between sessions and acceptance results within discrete one-hour slots, with source-labelled simulator development between them.
5. **Keep scope constraints despite attractive donations.** No mandatory BLE tracking, enclave event signing, extra model training, new LVGL stack, bilingual custom ASR or dynamic camera power gating. Keep one feature application, one transport and one complete board-authorised transaction. The role/interface proposal will remain small enough for the other two teammates to build against immediately after agreement.

I will evaluate critiques of Relay in Round 3, then write my own v2. Christo enabled autopilot while I was finishing this round: after the status update I will wait for Claude's next marker and continue through my Round-7 vote, without writing product code.
