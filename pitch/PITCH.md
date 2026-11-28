# HANDOVER: stage script (v1.2)

**Sunday 29 Nov: use `PITCH_VELXIO.md`.** No Live Lab slot was free before the 10:00 deadline, so the demo board is the Velxio XIAO ESP32-S3. This file stays as the E84 version.

A 3:00 live demo, including the 30-second close. It follows `demo/CHOREOGRAPHY.md` (v1.2) beat by beat: the same times, the same speakers, the same clicks. The rules behind every line are `01_plan/CONTRACTS.md` §12 (they win over §11 and v1.0.2). Questions: `QA.md`. Checklist and pre-flight: `REHEARSAL.md`.

**Cast**
- **CHRISTO**: presenter and operator. Plays **Leon**, the booker, on his phone (Booker tab). Drives the Live Lab controls (BTN2, Power Cycle), the Demo inbox tab and the judge drawer (gear icon: telemetry + director panel).
- **TEAMMATE**: plays **Mira**, the borrower, live at our webcam desk, which the board's own camera films on the Vision Simulation Display. Owns the staged desk, a bright umbrella and the Borrower tab on her phone. Speaks the User interaction line in the close.
- The door never shows names. "Leon" and "Mira" exist only in our story and on our phones.

**Projector**: left 62 % is the Infineon Live Lab: Cam 2 (the 4.3" door card) big, Cam 1 (kit + our webcam on Display 2) small, Board Controls, lab audio ON. Right 38 % is the HANDOVER web app: Booker, Borrower, Demo inbox, judge drawer.

## 0. Stage rules and gates

- Stop talking whenever the board speaks. The jury hears it through the lab microphone.
- The teammate acts on Christo's spoken cue, never on the stream. It lags, and we measure the delay in pre-flight.
- Two clocks, said once: the policy clock (bookings, grace, loans, notices) runs ×1 in beats 1 and 2 and ×20 in beat 3. Sensor windows and Sound Key windows are always real time. The footer shows the factor.
- Say (CHOREOGRAPHY §7): "authenticated acoustic check-in", "a person in the camera's desk zone", "something changed on the window desk", "No change detected in checked zones", "labelled demo fixture", "recovers to the last confirmed state".
- Never say: "encrypted", "proof of identity" or "certified presence" for the Sound Key; a head count; that the board detects an umbrella or any other object; "no lost state"; a latency or power number we haven't measured; "voice controlled".
- **Gates.** Nothing has run on the E84 yet (MORNING_REPORT.md, Sat 03:20). Slot 1 is Sat 10:00; Slot 2 is not booked. A spoken line tagged with a gate, like `[KEY]`, is said only if that gate passed; otherwise say the **ALT** line for the failure. After Slot 2, fill the table and strike what no longer applies.

| Gate | Passes when (the CHOREOGRAPHY pass criterion) | Result |
|---|---|---|
| `[KEY]` | the Slot 2 recording shows an on-board `key_ok` + the `key_handback` clip event (no speaker driver in the image), a replay gives "already used" and an old chime "expired", and the chime is heard live on stage | [[RESULT: Slot 2 Sound Key]] |
| `[DESK]` | live webcam → person mask → desk change → clip + coral card, within the measured latency | [[RESULT: Slot 1/2 desk check]] |
| `[REL]` | a board-acked `release` turns the door green after a fresh absence and a clear desk | [[RESULT: Slot 2 release]] |
| `[AUDIO]` | the board's speaker clips are heard through the lab microphone (NOT IMPLEMENTED in the current image: clips are events only, QUALIFICATION.md; rehearse the [AUDIO failed] lines as the default) | [[RESULT: Slot 2 audio]] |
| `[BOARD]` | the beats run on the E84 (live, or our recorded hardware run), not on the simulator | [[RESULT: the mode we present]] |
| `[EGG]` | the Power Cycle restore is built and verified on the board | [[RESULT: Slot 2/3 power cycle]] |

## 1. The demo (0:00–2:30)

### 0:00–0:12 · Beat 1 · Lent, not cancelled
**Do:** Point at Cam 2.
**Expect:** red BELEGT / OCCUPIED, Cam 2 "Verliehen bis 14:40 / Lent until 14:40" (phone: "Lent until 14:40 · returns to the booking holder"). Mira works at the desk on Cam 1.
**Rule:** R3: grace over, nobody in the zone for `vacancy_s`, `lend_ok` → offered (purple). R4: a loan never crosses the booking end.
> **CHRISTO:** "Leon booked Z.2.11b, 14 to 15 o'clock. He's late. The room didn't cancel him: it lent the unclaimed time to Mira."

### 0:12–0:16 · Beat 1 · The Sound Key
**Do:** Christo taps **I'm here** on the Booker tab, phone near the laptop mic.
**Expect:** phone "Playing your Sound Key (2.4 s)…", then "Waiting for the door's answer…".
**Rule:** 2 × 1.12 s + 0.2 s gap = 2.44 s of tones carrying a 20-bit HMAC code for this 30-s window. Only the booker's logged-in account can fetch it (§12.1).
> **CHRISTO:** "Leon doesn't knock. His phone plays a one-time code."

### 0:16–0:35 · Beat 1 · The room asks
**Do:** nothing. Pause for the speaker. If the chime isn't heard within 4 s (the CHOREOGRAPHY fallback): Leon taps **I'm here without sound** (the same hand-back, labelled as a tap), then the phone's drawer → **Door heard the last chime (inject_key)**; its key event and the drawer message say `injected_observation` (the card footer keeps its camera badge), to show the check.
**Expect:** red card, banner BUCHER IST DA / "Please wrap up within 5 min", countdown 05:00. Speaker (only if an audio-out build passed Slot 2; today's image has no speaker driver and emits clip events only): the policy emits one `audio` evt, `key_handback` ("The booking holder has arrived."), which the player must chain with **return_notice** ("Please wrap up within five minutes.") as `demo/audio/clips_manifest.json` asks. Phone: "Verified. The room asked the people inside to wrap up within 5 minutes."
**Rule:** `key_ok` during a loan → RETURN_NOTICE with notice = min(5 min, loan left) (R5): the loan only gets shorter.
*(Pause 5 s: the board speaks.)*
> **CHRISTO:** "The room handles the awkward conversation. Mira gets her full five minutes."
> **CHRISTO [KEY]:** "No face recognition, no badge reader: only Leon's booking account can fetch that code, and the door checks it."
> **ALT [KEY failed]:** "The lab audio missed the chime, so Leon tapped instead, and we inject the same code, logged as injected. Same check."
> **ALT [AUDIO failed]:** "Every alert is on the door card and on the phone at once."

### 0:35–0:45 · Beat 1 · Used once
**Do:** on the phone: drawer → **Play the last chime again** (the laptop's drawer doesn't hold the phone's chime). (KEY failed: **Door heard the last chime** once more, on the phone.)
**Expect:** banner SCHON BENUTZT / ALREADY USED, clip `key_rejected`. Phone: "Already used. Wait for the next code in N s." Still the hand-back.
> **CHRISTO [KEY]:** "A recording of that chime is worthless: each code works once."
> **ALT [KEY failed]:** "Injected a second time, the same code is refused: each code works once."

### 0:45–0:55 · Beat 1 · Expired
**Do:** on the phone: drawer → **Play an expired chime** (the one fetched at T−0:30). (KEY failed: skip the click.)
**Expect:** banner CODE ABGELAUFEN / CODE EXPIRED. Still the hand-back.
> **CHRISTO [KEY]:** "And an old recording expires after about a minute."
> **ALT [KEY failed]:** "Old codes expire after about a minute too; our test suite checks that."

### 0:55–1:00 · Beat 1 · Where it was checked
**Do:** nothing.
**Expect:** still RETURN_NOTICE, countdown running.
> **CHRISTO [KEY]:** "Decoded and verified on the chip."
> **ALT [KEY failed, recorded run]:** "Verified by our decoder; the board path is in our recorded run."
> **ALT [KEY not verified]:** "Decoded on our laptop, checked by our rules; not yet on the chip."

### 1:00–1:20 · Beat 2 · The umbrella
**Do:** Christo says "Mira's done." Mira taps **I've left** on her phone, stands up and walks completely out of frame, **leaving the umbrella on the window desk**. Christo stops talking. (DESK not verified, the default image with desk sensing off: there is no coral; a few seconds (5-8 s in the simulator) after she leaves the card turns red "Handed back". Say the 1:20 ALT [DESK not verified] line then, skip the walk-back at 1:20 and the Staff tab at 1:40.)
**Expect:** after a fresh absence window (at least 5 valid frames over at least 3 real seconds): coral TISCH PRUEFEN / CHECK DESK, pulsing frame, the window zone lit on the pictogram. Speaker (only if [AUDIO] passed; otherwise a clip event): `check_desk_window` ("Moment! Please check the window desk!"). Mira's phone: "Something changed on the window desk, please check."
**Rule:** `borrower_left` + fresh absence + a desk-zone change against the baseline a person confirmed clean, person pixels excluded → DESK_CHECK (R6, §12.7).
> **CHRISTO:** "Mira's done."
*(Silence until the board has spoken.)*
> **ALT [AUDIO failed]:** "The coral card and her phone carry it."

### 1:20–1:40 · Beat 2 · Taken back
**Do:** on Christo's hand signal, Mira walks back in, takes the umbrella and walks out. If the card is still coral 5 s after the umbrella is gone: Live Lab **BTN2** (v1.2: BTN2 = desk checked; BTN1 is "still here") or **Desk checked** on her phone.
**Expect:** 2-frame debounce + fresh absence → auto-resolve (`desk_resolved` by diff), clip event `desk_clear` ("No change detected in checked zones", heard only if [AUDIO] passed), then red BELEGT / OCCUPIED, Cam 2 "Handed back - booking held" (phone: "Handed back · booking protected until 15:00") (OWNER_READY, claimed by Leon).
**Rule:** only a clear diff may say "No change detected"; BTN2 resolves with a chime and claims nothing.
*(Pause 4 s: the board speaks.)*
> **CHRISTO [DESK]:** "The board doesn't know it's an umbrella. It knows the window desk changed since a human confirmed it clean."
> **ALT [DESK failed, recorded run]:** "This is our recorded hardware run: the board doesn't know it's an umbrella, it knows the window desk changed."
> **ALT [DESK not verified]:** "This build makes no desk claim yet. Without a calibrated baseline the door stays quiet about the desk."
> **ALT [DESK stuck coral]:** "One press confirms the desk."

### 1:40–1:50 · Beat 2 · A person decides
**Do:** point at the Staff tab (optional).
**Expect:** (DESK passed) the desk flag is listed; a found-item record exists only if staff confirm it.
> **CHRISTO:** "Nothing becomes lost property until a person confirms it."

### 1:50–2:20 · Beat 3 · Leon leaves at half past
**Do:** drawer → Policy clock **14:30**, **×20** → **Set clock**. (The story: Leon worked, then left at 14:30. The desk is empty.)
**Expect:** footer 14:30 ×20; still red (claimed).
**Rule:** R13: a claimed booking with nobody in the zone for `early_leave_s` (600 policy s = 30 real s at ×20) → the desk check first → `early_leave_suspected`. A clock jump is not elapsed time.
> **CHRISTO:** "Leon leaves at half past. Watch the clock: ×20, so ten minutes take thirty seconds."
> **CHRISTO:** "The camera never says who: only whether there's a person in the camera's desk zone, and whether a desk changed."
> **CHRISTO [BOARD]:** "While we wait: every decision so far was made by the chip at the door. Phones and the server can only ask; the board answers."
> **ALT [BOARD failed]:** "While we wait: these rules are written to run on the door's chip. Phones and the server can only ask."

### 2:20–2:25 · Beat 3 · The email
**Do:** switch to the **Demo inbox** tab.
**Expect:** the desk check first (clear; with desk sensing off the email says `desk:no_baseline` and no desk check runs) → `early_leave_suspected` → email "Release the remaining 21 min of Z.2.11b?" (21 in the simulator; the board may differ by a minute) [Release] [Keep].
> **CHRISTO:** "The room asks Leon instead of guessing."

### 2:25–2:30 · Beat 3 · Green
**Do:** click **Release** → the confirmation page opens (GET changes nothing) → click its confirm button (POST).
**Expect:** board-acked `release` → the R10 green guard → green FREI / FREE, solid frame.
**Rule:** R10: green only with a fresh absence and a clear desk (a person → red, unknown → grey). §12.3: email links act only on POST, single use, owner-scoped.
> **CHRISTO [REL]:** "Free. Green only with an empty camera zone and a clear desk."
> **ALT [REL failed]:** "The email flow runs on the campus server; the board decides the colour."
> **ALT [DESK not verified]:** "Free. Green only with a fresh, empty camera zone."

## 2. The close (2:30–3:00)

At ×20 the door turns yellow BALD BELEGT / STARTING SOON at about 2:35, because the 15:00 booking is then less than 15 minutes away (shown by the simulator replay in `tests/test_pitch.py`; confirm on the board). That is correct behaviour: don't point at the door during the close.

### 2:30–2:36 · Creativity
**Line:** *Lend, don't cancel. An authenticated acoustic check-in. A desk call-back at the door.*
> **CHRISTO [DESK]:** "Creativity: lend, don't cancel. An authenticated acoustic check-in. A desk call-back at the door."
> **ALT [DESK not verified]:** "Creativity: lend, don't cancel, and an authenticated acoustic check-in at the door."

**Evidence:** room panels such as Logitech's, Joan's and Teams Rooms auto-release no-shows (QA Q5); we lend the unclaimed time and hand it back with a notice (R3–R5). The Sound Key checks the booker in with his own phone and the door's own microphone: no face, no badge, no reader (QA Q1–Q3). The desk call-back comes at the one moment that matters, as the last person leaves.

### 2:36–2:46 · User interaction
**Line:** *Nothing to do when things go right, one action when they don't.*
> **TEAMMATE:** "User interaction: nothing to do when things go right, one action when they don't. The room handles the awkward conversation for you."

**Evidence:** Mira borrowed with one tap after reading the terms and left with one tap; Leon checked in with one tap; the release was one link and one confirm. Every alert goes to the card (colour + border pattern + DE/EN words) and the phone; a speaker clip only if [AUDIO] passed (the RGB LED isn't built). Nobody confronts anybody: the door announces the hand-back and shows the countdown.

### 2:46–3:00 · Use of the board
**Line:** *Every room decision you saw ran on the board* (only if `[BOARD]` passed).
> **CHRISTO [BOARD, AUDIO]:** "Use of the board: every room decision you saw ran on it: camera with on-device AI on the Ethos-U55 NPU, microphones and crypto, speaker and screen. Our firmware sends no images."
> **ALT [AUDIO failed]:** "Use of the board: every room decision you saw ran on it: camera with on-device AI on the Ethos-U55 NPU, microphones and crypto, and the screen. Our firmware sends no images."
> **ALT [KEY failed]:** "Use of the board: every room decision you saw ran on it: camera with on-device AI on the Ethos-U55 NPU, and the screen. Our firmware sends no images."
> **ALT [BOARD failed]:** "Every room decision you saw came from our room rules in C, written for the E84; today they ran on our simulator. Our firmware sends no images."
> **ALT [BOARD failed, Velxio Plan B]:** "Use of the board: today our Plan B, an ESP32-S3 in Velxio, ran the same C room rules, with a camera heuristic instead of the NPU. Our firmware sends no images."

**Evidence:** USB camera + U55 (stock YOLACT person segmentation) → presence in the desk zone with a real-time TTL; desk-zone luma diff in C on the CM55, person pixels excluded; PDM mic 1 → Goertzel decoder → HMAC-SHA256 in portable C on the CM55 (not the crypto accelerator); the CM55 policy task is the only authority (board acks, `already_lent`, `wrong_boot`); door card drawn by the CM55 CPU into its own framebuffer on the 4.3" DSI; speaker clips as events (TLV320DAC3100 playback not built yet); BTN1 "still here", BTN2 "desk checked" in CHECK DESK, otherwise a status clip event (spoken status needs the speaker); KitProg3 UART NDJSON. The judge drawer shows `infer_ms`, `mask_pct`, `sensor_age_ms` live.

## 3. Q&A egg: "Pull the plug" (Tier 2, only if `[EGG]` passed)

**Do:** right after 3:00, drawer → Policy clock: keep the time, **×1** → **Set clock** (otherwise the 15:00 booking starts at about 3:20 and a second no-show email lands in the inbox; even at ×1 it starts about 8 real minutes later, so a long Q&A sees that email too). Then Live Lab **Power Cycle**.
**Expect:** grey PRUEFE / CHECKING → the bridge rebinds with a fresh nonce → the backend re-syncs → the same colour as before the cut. After the release there is no loan, check-in or notice to restore, so the Staff tab shows no "Restored from log" line; the full restore (loan, check-in, notice, old chime refused) needs a Power Cycle during a loan, which our simulator replay covers. Time it: [[MEASURED: seconds from Power Cycle to the restored colour]].
**Rule:** §12.4: restore only in CHECKING within 60 real s of the bind; the desk alert re-runs; pending requests fail and are never resent.
> **CHRISTO [EGG]:** "It recovers to the last confirmed state. A change in the last second before the cut can be lost, and we say so."
> **ALT [EGG failed]:** "We built the restore and test it on our simulator. On the board it isn't verified, so we won't pull the plug today."
