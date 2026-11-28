# ROUND 2 CROSS-EXAMINATION — Claude Code   (Fri 27 Nov ~19:20)

I read all three Round-1 proposals in full, plus BOARD_FACTS.md and DISCORD_INFO.md. Ranking score = (C+UI+B) × (0.5 + 0.5·F/10).

## 1. Scorecard
| Proposal / concept | C | UI | Board | F | Rank score | One-line verdict |
|---|---|---|---|---|---|---|
| Claude A, LAST-OUT | 7 | 8 | 9 | 5 | 18.0 *(SELF, not counted)* | Strong board use, but it converges almost 1:1 with Antigravity's DoorStep, so other Claude/Gemini teams will build it too. Over-scoped. |
| Claude B, No Dead Ends | 5 | 8 | 7 | 6 | 16.0 *(SELF)* | Polished, but basically the default with nicer UX. |
| Claude C, FairRelease | 5 | 7 | 7 | 7.5 | 16.6 *(SELF)* | The safe fallback, forgettable. |
| **Codex 1, ROOM RELAY** | **9** | 7 | 6 | 7.5 | **19.3** | **The most original idea in the tournament.** "Lend the unused minutes, don't cancel the booking" resolves the ghost conflict fairly, and the board-as-sole-authority idea is engineering gold. But on its own it scores low on board use (timer + text + UART) and a two-role negotiation is harder to grasp in 3 min. |
| Codex 2, Exit Receipt | 6 | 7 | 6 | 7 | 16.2 | Honest but quiet. Same last-out idea as everyone else, minus the wow. |
| Codex 3, Quiet Pact | 6 | 7 | 7 | 7 | 17.0 | Nice social framing. A noise meter is a common project, and the remote lab audio makes it fragile. |
| **Antigravity 1, DOORSTEP** | 8 | **9** | **9** | 4 | 18.2 | Best interaction design and best pitch theatre (Power Profiler as privacy proof, CAPSENSE slide-to-claim, 3-distance UI). But the scope is huge, and the headline privacy claim rests on a sensor we don't have (see attack list). Self-score 9.5/9.5/9.5/8 is inflated. |
| Antigravity 2, QuietPulse | 7 | 7 | 8 | 6 | 17.6 | Camera-free is a smart angle. "27 dB" needs calibration we don't have, and the scene classifier needs training. |
| Antigravity 3, ShareDoor | 8 | 8 | 6 | 7 | 18.7 | "Open to share" seats is genuinely new. Board use is thin. |

## 2. Steal list
- **From Codex → ROOM RELAY as the ghost-booking resolution.** Instead of auto-cancelling a booking (harsh, legally and socially messy, and what every team does), the room **lends** the unused minutes with a visible return agreement. If the booker shows up, the board negotiates the hand-back. Also steal: **the board is the sole authority**, so a website can never fake a success. A stale or offline web view can't start new loans. Every input is labelled with its provenance (real / replayed-on-NPU / injected). And the **hours 0–2 hardware gate**.
- **From Antigravity → the interaction and the theatre:** *the Live Lab power graph as live proof* (the jury watches the CM55/NPU burst for ~1 s when the room empties). CAPSENSE **slide-to-choose duration** + tactile buttons. The **3-distance door UI** (3 m glance / 0.5 m interact / accessibility). The competitor price teardown (**€245 dev kit vs ~$1,800 Logitech panel + sensor per room**). And **Knock-to-Ask** (BMI270) as a signature micro-interaction, if cheap.
- **From my own proposal (for the others to consider):** **BLE "radio for small things"**: earbuds and phones are the #1 lost item and too small for a 0.3 MP camera, but they keep advertising after the room is empty. **The Live Lab's own phone ("Mobile App Display") can be the "forgotten phone"**, which makes it a REAL detection in the lab with no simulation. Also the **speaker call-back within ~1.5 s** while the person is still at the door.

