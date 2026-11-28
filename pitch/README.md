# pitch/: HANDOVER pitch materials (owner: Claude)

| File | What it is |
|---|---|
| `PITCH.md` | The spoken stage script: a 3:00 demo synchronised with PLAN §2, a 1:00 criteria close, and a 2:00 cut. It lists who speaks, what's on screen and what to click or press (BTN1, potentiometer, actor cues), plus ALT lines for Tier-1B features that may be reverted. |
| `QA.md` | The 20 hardest jury questions ([Infineon] / [HCI] / [Creativity]), each answered in 2–4 sentences, true to PLAN + CONTRACTS. The three to nail first: Q1 "isn't this just a security camera with AI?", Q5 "is this common already?" (Logitech, Joan, Teams Rooms, Density, Butlr) and Q7 "why not RFID/NFC/radar?". |
| `SLIDES.md` | Up to 5 backup slides: architecture (Mermaid), the "what's real" provenance table, the state diagram (Mermaid), privacy, and measured values. |
| `REHEARSAL.md` | The checklist for Christo + teammate: setup, the demo-clock reset command, timing marks, fallback lines, and the honest switch to the recorded hardware run. |
| `tests/test_pitch.py` | A claims-and-structure linter (pytest), plus a replay of the PITCH timeline through the reference policy in `sim/` (read-only). It is a heuristic guard, not proof of honesty. |

Sources: `01_plan/CONTRACTS.md` (FROZEN v1.0.1) + `01_plan/PLAN.md` (FROZEN v1.0), `00_challenge_brief/*` (JUDGING_CRITERIA, BOARD_FACTS), `02_debate/round5_jury_codex.md`, `02_debate/round6_neutral_jury.md`. Button labels come from `web/i18n.js`, card words from `design/door_card_spec.md`, and the hero defaults from `backend/protocol.py`, all read-only and as they stood on Fri 27 Nov ~20:30. The market answer (QA Q5) rests on the vendors' own public pages for Logitech room booking (Auto Release), Joan (check-in and auto-release), Microsoft Teams Rooms (check-in and auto release) and a Density case study (auto-cancel after no occupancy); Butlr is cited only as an occupancy-sensing vendor.

## Run (PowerShell)
```powershell
cd C:\Users\chris\Desktop\hackathon
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python -m pip install -r pitch\requirements.txt
.\.venv\Scripts\python -m pytest pitch -q -rw
```
`-rw` lists the warnings for unfilled `[[MEASURED: ...]]` / `[[RESULT: ...]]` placeholders. They are expected until Slot 2/3 numbers exist. Fill each one from real logs, or delete its sentence or row.

## What the tests enforce
- **Banned claims** (head or people counts, object recognition, signing/attestation, CO2/HVAC/energy savings, "no video leaves", prices, guarantees, voice control) never appear in a spoken line. Anywhere else they may appear only in a negated sentence ("we don't…", "not built", "next step").
- **Approved wording** is present: "binary presence", "Please check the window desk", "No change detected in checked zones", "Our application exports no raw camera imagery".
- **Timing**: the demo beats are contiguous from 0:00 to 3:00 and match the PLAN §2 beat boundaries, the close runs from 3:00 to 4:00, and the cut from 0:00 to 2:00. Spoken words fit each beat (at most 2.6 words/s).
- **The three criteria**: the close has a Creativity, a User interaction and a Use of the board beat, each with a line and evidence, and the PLAN §10 ideas in the spoken line (Creativity: lend, cancel, calls you back; User interaction: zero steps, one step, button, speech, phone; Use of the board: camera, U55, policy, GPU, BTN1, dial, speaker, UART).
- **Structure**: 20 Q&A entries of 2–4 sentences covering every required topic (including the security-camera, market and RFID/NFC/radar questions, the BTN1 hold rule and session binding on reset); at most 5 slides, each with 3 bullets and a visual; Mermaid architecture and state diagrams; a provenance table listing every `source` and `scene` value from CONTRACTS §2.
- **No invented protocol names**: every backticked snake_case identifier exists in CONTRACTS, PLAN, design or web. Every UPPER_SNAKE state name is a CONTRACTS §2 state. Every card state word exists in PLAN §4 or the design spec.
- **Hero timeline**: the REHEARSAL clock settings (×10 from 14:05, ×8 from 14:06), replayed through `sim/policy.py` at the PITCH cue times, reach OFFERED by 0:15, refuse the second borrow with `already_lent`, go RETURN_NOTICE → DESK_CHECK → OWNER_READY without HANDOVER_CHECK, and stay OWNER_READY through 4:00. It is skipped if `sim/` can't be imported. It tests the simulator, not the board.
- No emoji and no secrets.

