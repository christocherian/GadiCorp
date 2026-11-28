# HANDOVER: live demo choreography, v1.2 (3 beats, 3:00 + close)

> Source of truth: `01_plan/BLUEPRINT.md` §12 (the 3-minute demo) + §0, the blueprint PDF p.12 pass/fallback table, and `01_plan/CONTRACTS.md` §12 (v1.2 rules win). This replaces the v1.0 runbook (borrow-first hero, blue LENT, BTN1 resolving the desk).
> **We only say what the last verified build does.** Every beat below has a pass criterion (what the Slot 2 recording must show) and a fallback script.

---

## 1. Cast

| Person | Role on stage | Owns |
|---|---|---|
| **Christo** | presenter + operator, plays **Leon** (the booker) on his phone | Live Lab controls (BTN1, BTN2, pot, Power Cycle), the **Booker** tab, the **Demo inbox** tab, the judge drawer (director panel) |
| **Teammate** | **Mira** (the borrower), live on our webcam → the Vision Simulation Display → the board's camera | the staged desk + a bright umbrella; the **Borrower** tab on her phone; co-presents the close |

The door never shows names. "Leon" and "Mira" exist only in our story and on our phones.

## 2. Stage layout

```
+-----------------------------------------------+-----------------------------------+
| LEFT 62 %: INFINEON LIVE LAB                  | RIGHT 38 %: HANDOVER web app      |
|  Cam 2 (big): the 4.3" door card              |  Booker (Leon)   ?view=booker     |
|  Cam 1 (small): kit + Display 2 (our webcam)  |  Borrower (Mira) ?view=borrower   |
|  BTN1 / BTN2 / pot / Power Cycle              |  Demo inbox      ?view=inbox      |
|  Lab audio ON (projector speakers)            |  Judge drawer (⚙) = telemetry +   |
|                                               |  director panel                   |
+-----------------------------------------------+-----------------------------------+
```

### Bookmarks (backend on the lab PC or laptop, port 8000; `?lang=de` for German)
| Tab | URL |
|---|---|
| Booker (Leon) | `http://127.0.0.1:8000/?view=booker&lang=en` |
| Borrower (Mira) | `http://127.0.0.1:8000/?view=borrower&session=s-mira&lang=en` |
| Borrower B (refusal test, Q&A) | `http://127.0.0.1:8000/?view=borrower&session=s-guest2&lang=en` |
| Demo inbox | `http://127.0.0.1:8000/?view=inbox&lang=en` |
| Corridor | `http://127.0.0.1:8000/?view=corridor&lang=en` |
| Staff | `http://127.0.0.1:8000/?view=staff&lang=en` |

Never use `?devmock=1` on stage: it is a layout preview with a red "MOCK, not the board" banner and sends nothing.

## 3. The two clocks (say it once, show it always)
- **Policy clock** (bookings, grace, vacancy, loans, notices): the director sets **×1 for beats 1–2** and **×20 for beat 3**. The footer of the card and the web app always show `14:13 ×20`.
- **Real time** (sensor windows, Sound Key windows, command timeouts) is never scaled.
- A clock jump is not elapsed time: setting 14:30 does not count as 15 min of vacancy (sim rule I15; the firmware must match).
- At ×20: grace 10 min = 30 s, vacancy 2 min = 6 s, a 20-min loan = 60 s, early-leave 10 min = 30 s. **That is why beats 1–2 run at ×1**: at ×20 Mira's loan would end before Leon arrives.

---

## 4. Pre-flight (T−10:00 → T−0:00)

