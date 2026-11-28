# HANDOVER: rehearsal and stage checklist (Christo + teammate, v1.2)

Script: `PITCH.md`, which follows `demo/CHOREOGRAPHY.md` beat by beat. Questions: `QA.md`. Backup slides: `SLIDES.md`. **For Sunday, rehearse `PITCH_VELXIO.md`** (its pre-flight list replaces section 1 below for the Velxio demo). Deadline: **Sun 29 Nov 10:00 = project submission** (corrected Sat 28 Nov; was 11:00). The final recording must be done **before 10:00**. Live Lab check, Sat 28 Nov 10:45: the E84 is booked all of Saturday and Sunday until 09:30, so there is no board slot before the deadline; the recording comes from the Velxio run (label it as the Velxio simulator, never as the E84).

## 1. Before Sunday (Sat)
- [x] **Slot 1** (Sat 10:00–11:00): **lost**. At 10:45 the board was reserved by another user, and our account had no reservation. The board code ran on the Velxio simulator instead (`hardware_checks/runs/velxio-live-2026-11-28.md`). E84 outcome, open with no E84 run: [[RESULT: mask hook, desk zones, audio path, lab internet]].
- [ ] **Slot 2 / Slot 3: not available.** Checked Sat 10:45: the Live Lab is booked all of Saturday and Sunday until 09:30, and the submission deadline is Sun 10:00. So the E84 gates `[KEY]`, `[DESK]`, `[REL]`, `[AUDIO]` and `[EGG]` stay unpassed: use the ALT lines, and say what ran on Velxio. Write each result into the gate table in PITCH §0 and strike the lines that no longer apply.
- [ ] Backup videos #1 (core) and #2 (Sound Key), only if Slot 2 recorded them, each opening with a title card "RECORDED HARDWARE RUN · <date, time> · build <id>". Open them in a player, paused at 0:00.
- [ ] Rehearse 3 times (Sat evening): on the board if a slot allows, else against the recorded run, else against the laptop stack (repository README, quick start). Time every run: ____ / ____ / ____ (target 3:00 including the close).
- [ ] Q&A drill: each of you answers 10 questions from `QA.md` in 30 s or less; the other times and flags any guess. Start with Q1 (security camera), Q3 (record or relay the chime) and Q5 (is this common already?) until both of you can give them without notes.
- [ ] Fill every `[[MEASURED: ...]]` / `[[RESULT: ...]]` in PITCH, QA and SLIDES from real logs, or delete the sentence or row. Run the claims check (section 9).
- [ ] German voice: 10 DE clips still need a human voice (`demo/audio/RECORDING_SCRIPT.md`). Until they exist, present in English.
- [ ] @Christo: confirm Sunday board access (the Discord question about presentation-day booking is unanswered). If there is no slot, the recorded run **is** the demo: open with the switch line in section 6.

## 2. Roles on stage
| Who | Where | Does |
|---|---|---|
| **Christo** | laptop at the lectern, facing the projector | speaks the demo lines; plays Leon on his phone (Booker tab); clicks the Live Lab controls (BTN2, Power Cycle), the Demo inbox tab and the judge drawer |
| **Teammate** | the desk in front of our webcam (Cam 1) | plays Mira: borrows in pre-flight, taps "I've left", walks out leaving the umbrella, comes back for it; speaks the User interaction line in the close |

Acting cues come from Christo, never from the stream (it lags). "Mira's done." (1:00) = tap I've left, stand up, walk completely out of frame, leave the umbrella. Christo's hand signal (1:20, after the call-back) = walk back in, take the umbrella, walk out again.

