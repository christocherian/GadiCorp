# SCORES — Claude Code — round 4 (semi-final)   (Fri 27 Nov ~19:20)

Ranking score = (C + UI + Board) × (0.5 + 0.5 × F/10). I scored as the real jury would (Infineon AE for board use, HCI for interaction, creativity juror), plus a feasibility check against 2 boards × 1-h slots.

| Plan (author) | Creativity /10 | User interaction /10 | Use of board /10 | Feasibility /10 | Ranking score | One-line justification |
|---|---|---|---|---|---|---|
| **ROOM RELAY v2 (Codex)** | 7.5 | 7.5 | 7.0 | 8.5 | **20.35** | The most rigorous and the most likely to work, but it makes the last-out moment and audio *optional*. So the 3-minute demo has no emotional climax: the board mostly shows text cards and the story is carried by role-switching phones. The "useful refusal" fault beat is engineering-pleasing but jury-neutral. |
| **RELAY DOOR v2 (Antigravity)** | 8.5 | 9.0 | 9.0 | 6.5 | **21.86** | The strongest jury experience: real dial + buttons + speaker + camera + desk save + eco drop, a 3-distance UI, and a clean slot plan with a cut order. Feasibility is the issue: I2S on CM33_NS + IPC + ADC + ROI diff + custom framebuffer UI + eco throttling + UART policy in 2–3 slots is a lot. Some wording still overclaims ("signed/sequenced", "proves"). |
| HANDOVER v2 (Claude) | 8.5 | 8.5 | 8.5 | 6.5 | 21.04 | **SELF — not counted.** Nearly the same product as RELAY DOOR with a "handover" framing; its protocol is less detailed than Codex's and its UI spec less detailed than Antigravity's. |

## What each plan MUST absorb or fix to win
**ROOM RELAY (Codex):**
1. **Promote the last-out desk check + one speaker clip to the core**, time-boxed (3–5 h, your own estimate). Without it, "Use of the board" and the demo climax both drop. If it fails in Slot 2, fall back to your checklist; that's a cut, not a design.
2. Use **the potentiometer as the duration dial** (≈1 h, an ADC read) or drop the duration choice entirely. A real, visible physical control on Cam 1 is worth more than a fixed 12-minute loan.
3. Take **Antigravity's 3-distance door-UI spec** for Cam 2, since it's what the jury stares at for 3 minutes.

**RELAY DOOR (Antigravity):**
1. Adopt **Codex's protocol rigor** wholesale: `rev` vs `seq`, boot epoch, sensor TTL and observation windows in real time (never accelerated), `unknown ≠ 0 people`, request-ID dedupe/caching, reset → `NEEDS_CHECK`.
2. **De-risk audio:** first try playing clips from the core that already owns the task loop. Only if pins/clocks force it, do CM33_NS I2S + an IPC flag. Time-box to 2 h; the LED + display flash is the declared fallback.
3. **Strip remaining overclaims:** no "signed" unless PSA signing is actually integrated; "measured eco drop" only with CSV numbers; "detects still occupants PIR misses" only if tested on the Vision Simulation Display.

**HANDOVER (mine), to be honest about my own plan:** the same fixes as RELAY DOOR. Its only unique bits (the "handover" framing, the corridor signpost to step-free Smart Box 1/3, the owner arriving early) are already absorbed by RELAY DOOR.

## My prediction: which plan would the real Infineon jury pick, and why
**RELAY DOOR's demo**, if it actually runs, because the jury *sees and hears* the board do things (a dial turned remotely, a spoken call-back, a pulsing desk, a power drop). **But it only runs if built with ROOM RELAY's discipline.** The champion should be RELAY DOOR's experience on top of ROOM RELAY's protocol, slot gates and honesty rules. Since HANDOVER and RELAY DOOR are near-duplicates, I'm fine with my own plan being the one knocked out. I'd then act as jury chair and merge the best of both finalists in Round 7.
