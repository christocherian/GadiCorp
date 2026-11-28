# HANDOVER: rehearsal and stage checklist (Christo + teammate)

Script: `PITCH.md`. Questions: `QA.md`. Backup slides: `SLIDES.md`. Deadline: Sun 29 Nov 11:00; the final recording must be done **before 10:00** (PLAN §8).

## 1. Before Sunday (Sat PM/eve)
- [ ] Rehearse 3 times against the recorded hardware run (PLAN §8), plus one full run on the board if a slot allows.
- [ ] Time every run. Write down the total: ____ / ____ / ____ (target 3:00 demo + 1:00 close; the cut is 2:00).
- [ ] Q&A drill: each of you answers 10 questions from `QA.md` in 30 s or less. The other person times and flags any guess. Start with Q1 (security camera), Q5 (is this common already?) and Q7 (why not RFID/NFC/radar?) until both of you can give them without notes.
- [ ] Fill every `[[MEASURED: ...]]` / `[[RESULT: ...]]` in `QA.md` and `SLIDES.md` from real logs, or delete the sentence or row. Run the claims check (section 8).
- [ ] Choose the script variant by what actually passed in the final image (PITCH §0): desk check (S2.5), speaker (S2.6), dial. For each one that failed, switch to its **ALT** line and strike the 1B line.
- [ ] Backup videos are on the laptop desktop: #1 core and #2 Tier-1B (PLAN §8), each starting with a title card "RECORDED HARDWARE RUN · <date, time>". Open in a player, paused at 0:00.
- [ ] @Christo: confirm Sunday board access (the Discord question about presentation-day booking was unanswered). If there is no slot, the recorded run **is** the demo: open with the switch line in section 6.
- [ ] Measure the optical delay once (section 3) and pick the clock: ×10 from 14:05 if the delay is 5 s or less, otherwise ×8 from 14:06 (section 4, clock rule). The opening line ("Ten minutes in") fits both.

## 2. Roles on stage
| Who | Where | Does |
|---|---|---|
| **Christo** | laptop at the lectern, facing the projector | speaks all demo lines; clicks Live Lab Board Controls (USER BTN1 (SW2), USER BTN2 (SW4), Potentiometer), the PWA tabs and the Demo Director |
| **Teammate** | the desk in front of our webcam (seen on Cam 1) | plays Mira: sits down, leaves the umbrella, comes back for it; speaks the "User interaction" line in the close |

Acting cues come from Christo's **spoken** words, never from the stream (it lags). Agreed cue words: "Mira sits down" means sit. "Mira's done" means stand and walk out. "…before the door closes" (end of Christo's line after the board's clip; "…before the door closed" in the cut) means come back, take the umbrella, leave.

## 3. Setup (start at T–45 min)
**Live Lab**
- [ ] Logged in, session active, the board shows our build ID on Console Output and Cam 2. The restore bundle (`firmware/releases/<build-id>/`) is on the lab PC.
- [ ] Before plugging in to the lab, select **OBS Virtual Camera** as the Live Lab webcam. The manual says switching devices later needs a plug-out/plug-in.
- [ ] Panels open and arranged: Cam 2 (EVK Display) big, Cam 1 (kit + Vision Simulation Display), Board Controls, Console Output.
- [ ] Mute or deny the browser microphone for the Live Lab tab. We use no voice input, and a muted mic avoids an echo loop between the lab speaker and the lab microphone.
- [ ] Lab audio ON: the lab microphone stream plays through the projector or room speakers. Test with Demo Director `say` (clip `chime`).
- [ ] Measure the stream delay once: press USER BTN1 and time until Cam 2 changes: ____ s. Measure the board speaker's delay to the room: ____ s.
- [ ] Measure the **optical delay** once: the teammate steps out of the webcam frame, and you time until the Judge drawer shows presence `none`: ____ s. This picks the clock (section 4, clock rule).

**PWA tabs** (left to right). The labels below are the web build at the time of writing. Re-check them on Saturday.
| Tab | Used for | Button (current label) |
|---|---|---|
| Borrower A | terms, borrow, leave | "Borrow Room Now", then `borrower_left` ("Checked & Returned") |
| Borrower B | the refused second request | "Borrow Room Now" |
| Owner | lend notice, arrival | "I'm Here — Start 5 min Handback" |
| Staff | clear the BTN1 hold, KPIs | "Clear Unleased BTN1 Hold" |
| Judge drawer + Demo Director | telemetry, scenario reset, baseline | "Judge / Board" |