| When | Who | Step | Check |
|---|---|---|---|
| T−10:00 | Christo | Close Tera Term. Start the bridge + backend (`sim/E2E.md` §2, COM4 instead of the sim). Open the bookmarks. | Top-right pill says **Live**; judge drawer: 32-hex `boot`, `frame_id` advancing, `source camera_live_optical / live_webcam` |
| T−9:00 | Christo | OBS scene `1 - Live Desk (Locked Cam)`, exposure + WB manual (`demo/OBS_SETUP.md`). Measure the stream delay once (wave → count). | the teammate acts on Christo's spoken cue, never on the delayed stream |
| T−8:00 | Teammate | Step completely out of frame; desk clean, umbrella in hand. | `presence no` in the web app |
| T−7:30 | Christo | Judge drawer → **Capture baseline (desk is clean)** → confirm the dialog. | "Board confirmed" |
| T−7:00 | Christo | Judge drawer → **Load scenario** `hero` (tick **reset_scenario first**). | the door goes 🟡 **BALD BELEGT / STARTING SOON** "Booked 14:00–15:00 · waiting for the booking holder"; the inbox gets "Nobody has checked in…" (no-show email) |
| T−6:20 | — | wait ~40 s (×20: grace 30 s + vacancy 6 s) | door 🟣 **NICHT ABGEHOLT / UNCLAIMED** (corner brackets), "can be borrowed until 15:00" |
| T−6:00 | Teammate | Borrower tab: tick the terms, 20 min, **Borrow the room** → "Requesting…" → board ack. Sit down at the desk, umbrella on the window desk. | door 🔴 **BELEGT / OCCUPIED** "Lent until 14:32 · returns to the booking holder"; her phone: "LENT until 14:32" |
| T−5:50 | Christo | Judge drawer → Policy clock: keep the shown time, **×1** → **Set clock**. | footer `14:12 ×1` |
| T−0:30 | Christo | (for the "old recording" at 0:45 in beat 1) Judge drawer → **Fetch a chime for later (not played)**. It must be played **60–90 s later** (windows w−2/w−3 = expired; older than ~2 min = invalid). If it is outside that age the button uses the backend's `expired.wav` instead (a correctly signed code from ~75 s ago), so beat 1 still shows "expired". | director message shows the fetch time |
| T−0:20 | Christo | Close the drawer. Phone on the **Booker** tab, volume up, near the laptop mic. | — |

---

## 5. The 3 beats

### Beat 1 · "Someone's in my room" (0:00–1:00) · shows: mics · DSP · crypto · speaker · fairness

| Time | Action | Expected (board, Cam 2, phones) | Say |
|---|---|---|---|
| 0:00 | Point at Cam 2: red, lent. | 🔴 OCCUPIED "Lent until 14:32" | "Leon booked Z.2.11b, 14 to 15 o'clock. He's late. The room didn't cancel him: it lent the unclaimed time to Mira." |
| 0:12 | Christo taps **I'm here** on the Booker tab. | Phone: "Playing your Sound Key (2.4 s)…" (the chime = 2 × 1.12 s + 0.2 s gap) → "Waiting for the door's answer…" | "Leon doesn't knock. His phone plays a one-time code." |
| 0:16 | — (board decodes + verifies) | Board: `key_ok` → **RETURN_NOTICE**, notice = min(5 min, loan left). Speaker: **key_handback** + **return_notice** ("The booking holder has arrived. Please wrap up within five minutes."). Card: red, banner **BUCHER IST DA / Please wrap up within 5 min**, countdown 05:00. Phone: "Verified. The room asked the people inside to wrap up within 5 minutes." | **[pause for the speaker]** "The room handles the awkward conversation. Mira gets her full five minutes." |
| 0:35 | Judge drawer → **Play the last chime again**. | Board: `key_bad replay`, card banner **SCHON BENUTZT / ALREADY USED**, clip `key_rejected`. Phone: "Already used. Wait for the next code in N s." | "A recording of that chime is worthless: each code works once." |
| 0:45 | Judge drawer → **Play an expired chime** (the one fetched at T−0:30). | Board: `key_bad expired`, banner **CODE ABGELAUFEN / CODE EXPIRED**. | "And an old recording expires after about a minute." |
| 0:55 | — | still RETURN_NOTICE, countdown running | "Decoded and verified on the chip." **Only if Slot 2 passed.** Otherwise: "verified by our decoder; the board path is in our recorded run." |