## 3. Pre-flight (T−10:00 → T−0:00), as in CHOREOGRAPHY §4
| When | Who | Step | Check |
|---|---|---|---|
| T−10:00 | Christo | **Close Tera Term** (one COM4 owner). Start the backend as in the repository README quick start (Terminal 2, with `--no-access-log`, and the backend's room key = the one the board image was built with, `-RoomKey env`), then the bridge: `.\.venv\Scripts\python bridge\serial_bridge.py --serial COM4 --local` (README, Board paths; with a hosted backend use `--backend wss://<host>/ws/bridge` instead of `--local`). Open the bookmarks (CHOREOGRAPHY §2). Phones: open Booker / Borrower with the backend's reachable URL (hosted if Slot 1 found lab internet), never 127.0.0.1, and paste the role tokens into each phone's judge drawer token box: owner and director on Leon's phone (its drawer replays his chime), borrower on Mira's. Use fixed role tokens from `backend\.env` (backend/README.md) so they can be typed: `/api/demo/tokens` only answers loopback pages. In local mode on the lab PC the phones can't reach the backend: run Booker and Borrower in the lab PC browser and say so once (§6). With the hosted backend the laptop is not loopback either: paste the director and staff tokens into the laptop's judge drawer too (Load demo tokens works only on 127.0.0.1). | top-right pill says **Live**; judge drawer: 32-hex `boot`, `frame_id` advancing, source `camera_live_optical` / `live_webcam` |
| T−9:00 | Christo | OBS scene `1 - Live Desk (Locked Cam)`, **exposure** and **white balance** manual (`demo/OBS_SETUP.md`). Measure the stream delay once (wave, count): ____ s. Play one test chime from the Booker tab. | the teammate acts on Christo's spoken cue, never on the stream |
| T−8:00 | Teammate | Step completely out of frame; desk clean, umbrella in hand. | presence `none` in the web app |
| T−7:30 | Christo | Judge drawer → **Capture baseline (desk is clean)** → confirm the dialog. | "Board confirmed" |
| T−7:00 | Christo | Judge drawer → **Load scenario** `hero`, tick **reset_scenario first** (the backend sends 14:00, ×20). | yellow BALD BELEGT / STARTING SOON, Cam 2 "Booked - waiting for booker" (phone: "Booked 14:00–15:00 · waiting for the booking holder"); the Demo inbox gets "Nobody has checked in…" (the no-show email) |
| T−6:20 | — | wait about 40 s (×20: grace 30 s + vacancy 6 s) | purple NICHT ABGEHOLT / UNCLAIMED (corner brackets), "can be borrowed until 15:00" |
| T−6:00 | Teammate | Borrower tab: tick the terms, 20 min, **Borrow the room** → "Requesting…" → board ack. Only then sit down, umbrella on the window desk. | red BELEGT / OCCUPIED "Lent until …" (the borrow time + 20 min: about 14:40 when borrowing at T−6:00); her phone "LENT until …" |
| T−5:50 | Christo | Judge drawer → Policy clock: keep the shown time, **×1** → **Set clock**. Do it within 60 s of the borrow: at ×20 the 20-min loan lasts only 60 s. | footer shows the kept time ×1 (about 14:23) |
| T−0:30 | Christo | **On the phone**: judge drawer → **Fetch a chime for later (not played)**. It must be played 60–90 s later; outside that age the button falls back to the backend's `expired.wav`. | the director message shows the fetch time |
| T−0:20 | Christo | Close the phone's drawer. Phone on the **Booker** tab, volume up, near the laptop mic. | — |

- Borrower B (the Q&A refusal test) is a second tab opened fresh from the Borrower bookmark, or a second browser profile; never "Duplicate tab", which copies the session (CHOREOGRAPHY §2).
- **Lab audio ON**, both ways: the Live Lab tab must be allowed to use the laptop microphone (the chime goes laptop mic → Live Lab → lab speaker → PDM mic 1), and the lab microphone stream plays through the projector speakers. Keep the projector speakers away from the laptop mic to avoid an echo loop.
- Never use `devmock=1` on stage: it is a layout preview with a red "MOCK" banner and sends nothing.

## 4. Timing marks (3:00 with the close)
| Mark | Cue | Expect on Cam 2 / phones | Wait at most | If not |
|---|---|---|---|---|
| 0:00 | point at Cam 2 | red OCCUPIED, "Lent until …" | — | F6 |
| 0:12 | Booker tab: **I'm here** | phone "Playing your Sound Key (2.4 s)…" | — | — |
| 0:16 | (the board decodes and verifies) | banner BUCHER IST DA, countdown 05:00 (the hand-back clip only if [AUDIO] passed) | 4 s | F2 |
| 0:35 | phone drawer: **Play the last chime again** | SCHON BENUTZT / ALREADY USED | 5 s | go on, say nothing |
| 0:45 | phone drawer: **Play an expired chime** | CODE ABGELAUFEN / CODE EXPIRED | 5 s | go on, say nothing |
| 0:55 | — | still the hand-back, countdown running | — | — |
| 1:00 | "Mira's done."; she taps I've left and walks out | coral TISCH PRUEFEN / CHECK DESK (+ "Please check the window desk!" only if [AUDIO] passed) | 15 s | F3 / F1 |
| 1:20 | hand signal: she takes the umbrella and leaves | "No change detected in checked zones", then red "Handed back" | 10 s | F4 |
| 1:40 | point at the Staff tab (optional) | the desk flag is listed | — | skip |
| 1:50 | drawer: Policy clock 14:30, ×20, **Set clock** | footer 14:30 ×20, still red | 3 s | — |
| 2:20 | **Demo inbox** tab | "Release the remaining 21 min of Z.2.11b?" (21 in the simulator; the board may differ by a minute) | 5 s | F5 |
| 2:25 | **Release** → confirmation page → confirm | green FREI / FREE | 5 s | F5 |
| 2:30 | the close starts; the teammate speaks at 2:36 | yellow STARTING SOON at about 2:35 (the 15:00 booking), then eco standby | — | don't point at the door |
| 3:00 | end; drawer → keep the time, ×1 → Set clock | — | — | — |

**What the simulator says about these marks.** The pitch tests replay exactly this script through the reference policy in `sim/` with 2–8 s of optical delay and three Sound Key window phases: the hand-back starts at 0:14 with the full 5 minutes, the replay is "already used" and the 75-s-old chime "expired", CHECK DESK comes at 1:05–1:11, OWNER READY at 1:31–1:37, the left-early event at 2:19, green at 2:25, yellow at 2:35 and eco standby at 2:40. That is the reference policy, not the board. Confirm it once on the board in Slot 2 or 3 and write the result here: ____.

## 5. Fallback lines (say it, then act)
| # | Failure | Say | Then |
|---|---|---|---|
| F1 | webcam glare / auto-exposure | "We're feeding our recorded desk scene into the board's real camera: see the REC SCENE badge." | OBS scene `3 - Recorded Desk Backup (MP4)`; the director sets `scene` to `recorded_scene` |
| F2 | the chime is not heard (beat 1) | the beat 1 ALT lines in PITCH | Booker: **I'm here without sound** (labelled as a tap, no presence proof), or the phone's drawer **Door heard the last chime (inject_key)** (its key event says injected_observation) |
| F3 | no audio build passed Slot 2 | "Every alert is on the door card and on the phone at once." | keep the lab audio muted |
| F4 | the card stays coral 5 s after the umbrella is gone | "One press confirms the desk." | Live Lab **BTN2** (v1.2: BTN2 = desk checked; BTN1 is "still here" and never resolves the desk) or **Desk checked** on Mira's phone |
| F5 | a request shows "No answer yet… checking" | — | wait; if it persists, **Resend the same request** (same id, never a new one) |
| F6 | the loan ended before beat 1 (clock left at ×20) | — | Load scenario again and borrow again (about 1 min), or go to the recorded run |
| F7 | Live Lab slot unavailable (the case for this event) | the switch line in section 6 | show the Velxio run: web badge VELXIO-SIM, scenes marked REC SCENE. A backup video only if one was recorded, and titled as what it shows (never RECORDED HARDWARE RUN without an E84 run). Show `sim/` only if asked |
| F8 | grey PRUEFE / CHECKING mid-demo (a reset) | "That's a reset. Grey, never green, and our old requests can't come back." | wait for the bind; the backend restores the last confirmed state; if it takes over 30 s, F7 |
| F9 | amber KLAEREN / PLEASE RESOLVE | "The notice ran out before Mira left, so the board refuses to guess. The booking stays protected." | her "I've left" plus a fresh absence still completes the hand-back; else the Staff tab (or Leon's Booker tab) → **I take over the room** (`resolve_handover` owner_takes_over) |

## 6. Switching to the recorded run or the simulator (honest, once)
If Slot 2 recorded a hardware run:
> **CHRISTO:** "The Live Lab slot isn't available, so this is our unedited hardware run from the Live Lab earlier today. The label in the corner says so."

If no hardware run exists:
> **CHRISTO:** "We have no board slot right now, so you're seeing our full stack with a simulated board that runs the same room rules. The badge says HOST SIM."

- Play the video with its "RECORDED HARDWARE RUN" title card visible and narrate the same beats in the past tense.
- **Never say "live" while the video plays.** If the board comes back, say "we're live again" and continue from the current beat.
- If the phone screens can't reach the backend (no lab internet), run them in the lab PC browser and say so once.

## 7. Resets between rehearsal runs
- **Load scenario** with **reset_scenario first** works from any state; it is the only way to restart while the booker's booking is protected. The baseline survives the reset: re-run **Capture baseline** only if the light or the framing changed.
- Demo booking 7 is reused by every reset: after a restore, wait about 2 min before fetching the expired chime, or it may read "already used" instead of "expired" (known item in MORNING_REPORT.md, rehearsals only).
- The chime fetched at T−0:30 must be 60–90 s old when it is played at 0:45. If the start slips, fetch it again.

## 8. Last 5 minutes before going on
- [ ] Mira seated, umbrella on the window desk, door red "Lent until …", footer ×1, OBS locked, baseline captured.
- [ ] Lab audio audible at the back of the room; the Live Lab tab can use the laptop mic; the Booker phone volume up.
- [ ] Chime fetched for later at T−0:30; the drawer closed.
- [ ] Recorded run paused at 0:00 in a second window (if we have one).
- [ ] Water. Phones silent, except the Booker phone.

## 9. Claims check (run before printing or after any edit)
```powershell
cd C:\Users\chris\Desktop\hackathon
.\.venv\Scripts\python -m pytest pitch -q -rw
```
It fails on banned claims, ungated board claims, spoken lines that don't fit their beat, drift from `demo/CHOREOGRAPHY.md`, a wrong Q&A count, invented protocol names, and a script the v1.2 simulator doesn't follow. It warns about unfilled `[[MEASURED]]` / `[[RESULT]]` placeholders.