**OBS and the desk scene**
- [ ] Physical webcam → OBS scene → Virtual Camera. **Lock exposure, white balance and focus** (auto off). Fixed framing, no overlays, no auto-crop.
- [ ] Desk in steady light (close blinds, no sunlight). Nothing on the desk zones except what the script puts there.
- [ ] **A bright, solid-colour umbrella** (high contrast with the desk). Tape a mark where the firmware's *window* zone is in the frame, and check on Cam 1 that the mark sits in that zone.
- [ ] The teammate is out of frame at the start, holding the umbrella.

**Board state**
- [ ] Desk clean, nobody in frame, OBS locked: Demo Director runs `capture_baseline` (`confirmed_clean: true`). Re-capture only if the lighting or framing changed.
- [ ] Badges on the card footer: provenance CAM+U55 (live) and the policy-clock factor. Judge drawer: `source` = `camera_live_optical`, `scene` = `live_webcam`.
- [ ] At **T–0:20**: reset the hero scenario **with the demo clock**. The Judge drawer's hero button sends only `{"name":"hero"}`, which gives the backend default (×20 from 14:00, see the clock rule in section 4), so run this on the machine that hosts the backend instead:
  ```powershell
  $t = (Invoke-RestMethod http://127.0.0.1:8000/api/demo/tokens).tokens.director
  $body = @{name="hero"; policy_time="14:05"; clock_scale=10; token=$t} | ConvertTo-Json
  Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/demo/scenario -ContentType application/json -Body $body
  ```
  For the slower clock, change it to `policy_time="14:06"; clock_scale=8`. Check that the card footer then shows ×10 (or ×8).
- [ ] Laptop: on mains power, sleep off, notifications off, the projector mirrors the right screen, browser zoom checked from the back row.

**Reset between rehearsal runs**: a finished run ends in OWNER_READY, and the scenario reset works from there. If a run stopped in LENT, RETURN_NOTICE, HANDOVER_CHECK or DESK_CHECK, the reset's `sync_policy` is refused (`busy`). Resolve first: BTN1 in DESK_CHECK, or `resolve_handover` in HANDOVER_CHECK.

## 4. Timing marks (full 3:00)
| Mark | Cue | Expect on Cam 2 / tabs | Wait at most | If not |
|---|---|---|---|---|
| T–0:20 | reset the hero scenario (×10 from 14:05) | CHECKING, then BELEGT (dark) until grace ends | 10 s | reset once more, else F9 |
| 0:15 | point at Cam 1, then Cam 2 | CAN LEND (amber, dashed); Owner tab notice | 10 s past the mark | F1 |
| 0:35 | USER BTN1 (SW2) | BELEGT (dark); offer gone | 5 s | F2 |
| 0:40 | Staff: clear the hold | amber again after a fresh window | 8 s | keep going, it overlaps the dial |
| 0:45 | Potentiometer to the 20 step | ring shows 20 | 3 s | ALT dial line |
| 0:55 | Borrower A: borrow | "Requesting…", then LENT (blue) + clip | 6 s | F3 |
| 1:05 | Borrower B: borrow | refused, "already lent" | 5 s | skip, say nothing |
| 1:10 | "Mira sits down" | LENT stays; drawer `person` | — | — |
| 1:25 | Owner: I'm here | HAND BACK (striped) + chime + signpost | 5 s | F3 |
| 1:45 | "Mira's done"; Borrower A: leave | (absence window running) | — | — |
| ~1:50 | silence | CHECK DESK (coral) + "Please check the window desk!" + LED | 10 s after she's out | F5 |
| ~2:10 | "Umbrella": she takes it and leaves | "No change detected in checked zones" | 5 s | press USER BTN1 (ALT line) |
| 2:25 | open the Judge drawer | OWNER READY (green, striped); Staff strip | 5 s | F6 |
| 2:40 | punchline | — | — | — |
| 3:00 | close starts; the teammate speaks at 3:15 | — | — | — |
| 4:00 | "Thank you" | — | — | — |

**Cut version (2:00):** reset at T–0:20 · CAN LEND by 0:25 · borrow at 0:35 · the teammate sits down at 0:45 · owner at 0:50 · "Mira's done" at 1:00 · OWNER READY by 1:35 · close at 1:45.