## Contract questions (ambiguities, resolved conservatively in the script)
1. **The ×20 policy clock vs the PLAN §2 beats.** The backend's hero scenario (and the Judge drawer's hero button) uses ×20 from 14:00. Replayed through `sim/` at the PLAN beat times, the 5-min notice lasts 15 real seconds, so HANDOVER_CHECK appears at 1:40, *before* the 1:45 walkout. The booking end (15:00) arrives at 2:40, so the card turns FREE and then ECO during the punchline. *Script handling:* REHEARSAL §3 resets with ×10 from 14:05 (×8 from 14:06 if the optical delay is over 5 s). The opening line no longer names a clock time ("Ten minutes in", true for both clocks). The factor is called "sped up". REHEARSAL F7 still covers HANDOVER_CHECK. The PLAN §2 card times ("until 14:45", "hand back by 14:32") are examples, so they aren't spoken.
2. **Does a return need `borrower_left`?** T10 says "`borrower_left` + fresh absence + desk change → DESK_CHECK". `sim/` requires `borrower_left` (a fresh absence alone doesn't complete the return). *Script:* Christo taps leave on Borrower A as the actor stands up. Please confirm the firmware does the same.
3. **How DESK_CHECK resolves.** CONTRACTS lists only `resolve_desk` (= BTN1). `sim/` also auto-resolves once every checked zone matches the baseline again for 2 frames, with no hold and a fresh absence window ("No change detected in checked zones"). *Script:* wait about 5 s after the actor leaves again, then press BTN1 (`resolve_desk`) if the card still says CHECK DESK.
4. **The lease after a reset.** Nothing is persisted (no EEPROM/RRAM), so after `sync_policy` the lease is presumably gone and the room shows as in use if the borrower is still present. *Q&A Q10* says so and calls lease restoration a next step. Please confirm.
5. **The signpost room.** PLAN §2 says "Smart Box 1 · step-free", while BOARD_FACTS (MRBS) says Smart Box 3 is the barrier-free one, and `design/` already uses Smart Box 3. *Script:* says "a free, step-free room (fixture)" without naming one.
6. **The closing sentence.** PLAN §2 says "every decision runs locally on the board", but role-token checks run in the backend. *Script:* "Every room decision you just saw … was made on that board", plus the PLAN §9 approved wording "Our application exports no raw camera imagery; it processes frames locally."
7. **The BOOKED_HELD card word.** PLAN §2/§4 render a BTN1 hold as "IN USE · someone is still here"; design renders BOOKED_HELD as "BELEGT / BOOKING HELD". *Script:* refers to it only as "BELEGT (dark)".
8. **Who clears a hold during a loan.** CONTRACTS: the borrower's checkout "ends their session's hold", and an unleased hold is cleared only by staff/director. `sim/` ties a BTN1 hold pressed during a loan to that lease's session, so the borrower may clear it. *Q&A Q8* says exactly that and no more.
9. **"€-class edge MCU".** The brief for QA Q5 asked for this phrase. PLAN §9 forbids price claims we can't source, so the answer says "one microcontroller-class chip at the door" and gives no price.

## Requests to others (not edited by me)
- **@Antigravity (web/):** (a) the `borrower_left` button reads "Checked & Returned". It tells the borrower they already checked their desk, which pre-empts the board's "Please check the window desk" climax. Suggest "I'm leaving" / "Ich gehe jetzt". The script says only "taps leave". (b) The Judge drawer's hero button sends `{"name":"hero"}` only, so it gets ×20 from 14:00 (contract question 1). Please let it send `policy_time` "14:05" and `clock_scale` 10, or add a ×10 button. Until then REHEARSAL §3 uses a PowerShell call.
- **@Antigravity (demo/):** `demo/CHOREOGRAPHY.md` still has "It's 14:13" in the opening line and `×20` in the footer. Please align it with PITCH.md ("Ten minutes in") and the ×10 clock, or tell us why ×20 must stay.
- **@Claude backend / Demo Director:** consider changing `HERO_POLICY_TIME` / `HERO_CLOCK_SCALE` to 14:05 / ×10 (contract question 1). The backend's own tests pin 14:00 / ×20, so that is the backend owner's call.
- **@Christo:** confirm Sunday board access, measure the optical delay (REHEARSAL §3), and fill the `[[MEASURED]]` / `[[RESULT]]` placeholders from Slot 2/3 logs.