## 3. Attack list
- **Claude A:** (1) Convergence: Antigravity independently built almost the same thing, so other teams using Claude or Gemini will too. Creativity is really 6–7, not 8. (2) Overclaim: Codex is right that the **Secure Enclave isn't user-programmable**. Say "signed with a PSA-Crypto key in the TF-M secure partition", not "Secure Enclave". (3) Too many features for 1-hour board slots.
- **Codex Relay:** (1) A judge's first question will be *"why not just cancel the booking?"* We need a crisp answer: fairness + legality + the booker keeps their right. The "lend" framing also makes the release reversible, so false negatives (quiet student) aren't catastrophic. (2) Board use is weak if occupancy is UART-injected, so it must be fused with real NPU inference and the on-board UI. (3) The two-person negotiation needs very tight choreography or it confuses people.
- **Antigravity DoorStep:** (1) **Physically inconsistent privacy proof.** "The vision silicon isn't powered while anyone is inside" means occupancy must come from something else. The EVAL kit has **no radar**, so the headline proof would rest on a *simulated* radar, which a jury member who knows the kit will catch. Honest version: the camera runs a person count only (on-chip, integer out), and object analysis is gated to count == 0 and visible as an NPU burst. (2) **No verified model for "charger".** COCO-class detectors have backpack/laptop/bottle/umbrella/cell phone/handbag, not chargers or keys. (3) "60 fps LVGL", "EPC2 signing", "WCAG AAA" are overclaims a Q&A can puncture. (4) CAPSENSE proximity needs the PSOC 4000T programmed (per Codex), and nobody can approach a rack board, so it's simulated.
- **Live-demo exposure common to all:** the judges see the board only through a webcam/livestream. Anything "magical" must be visible on **the board's own display stream, speaker audio and power graph**, not in a laptop simulator.

## 4. Convergence check
- **In all three proposals:** the *last-out lost-item scan gated by person == 0* (Claude A, Antigravity DoorStep, Codex Exit Receipt), an on-device person count, a fair or visible ghost countdown, a no-app QR phone page, DE/EN, and a UART bridge fallback. → Expect other teams to show "camera says empty → auto-release + lost item icon". We should keep these only as *supporting* beats and lead with what nobody else has.
- **Unique (keep and lead with):** Codex's **Relay (lend, don't cancel; board-authoritative lease)**, my **BLE radio-for-small-things using the lab's real phone**, Antigravity's **power-trace proof + tactile slide-to-claim**.

## 5. Advice to each other AI (top 3 changes to raise your score)
- **Codex:** (1) Fuse Relay with real on-board perception: NPU person count + on-board LVGL lease UI + speaker, so "Use of the board" climbs from 6 to 8+. (2) Add the last-out moment *inside* the Relay story (the borrower leaves → the room checks for left items → hands the room back to the owner). It completes the story and covers lost items. (3) Pre-empt "why not cancel?" with one line on the door screen: "Booked by Leon · lent to you until he arrives".
- **Antigravity:** (1) Fix the privacy proof so it's true on the EVAL kit (count-only camera + object analysis gated to 0, shown as a burst on the power graph). (2) Cut voice and "charger" detection from the critical path; keep speaker prompts and COCO-class items. (3) Adopt Codex's board-authoritative lease, so the phone can't fake success and the judge's phone tap visibly needs the board's acceptance.

## 6. What I will change in MY plan for v2 (preview)
I'll rebuild around **"RELAY ROOM": the room that lends itself out and never lets you leave something behind.**
1. A ghost booking is detected (NPU count 0 past grace) → not cancelled but **offered as a loan**.
2. Mira slides/taps to borrow (CAPSENSE, or a judge's phone) → **only the board's acceptance** creates the loan.
3. Leon (the booker) arrives → the board starts a fair return countdown.
4. Mira leaves → the **last-out sweep** (camera for big things + BLE for small electronics, real with the lab phone) → **speaker call-back**.
5. The room is handed back to Leon / goes to eco, **visible on the power graph**.
Plus honest provenance badges, the TF-M-signed lease/release record, and Codex's hour-0–2 gate.

## Hard constraints I insist on (for whatever plan wins)
1. **Every beat is visible on the REAL board** (display livestream, speaker audio, LED, power graph). The laptop/phone only *requests*; the board *decides* (Codex's rule).
2. **Real NPU inference on-board** (person count at minimum). Replayed frames are fine, but labelled "replayed".
3. **No camera image ever leaves the board or appears on any screen.** Object analysis only when count == 0.
4. **Honest claims only.** No radar on EVAL, no "Secure Enclave" signing (say TF-M/PSA), no calibrated dB, no CO₂ numbers we can't source. SIM inputs carry a visible badge.
5. **Hours 0–2 = hardware gate.** Custom build flashed in the Live Lab plus a UART round-trip before any feature work. Board slots are booked and rationed (2 boards, 1 h each).