**Pass criterion (Slot 2 recording):** on-board `key_ok` + the hand-back clip; replay → "already used"; old → "expired".
**Fallback:** Leon taps **I'm here without sound** (labelled *no presence proof*) → `owner_arrived` → the same RETURN_NOTICE. Show the decoder live on the host: judge drawer → **Door heard the last chime (inject_key)**, labelled `INJECTED OBS` on the card footer and in the drawer. Say: "Here the code reaches the board as a labelled injection; the acoustic path is in our recorded hardware run."

### Beat 2 · "The umbrella" (1:00–1:50) · shows: camera · NPU mask · Helium diff · voice

| Time | Action | Expected | Say |
|---|---|---|---|
| 1:00 | Christo: **"Mira's done."** Mira taps **I've left** on her phone, stands up and walks completely out of frame, **leaving the umbrella on the window desk**. **Stop talking.** | after a fresh absence window (≥ 5 valid frames over ≥ 3 real s): 🔶 **TISCH PRUEFEN / CHECK DESK**, coral pulsing frame, the window zone lit on the pictogram, LED fast flash. Speaker: **check_desk_window** ("Moment! Please check the window desk!"). Mira's phone: coral callout "Something changed on the window desk, please check." | **[complete silence for the speaker]** |
| 1:20 | Mira walks back in, takes the umbrella, walks out. | 2-frame debounce + fresh absence → auto-resolve (`desk_resolved by=diff`), speaker **desk_clear** ("No change detected in checked zones") → 🔴 **BELEGT** "Handed back · booking protected until 15:00" (OWNER_READY, claimed by Leon) | "The board doesn't know it's an umbrella. It knows the window desk changed since a human confirmed it clean." |
| 1:40 | Point at the staff tab (optional). | the desk flag is listed; a found-item record exists only if staff confirm it | "Nothing becomes lost property until a person confirms it." |

**Pass criterion:** live webcam → mask → desk change → clip + coral card within the measured latency.
**Fallback:** play the labelled **recorded hardware run**. With no audio: the coral card + LED + the phone banner carry it. If the card stays coral > 5 s after the umbrella is gone: press **BTN2** (v1.2: BTN2 = "desk checked"; **not BTN1**, which is "still here") or tap **Desk checked** on the phone: "One press confirms the desk."

### Beat 3 · "Left early" (1:50–2:30) · shows: email flow · board-authoritative state · colours

| Time | Action | Expected | Say |
|---|---|---|---|
| 1:50 | Judge drawer → Policy clock **14:30**, **×20** → Set clock. (Leon worked, then left at 14:30; the desk is empty and clear.) | footer `14:30 ×20`; still 🔴 (claimed) | "Leon leaves at half past. Watch the clock: ×20, so ten minutes take thirty seconds." |
| 2:20 | Switch to the **Demo inbox** tab. | after 30 real s of absence: the desk check first (clear) → `early_leave_suspected` → email **"Release the remaining 20 min of Z.2.11b?"** [Release] [Keep] | "The room asks Leon instead of guessing." |
| 2:25 | Click **Release** → the confirmation page opens (GET changes nothing) → click the confirm button (POST). | board-acked `release` → R10 green guard (fresh absence + clear desk) → 🟢 **FREI / FREE**, solid frame | "Free for the next student. Green only when the camera zone is empty and the desk is clear." |

**Pass criterion:** board-acked `release` → GREEN after fresh absence + a clear desk.
**Fallback:** the inbox and magic link run host-side; the board state goes via a director command (labelled). Say: "The email flow runs on the campus server; the board decides the colour."

