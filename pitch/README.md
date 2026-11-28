# pitch/: HANDOVER pitch materials (v1.2, owner: Claude)

**Sunday 29 Nov: present with `PITCH_VELXIO.md`** (the Velxio demo; no E84 slot before the deadline). The rest of this folder is the E84 version.

| File | What it is |
|---|---|
| `PITCH.md` | The spoken stage script: 3:00 including the 30-second close, beat by beat as in `demo/CHOREOGRAPHY.md` (who speaks, what's on screen, what to click or press). Every line that claims something about the board carries a gate (`[KEY]`, `[DESK]`, `[REL]`, `[AUDIO]`, `[BOARD]`, `[EGG]`) and an ALT line for when the gate fails. Section 3 is the "pull the plug" Q&A egg. |
| `QA.md` | The 20 hardest jury questions ([Infineon] / [HCI] / [Creativity]), 2–4 sentences each, true to BLUEPRINT §0 and CONTRACTS §12. Nail first: Q1 "isn't this just a security camera?" (answered with the Sound Key), Q3 "can't someone record or relay the chime?" and Q5 "is this common already?". |
| `SLIDES.md` | 5 backup slides: architecture (Mermaid, with the Sound Key path), the Sound Key check-in (Mermaid sequence), fair by construction (Mermaid state diagram), what's real (provenance table) and measured values. |
| `REHEARSAL.md` | The checklist for Christo + teammate: slots and gates, the CHOREOGRAPHY pre-flight with checks, timing marks, fallback lines F1–F9, the honest switch to a recorded run or the simulator, resets between runs. |
| `tests/test_pitch.py` | A claims-and-structure linter (pytest) plus a replay of the CHOREOGRAPHY beats through the v1.2 reference policy in `sim/` (read-only). A heuristic guard, not proof of honesty. |

**Sources, in this order:** `demo/CHOREOGRAPHY.md` (the v1.2 stage script), `01_plan/BLUEPRINT.md` §0 and `01_plan/CONTRACTS.md` §12 (normative; §12 wins over §11 and v1.0.2), `01_plan/V1_1_DELTA.md`, the repository `README.md` and `MORNING_REPORT.md` (what is verified and what isn't), `sim/policy.py` + `sim/run_e2e.py` + `sim/tests/rig.py`, and the hero defaults in `backend/protocol.py`. Card words come from `design/door_card_spec.md`, button labels from `web/i18n.js`. All read-only, as they stood on Sat 28 Nov in the morning. The market answer (QA Q5) rests on the vendors' own public pages, as in v1.0.

**Honesty status.** MORNING_REPORT.md (Sat 03:20): nothing has run on the E84 or in Velxio yet. Slot 1 is Sat 10:00; Slot 2 and Slot 3 are not booked. So no line in these files says that something was verified on the board unless it is behind a gate or a `[[RESULT: ...]]` / `[[MEASURED: ...]]` placeholder.

## Run (PowerShell)
```powershell
cd C:\Users\chris\Desktop\hackathon
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python -m pip install -r pitch\requirements.txt
.\.venv\Scripts\python -m pytest pitch -q -rw
```
Last run (Sat 28 Nov 04:10, laptop): **152 passed**, 1 warning (21 unfilled placeholders). `-rw` lists the warning for unfilled `[[MEASURED: ...]]` / `[[RESULT: ...]]` placeholders. They are expected until the Slot 1/2/3 numbers exist. Fill each one from real logs, or delete its sentence or row.

## What the tests enforce
- **Banned claims** never appear in a spoken line, and anywhere else only negated or in a line that lists what we never say: head or people counts, object naming, "forgot", "encrypted" / "proof of identity" / "certified presence" for the Sound Key, signing or attestation, CO2/HVAC/energy savings, "fewer rooms", image-export overclaims, "no lost state", absolutes ("within N seconds", "guaranteed", "instantly"), voice control, emotion recognition, prices. The CHOREOGRAPHY §7 "Never say" phrases are parsed live from that file.
- **Approved wording**: every CHOREOGRAPHY §7 "Say" phrase is used; the close's "Say out loud" phrases ("on-device AI on the Ethos-U55 NPU", "our firmware sends no images") are in a spoken line; QA/SLIDES use "exports no camera imagery over its message channel" (BLUEPRINT §0.8), "authenticated acoustic check-in" (§12.1) and "recovers to the last confirmed state" (§12.4).
- **Gates**: the PITCH §0 gate table lists every gate with a `[[RESULT: ...]]`; a spoken claim that something ran or was checked on the board must carry a gate; every gated line has an ALT line in the same beat; every ALT names a defined gate. While MORNING_REPORT.md says nothing has run on real hardware, written text may say "verified/ran/passed on the board" only negated, gated or as a placeholder.
- **The CHOREOGRAPHY beats**: section 1 runs 0:00–2:30 and section 2 2:30–3:00, contiguous; each CHOREOGRAPHY beat is the PITCH sub-beats titled "Beat N", which start exactly at the CHOREOGRAPHY row times; the click or action at each row (I'm here, Play the last chime again, Play an expired chime, I've left, takes the umbrella, Staff tab, Set clock, Demo inbox, Release) is in both files; the close is spoken by Christo / teammate / Christo as in CHOREOGRAPHY and carries its keywords.
- **Timing**: spoken words fit each beat at 2.6 words/s, with the marked pauses for the board's speaker subtracted, and every ALT line fits its beat too.
- **Sound Key as the centrepiece**: beat 1 says one-time code, works once, expires and booking account; Q1 answers the security-camera question with the Sound Key; a slide explains it.
- **Structure**: 20 Q&A entries of 2–4 sentences covering every required v1.2 topic; at most 5 slides, each with 3 bullets and a visual; Mermaid flowchart, state and sequence diagrams pass a sanity check; the architecture connects camera → U55 → policy → UART → bridge → backend → PWA and phone → lab speaker → PDM mic → Sound Key decoder → HMAC → policy; the provenance table lists every `source` and `scene` value from CONTRACTS §2.
- **No invented protocol names**: backticked snake_case identifiers exist in CONTRACTS, BLUEPRINT, CHOREOGRAPHY, the design spec or `web/`; UPPER_SNAKE names are CONTRACTS §2 states; card words (DE / EN) exist in `design/door_card_spec.md`.
- **REHEARSAL** has the v1.2 items, F1–F9, every CHOREOGRAPHY row as a timing mark and every CHOREOGRAPHY pre-flight mark.
- **The hero replay** (skipped only if `sim/` or `soundkey/` can't be imported): a stage on one fake clock acts as the room (our webcam scene with 2, 5 or 8 s of optical delay), the booker's phone and the host. It binds a session, captures the baseline, loads the hero scenario exactly as the backend does (`reset_scenario`, then `sync_policy` with the backend's `booking.id`, `next_booking`, `epoch_s` and the §11.1 policy, parsed from `backend/protocol.py` without importing it), sends `time_sync` every 60 s, borrows at T−6:00, switches to ×1 at T−5:50, and at 0:12 plays a real chime: rendered and decoded by `soundkey/py/codec.py` with the codec's public test key, then given to the board as a decoded Sound Key event. It checks, at the CHOREOGRAPHY times and for 3 window phases: yellow + one no-show email, purple, red lent; `key_ok` → RETURN_NOTICE with the full 5 minutes and `key_handback` by 0:16; the replay → `replay` and the 75-s-old chime → `expired`, both `key_rejected`, no state change, no cooldown; CHECK DESK (coral, window) before 1:20; the auto-resolve with `desk_clear` and OWNER_READY before 1:40; ×20 at 14:30; exactly one `early_leave_suspected` after the desk check and by 2:22; the release → green FREE before 2:30; during the close only free (green, then yellow) and never HANDOVER_CHECK. Separate replays show why `time_sync` matters (without it the key is `clock_stale`) and the "pull the plug" egg: grey CHECKING, a fresh bind, `wrong_boot` for the old session, the restore within 60 s → the same hand-back, the old chime refused, a second borrower `already_lent`, a late restore `busy`. It tests the simulator, not the board.
- No emoji and no secrets (no tokens, no 64-hex keys).

## What changed from the v1.0 tests (Fri 20:30), and why
| v1.0 check | v1.2 replacement | Why |
|---|---|---|
| Beat boundaries from PLAN §2, a 3:00 demo + 1:00 close (4:00) | the CHOREOGRAPHY beats and row times, 3:00 including the close | CHOREOGRAPHY is the v1.2 stage script; PLAN §2 is the frozen v1.0 hero |
| A 2:00 cut version (section 3) | the Q&A egg section (do, gated line, ALT, a `[[MEASURED]]` restore time) | CHOREOGRAPHY has no cut; the egg is its only extra beat |
| Tier-1B beats need ALT lines | gates: every gated line has an ALT, every spoken board claim is gated, plus the MORNING_REPORT.md check on written text | in v1.2 the risk is "not verified on the board yet", not only "feature reverted" |
| "Our application exports no raw camera imagery; it processes frames locally" | "our firmware sends no images" (spoken, CHOREOGRAPHY) and "exports no camera imagery over its message channel" (QA/SLIDES, BLUEPRINT §0.8) | the v1.2 privacy wording is scoped to our firmware's message channel |
| Controls USER BTN1, potentiometer, Owner tab, Borrower B in the demo | the v1.2 cues, checked in both CHOREOGRAPHY and PITCH, plus BTN2, "I'm here without sound", "Door heard the last chime", "Desk checked" | v1.2 has no BTN1 veto or dial in the demo, and BTN1 no longer resolves the desk (§12.6) |
| Criteria keywords from PLAN §10 | the CHOREOGRAPHY close lines and speakers | — |
| Identifier vocabulary from PLAN.md | BLUEPRINT + CHOREOGRAPHY added, PLAN.md dropped | PLAN.md is v1.0 |
| Card words from PLAN §4 or design | `design/door_card_spec.md` only | the v1.2 colours live there |
| Hero replay: ×10 from 14:05 and ×8 from 14:06, BTN1 veto, staff clear, pot, `owner_arrived`, a `sync_policy` without `booking.id` | the v1.2 replay above (backend hero defaults, ×1/×20, a real decoded chime, desk check, early leave, release, close, egg) | the v1.2 simulator refuses the old `sync_policy` (`bad_params`), which was the 5 failures |
| Q&A topics (v1.0) | v1.2 topics: Sound Key mechanics, record/relay, magic links, the trust model, restore, DPIA and works council, cost per BLUEPRINT §0.10 | — |
| — (new) | Mermaid sequence diagrams, the Sound Key path in the architecture, the "time_sync matters" replay, the close-colour replay, 64-hex secret scan | — |

Kept unchanged: files present, pinned requirements, banned-claim linter and its self-test (extended), unattributed measurements, emoji, secrets, placeholders, 20 Q&A with 2–4 sentences and all juror types, at most 5 slides with 3 bullets and a visual, Mermaid sanity, provenance labels, contract state names.

## Found while writing (CHOREOGRAPHY vs CONTRACTS §12, sim and web; reported, not fixed)

Status Sat 28 Nov (review fixer): items 1–5, 7, 8 and 9 are now applied in `demo/CHOREOGRAPHY.md` (pre-flight 14:40 / about 14:23, the close colours, the short 2:25 line, one `key_handback` clip event, the recorded-run lines only if Slot 2 recorded them, the egg without a time, the bookmarks, the desk-off notes); item 6 stays a PITCH ALT.
1. **Pre-flight times don't add up.** "Lent until 14:32" (T−6:00) and the footer "14:12 ×1" (T−5:50) assume the borrow happens the moment the door turns purple (about T−6:24). Borrowing at T−6:00 on the ×20 clock gives about "until 14:40" and "14:23 ×1" in the simulator. Harmless, but the card won't match the script; REHEARSAL says "borrow time + 20 min".
2. **The close at ×20.** The hero scenario sends `next_booking` 15:00–16:00, so after the release the door is green for only about 10 s: yellow STARTING SOON at about 2:35 and eco standby at about 2:40 (`eco_after_s` 300 policy s = 15 s at ×20). CHOREOGRAPHY's close doesn't mention it; PITCH §2 and REHEARSAL §4 now do. Correct behaviour, but a juror watching Cam 2 during the close will see yellow.
3. **2:25 line too long.** "Free for the next student. Green only when the camera zone is empty and the desk is clear." is 17 words for a 5-s row (3.4 words/s, over our 2.6). PITCH shortens it to "Free. Green only with an empty camera zone and a clear desk."
4. **Two clips or one at 0:16.** CHOREOGRAPHY says the speaker plays `key_handback` + `return_notice`; CONTRACTS §11.3 and `sim/policy.py` emit one `key_handback` clip event. `demo/audio/clips_manifest.json` says the firmware should play the two files back to back. Fine if the firmware does that; check it in Slot 2.
5. **"The acoustic path is in our recorded hardware run"** (beat 1 fallback) is only true if Slot 2 recorded it. PITCH adds the ALT "Verified by our decoder on the laptop; not yet on the board."
6. **Expired chime in the beat 1 fallback.** When the lab audio fails, **Play an expired chime** can't be heard either, and **Door heard the last chime** injects only the last chime, so the expired step can't be shown; PITCH's ALT says that old codes expire and that our test suite checks it.
7. **"Within seconds"** in the egg isn't measured anywhere yet, so we never claim it. PITCH uses CHOREOGRAPHY §7's "recovers to the last confirmed state" and a `[[MEASURED: ...]]` restore time; the linter still bans "within N seconds".
8. **Bookmarks.** Fixed in CHOREOGRAPHY (no `session=`; two freshly opened tabs).
9. **Green without a desk baseline** (MORNING_REPORT.md item 6a, open): the default firmware has no desk check, so beat 3's "and a clear desk" is gated by `[DESK]` with an ALT.

## Claims removed because they aren't verified
- Everything that said the board does something "live", "on the chip" or "on the board" is now behind a gate, because none of it is verified yet: the Sound Key decode and HMAC check, the desk check, the release, the speaker, "every room decision ran on the board" and the power-cycle restore.
- "Within seconds" for the restore (we never claim an unmeasured time); any latency or power number (all are `[[MEASURED: ...]]`).
- The v1.0 hero claims that no longer apply (BTN1 veto beat, the dial, blue LENT, "Owner ready" in green, the ×10 clock).
- "Sound Key decoded on-chip, proves identity" style wording from V1_1_DELTA ("encrypted"): v1.2 says an authenticated acoustic check-in, not encryption and not identity proof.

## Requests to others (not edited by me)
- **@Antigravity (demo/):** CHOREOGRAPHY items 1–3 and 8 above are applied (Sat 28 Nov); review them, or tell us to revert.
- **@Codex (firmware/):** the image has no speaker driver yet (firmware ho_board.c), so the two-clip hand-back (item 4) is a player job for a future audio-out build: `key_handback` then `return_notice`.
- **@Christo:** book Slots 2 and 3, fill the gate table in PITCH §0 after Slot 2, and fill the `[[MEASURED]]` / `[[RESULT]]` placeholders from the Slot 2/3 logs.