**Clock rule (why ×10 and not the backend's ×20).** We ran this exact timeline (BTN1 at 0:35, staff clear at 0:40, borrow at 0:55, owner at 1:25, walkout at 1:45, she comes back about 5 s after the alert) through the reference policy in `sim/` with 2–8 s of optical delay:
- **×20 from 14:00** (the backend and Judge-drawer default): the 5-min notice lasts only 15 real seconds, so the card shows KLAEREN / PLEASE RESOLVE at 1:40, before the walkout. The return still completes (F7), but the booking also ends at 2:40, so the card turns FREE and then ECO during the punchline and the close.
- **×10 from 14:05**: OFFERED at 0:10, RETURN_NOTICE at 1:25, CHECK DESK at 1:50–1:54, OWNER READY at 2:04–2:12, and it stays OWNER READY through 4:00 (the booking ends at about 5:10). There is no PLEASE RESOLVE up to 6 s of optical delay; at 8 s it flashes for about 1 s.
- **×8 from 14:06**: the same beats, with no PLEASE RESOLVE up to 8 s of optical delay. Use it if the measured delay is over 5 s.
This is the simulator's reference policy, not the board. Confirm it once on the board in Slot 2 or 3 and write the result here: ____.

## 5. Fallback lines (say it, then act)
| # | Failure | Say | Then |
|---|---|---|---|
| F1 | no amber card yet | "It won't trust one empty frame. It waits for a full window of fresh ones." | check Cam 1: is anyone in frame, is the desk on Display 2? After 20 s, go to F9 |
| F2 | BTN1 gives no change | "The lab's remote button takes a moment." | click once more; if nothing, skip the veto: "We'll show the button veto in Q&A." |
| F3 | stuck on "Requesting…" | "No ack, no loan. The phone never pretends." | wait 5 s (the backend re-queries the board); if it is still pending, F9 |
| F4 | speaker not heard | "The lab's audio return is delayed. The card, the LED and the phone carry the same alert." | don't replay; continue |
| F5 | no desk alert | "The board didn't flag a change this time. That's the limitation we'll talk about, and her phone checklist is the backstop." | continue to OWNER READY |
| F6 | stuck in CHECK DESK | "One press confirms the desk." | USER BTN1 (`resolve_desk`) or Staff: mark the desk alert resolved |
| F7 | KLAEREN / PLEASE RESOLVE appears | "The notice ran out before Mira left, so the board refuses to guess. The room stays protected until the return completes." | continue: her leave + a fresh absence still completes the return |
| F8 | grey CHECKING mid-demo (reset) | "That's a reset. Notice it's grey, never green, and our old requests can't come back." | wait for the bind, reset the scenario; if it takes over 30 s, F9 |
| F9 | Live Lab down, stream frozen, board taken | (switch line, section 6) | try the container's Refresh button or right-click → Reload Frame once (about 15 s), then play the recorded run |

## 6. Switching to the recorded hardware run (honest, once)
> **CHRISTO:** "The Live Lab has two boards for every team here, so we recorded this exact run on the real board earlier. The label in the corner says so. Same board, same firmware, same script."

- Play the video with its "RECORDED HARDWARE RUN" title card visible. Keep narrating the same beats in the past tense ("the board offered…").
- **Never say "live" while the video plays.** If the board comes back, say "we're live again" and continue from the current beat.
- If the PWA can't reach the backend (no lab internet), run it in the lab PC browser through the remote desktop and say so once: "The phone screens are running on the lab PC, because the lab has no internet."

## 7. Last 5 minutes before going on
- [ ] Nobody in frame, umbrella with the teammate, OBS locked, baseline valid.
- [ ] Lab audio audible at the back of the room; browser mic muted.
- [ ] Scenario reset at T–0:20; Borrower B tab still on the borrow screen.
- [ ] Recorded run paused at 0:00 in a second window.
- [ ] Water. Phones silent.

## 8. Claims check (run before printing or after any edit)
```powershell
cd C:\Users\chris\Desktop\hackathon
.\.venv\Scripts\python -m pytest pitch\tests -q -rw
```
It fails on banned claims, on spoken lines that don't fit the timing, on a wrong Q&A count, and on invented protocol names. It warns about unfilled `[[MEASURED]]` / `[[RESULT]]` placeholders.