### Close (2:30–3:00)
- **Creativity (Christo):** "Lend, don't cancel. An authenticated acoustic check-in. Loss prevented at the door."
- **Interaction (teammate):** "Nothing to do when things go right, one action when they don't. The room handles the awkward conversation for you."
- **Board (Christo):** "Every decision you saw ran on the board: the camera and NPU, the microphones and crypto, the speaker and the screen." (Drop "microphones and crypto" if beat 1 ran on the fallback.)
- Say out loud: **"on-device AI on the Ethos-U55 NPU"** · **"our firmware sends no images"**.

### Q&A egg (Tier 2, only if built and verified): "Pull the plug"
Live Lab **Power Cycle** → card ⚪ **PRUEFE / CHECKING** → the bridge rebinds with a fresh nonce → the backend restores the last board-acked state (claimed, loan, hold, notice, last key window) → the right colour within seconds. Staff tab: "Restored from log at hh:mm:ss". Say: **"It recovers to the last confirmed state within seconds."** Never "no lost state" (changes in the last ≤ 1 s before the cut can be lost).

---

## 6. Fallback decision tree

| Failure | Do (no panic) | Say honestly |
|---|---|---|
| Webcam glare / auto-exposure | OBS scene `3 - Recorded Desk Backup (MP4)`; director sets `scene = recorded_scene` | "We're feeding our recorded desk scene into the board's real camera: see the REC SCENE badge." |
| The chime is not heard (beat 1) | **I'm here without sound** (no presence proof), or director **Door heard the last chime** (labelled INJECTED OBS) | as in beat 1 |
| No audio build passed Slot 2 | lab audio muted; card + LED + phone carry every beat | "Every alert is on the card, the LED and the phone at once." |
| The card stays coral | BTN2 or **Desk checked** on the phone | "One press confirms the desk." |
| Request shows "No answer yet… checking" | wait; if it persists, **Resend the same request** (same id, never a new one) | — |
| The loan ended before beat 1 (clock left at ×20) | Load scenario again, borrow again (≈ 1 min) or go to the recorded run | — |
| Live Lab slot unavailable | play Backup Video #2 (or #1), clearly badged **RECORDED HARDWARE RUN**; show the web app against `sim/` only if asked | "This is our unedited hardware run from the Live Lab earlier today." |

## 7. Honesty guardrails (BLUEPRINT §0, CONTRACTS §12.1)
- **Say:** "authenticated acoustic check-in" · "a person in the camera's desk zone" · "something changed on the window desk" · "no change detected in checked zones" · "labelled demo fixture" · "recovers to the last confirmed state".
- **Never say:** "encrypted" / "proof of identity" / "certified presence" for the Sound Key · a head count · "it detected an umbrella" (or any object name) · "no lost state" · unmeasured latency or power numbers · "voice controlled".
- Sound can be relayed live by an accomplice at the door. If asked: "Yes, it's demo-grade access control. Production adds short windows plus a camera presence cross-check."

## 8. Timing reference (×20 unless noted)
| Rule | Policy | Real at ×20 |
|---|---|---|
| Grace (R2) | 600 s, +600 once with "on my way" | 30 s (+30 s) |
| Vacancy before an offer (R3) | 120 s | 6 s |
| Loan (R4) | ≤ 1800 s, never past the booking end | ≤ 90 s |
| Notice on the booker's arrival (R5) | min(300 s, loan left) | ≤ 15 s (so beats 1–2 run at ×1) |
| Early leave (R13) | 600 s | 30 s |
| Sound Key validity | — | ≤ 90 real s (w−1…w+1), single use; expired = w−2/w−3 |
| Sound Key limit | — | 5 failed tries / 60 real s → 60 s cooldown |

Verified against the simulator on Sat 28 Nov ~00:05 (`web/tests/smoke_stack.py`, 49/49): hero → no-show email → purple → borrow → second borrower refused → ×1 → key_ok → RETURN_NOTICE (300 s, claimed, `key_handback` clip) → replay → expired → I've left → DESK_CHECK coral + `check_desk_window` → auto-resolve → OWNER_READY → ×20 → early-leave email → magic link GET (no change) → POST → FREE green. **Not yet verified on the board** (Slot 1/2).
