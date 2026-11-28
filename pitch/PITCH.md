# HANDOVER: stage script

3:00 live demo + 1:00 criteria close (4:00 total). A 2:00 cut version is in section 3.
Synchronised with PLAN §2. Every protocol word below is from `01_plan/CONTRACTS.md` (FROZEN v1.0.1). The beat times assume the policy clock that REHEARSAL §3 sets (×10 from 14:05, reset at T–0:20); the card times then follow by themselves.

**Cast**
- **CHRISTO**: presenter and operator. Drives the Live Lab board controls, the phone tabs and the Demo Director.
- **TEAMMATE**: the actor at our webcam desk, playing "Mira", the borrower. Speaks one line in the close.
- "Leon", the booking holder, exists only as the Owner tab. The names are for the story. The door shows roles only.

**Projector layout**: left two thirds is the Live Lab page: Cam 2 (door display) big, Cam 1 (kit + Vision Simulation Display) small, the Board Controls panel (USER BTN1 (SW2), USER BTN2 (SW4), Potentiometer), lab audio ON. The right third is the PWA: tabs Borrower A, Borrower B, Owner, Staff, plus the Judge drawer. Card footer badges: provenance (CAM+U55 when live) and the policy-clock factor.

## 0. Stage rules

- Stop talking whenever the board speaks. The jury has to hear it through the lab microphone.
- Act on Christo's spoken cue, not on the stream. The Live Lab video arrives a few seconds late (we measure the delay in rehearsal).
- Don't read clock times aloud. The card shows them. Say the clock is "sped up". Never say a factor the badge doesn't show.
- Say: "binary presence", "Please check the window desk", "No change detected in checked zones", "Our application exports no raw camera imagery; it processes frames locally."
- Never say: head count, how many people, that the board recognises an umbrella or any other object, signed or attested, CO2 or HVAC savings, "no video leaves", or any number we haven't measured.
- Beats marked **[1B]** depend on a Tier-1B feature (desk check, speaker, dial). Only say a 1B line if that feature passed in the image we're running. Otherwise use the **ALT** line.

## 1. Full demo (3:00)

### 0:00–0:15 · The problem
**Do:** At T–0:20 (before you speak), reset the hero scenario with the REHEARSAL §3 command (×10 from 14:05). The TEAMMATE is out of frame, holding the umbrella. The desk is empty.
**Screen:** Cam 2 shows PRUEFE / CHECKING, then BELEGT (dark: booked, grace running), and at about 0:10 it turns amber (next beat).
**Board (real):** `sync_policy` from the scenario sets the booking (14:00–15:00, `lend_ok`), the policy and the policy clock. Grace (10 policy minutes) ends at about 0:10.
**Say:**
> **CHRISTO:** "No free room, ghost bookings, lost items: three problems, one cause, a handover gone wrong. Z.2.11b is booked from two to three. Ten minutes in, it's empty, and Mira, in the corridor, needs twenty minutes."

### 0:15–0:35 · The board notices
**Do:** Point at Cam 1 (our empty desk on the Vision Simulation Display), then at Cam 2.
**Screen:** Cam 2 shows AUSLEIHBAR / CAN LEND: amber, dashed border, "up to 30 min", QR. The Owner tab shows "Your room is being lent until you arrive" with [On my way] [Release].
**Board (real):** U55 person segmentation gives binary presence `none` over a complete fresh window (at least 5 inferences across at least 3 real seconds). Grace is over and `lend_ok` is set, so the state goes to OFFERED.
**Say:**
> **CHRISTO:** "That board is in Infineon's lab. Its own camera films a screen showing our webcam, so this desk is what it sees. The NPU segments people, the board keeps only binary presence, and after seconds of fresh, empty frames it offers the room. Leon, the owner, is told."

**Bridge line (only if the card is slow):** "It won't trust one empty frame. It waits for a full window of fresh ones."

### 0:35–0:45 · A person beats the algorithm
**Do:** Live Lab: click USER BTN1 (SW2). When the card changes, open the Staff tab and clear the hold (the authorised staff `checkout`; the director may do it too).
**Screen:** Cam 2 shows BELEGT, a dark card, and the offer is withdrawn. After the clear and a fresh window, it turns amber again (this overlaps the next beat).
**Board (real):** `still_here` sets `local_hold=true` and cancels the offer. Camera results and timers never clear it. Only staff or the director can.
**Say:**
> **CHRISTO:** "Cameras miss quiet people. One press on the real button: in use. No camera or timer can undo that. Only staff can."

### 0:45–1:10 · Borrow **[1B dial, 1B speaker]**
**Do:** Live Lab: move the Potentiometer to the 20-min step. Borrower A tab: show the terms, then Borrow. Then Borrower B tab: Borrow.
**Screen:** The duration ring on Cam 2 follows the dial (10/20/30). Borrower A shows "interruptible · 5-min return notice", then "Requesting…". Cam 2 then shows GELIEHEN / LENT: blue, "returns to booking holder", the end time. The speaker says "Raum geliehen · Room lent". Borrower B is refused: "already lent".
**Board (real):** `borrow` is accepted only in OFFERED with fresh absence, no hold and no lease. The board's ack is the only success. The second request gets `already_lent`.
**Say:**
> **CHRISTO:** "Mira sets her time on the real dial. Before she commits, her phone shows the deal: interruptible, five minutes' notice. She borrows, and it says 'requesting' until the board itself says yes."

*(Pause for the speaker clip.)*

> **CHRISTO:** "A second tab tries the same room. The board refuses."

> **ALT (dial reverted):** "Twenty minutes is the default."

> **ALT (speaker reverted):** "The card, the LED and the phone all carry the same message."

### 1:10–1:25 · Studying
**Do:** The TEAMMATE sits down and puts the bright umbrella on the taped window-desk mark.
**Screen:** Cam 2 stays LENT. The Judge drawer shows presence `person`.
**Board (real):** presence `person`. The lease runs on the policy clock.
**Say:**
> **CHRISTO:** "Mira sits down. The door says 'lent', and it never shows a name or an image. The footer labels everything: live camera, sped-up policy clock."

### 1:25–1:45 · The owner arrives
**Do:** Owner tab: "I'm here", right at 1:25, not later. The full notice is 5 policy minutes, about 30 real seconds at ×10, and the walkout at 1:45 must complete inside it.
**Screen:** Cam 2 shows RUECKGABE / HAND BACK: blue, striped, "please hand back by" a time, a chime, and the signpost "free · step-free (fixture)".
**Board (real):** `owner_arrived` in LENT always starts RETURN_NOTICE for the full `notice_s`, even with presence `person`.
**Say:**
> **CHRISTO:** "Leon finally arrives. Nobody gets thrown out. Mira gets her full five minutes, right on the door, with a chime, and a signpost to a free, step-free room. That room is a labelled fixture. This one is real."

### 1:45–2:25 · Climax: the last one out **[1B desk check, 1B speaker]**
**Do:** Christo says "Mira's done" at 1:45, not later. The TEAMMATE stands and walks out of frame, leaving the umbrella. At the same moment Christo taps leave on the Borrower A tab (`borrower_left`). **Stop talking.** After the alert, the TEAMMATE comes back, takes the umbrella and leaves the frame again. If the card still says CHECK DESK about 5 s after she is out, press USER BTN1 (= `resolve_desk`).
**Screen:** Cam 2 shows TISCH PRUEFEN / CHECK DESK: coral, pulsing, a desk pictogram (no photo), the LED flashing. The speaker says "Moment! Bitte Fensterplatz prüfen. Please check the window desk!" After she takes the umbrella: "No change detected in checked zones".
**Board (real):** `borrower_left` arrives, then a fresh absence window, then the desk-zone diff against the human-confirmed baseline (mask pixels excluded) gives DESK_CHECK and the `check_desk_window` clip. Resolution follows.
**Say:**
> **CHRISTO:** "Mira's done. She taps leave on her phone and walks out."

*(Silence. Let the board speak.)*

> **CHRISTO:** "The board doesn't know that's an umbrella. It knows the window desk changed since a person confirmed it clean, and it said so at the one moment that matters: before the door closes."

*(The TEAMMATE takes the umbrella and leaves the frame.)*

> **CHRISTO:** "Umbrella back. No change detected in checked zones."

> **ALT (desk check reverted):** "Our next build compares the desk zones. Today her phone asks her to check her desk before she goes."

> **ALT (speaker reverted):** "The door, the LED and her phone all say: please check the window desk."

> **ALT (BTN1 needed):** "One press confirms the desk."

### 2:25–2:40 · Owner ready
**Do:** Open the Judge drawer.
**Screen:** Cam 2 shows BEREIT / OWNER READY: green, striped, "booking protected until 15:00". The Owner tab shows "Room ready". The Staff strip shows reclaimed minutes and resolved desk checks, computed from board events. The drawer shows `infer_ms`, `mask_pct`, `sensor_age_ms`, boot/seq/rev.
**Board (real):** OWNER_READY. The booking is protected until it ends.
**Say:**
> **CHRISTO:** "Leon gets his room back, his booking protected until it ends. The staff view counts reclaimed minutes from the board's own events. For the engineers, the drawer shows live inference time and sensor age."

### 2:40–3:00 · The punchline
**Do:** Optional, only if at least 5 s are left: USER BTN2 (SW4), and the board reads out its status.
**Screen:** Cam 2 stays OWNER READY.
**Board (real):** no change (BTN2 does not change state).
**Say:**
> **CHRISTO:** "Every room decision you just saw (offer, veto, loan, refusal, hand-back, desk check) was made on that board, from its own camera, NPU, buttons and speaker. Our application exports no raw camera imagery; it processes frames locally. One evaluation kit, at the door."

> **ALT (speaker reverted):** "...from its own camera, NPU and buttons."

## 2. Criteria close (1:00)

### 3:00–3:15 · Creativity
**Line:** *Lend, don't cancel, and catch it before it's lost.*
> **CHRISTO:** "Creativity: room systems today cancel ghost bookings. We lend them, and hand them back fairly. Instead of a lost-item marker, the room calls you back as you leave. One transaction, all three problems, one real room."

**Evidence:** occupancy products such as Logitech's room booking, Joan and Microsoft Teams Rooms auto-release no-shows, and Density and Butlr sell occupancy sensing (QA Q5). The organiser's example only *shows* a ghost booking and a lost-item marker. We *resolve* the first (an opt-in, interruptible loan with a protected hand-back) and *prevent* the second at the moment the last person leaves. A timer never frees or confiscates a room (HANDOVER_CHECK).

### 3:15–3:35 · User interaction
**Line:** *Zero steps when it works, one step when it doesn't.*
> **TEAMMATE:** "User interaction: zero steps when it works, one step when it doesn't. Studying needed nothing. Borrowing was one tap after reading the terms, leaving was one tap, and the veto was one button. Every alert reached me as speech, light, text and on my phone."

> **ALT (speaker reverted):** "...Every alert reached me as light, text and on my phone."

**Evidence:** the terms are shown before borrowing. "Requesting…" is shown until the board acks. Refusals point to a free, step-free room. States differ by border pattern, not only colour. The door shows no names and no images. BTN2 reads the status aloud. DE and EN everywhere.

### 3:35–3:55 · Use of the board
**Line:** *It sees, decides, speaks and shows, all on the board.*
> **CHRISTO:** "Use of the board: every part has a job. Camera plus Ethos-U55: binary presence. Cortex-M55: the policy, the only authority. 2.5D GPU: the door. BTN1, BTN2, the dial: controls. Speaker: the call-back. UART: every frame."

> **ALT (dial or speaker reverted):** drop "the dial" or "Speaker: the call-back."

**Evidence:** USB camera + U55 (stock YOLACT person segmentation) feed the presence adapter (frame_id, real-time TTL, `unknown` never counts as empty). The CM55 policy task is the sole authority (board ack, `already_lent`, `wrong_boot`). VGLite draws the door card on the 4.3" DSI. Remote BTN1 / BTN2 / potentiometer (ADC). TLV320DAC3100 speaker **[1B]**. KitProg3 UART NDJSON. Live `infer_ms` / `mask_pct` / `sensor_age_ms` in the Judge drawer.

### 3:55–4:00 · Thanks
> **CHRISTO:** "HANDOVER: the room that hands itself over fairly. Thank you."

## 3. Two-minute cut (2:00)

Use this when the slot is short. It drops the BTN1 veto (offer it in Q&A), the studying beat and BTN2. The TEAMMATE sits down during the borrow beat.

### 0:00–0:10 · Problem
**Do:** Reset the hero scenario at T–0:20. The desk is empty.
**Screen:** CHECKING, then evaluated.
> **CHRISTO:** "The brief's three problems are one: a handover gone wrong. Z.2.11b is booked, empty, and Mira needs twenty minutes."

### 0:10–0:25 · The board notices
**Screen:** CAN LEND (amber, dashed). The owner is notified.
> **CHRISTO:** "That board in Infineon's lab films our webcam through its own camera. Its NPU keeps only binary presence, and after seconds of fresh, empty frames it offers the room. The owner is told."

### 0:25–0:50 · Borrow **[1B dial, 1B speaker]**
**Do:** Potentiometer to 20. Borrower A: Borrow. Borrower B: Borrow. The TEAMMATE sits down with the umbrella at about 0:45.
**Screen:** The ring follows the dial. "Requesting…", then LENT. Borrower B is refused (`already_lent`).
> **CHRISTO:** "Mira sets twenty minutes on the real dial, sees the terms (interruptible, five minutes' notice) and borrows. It says 'requesting' until the board says yes. A second tab tries: refused."

> **ALT (dial reverted):** "Twenty minutes is the default."

### 0:50–1:00 · Owner arrives
**Do:** Owner tab: "I'm here".
**Screen:** HAND BACK (striped), chime, signpost (fixture).
> **CHRISTO:** "Leon arrives. Mira gets her full notice, on the door."

### 1:00–1:35 · Last one out **[1B desk check, 1B speaker]**
**Do:** Say "Mira's done". The TEAMMATE leaves, the umbrella stays. Borrower A: leave. Be silent. Then she takes the umbrella. Use BTN1 only if needed.
**Screen:** CHECK DESK + "Please check the window desk!", then "No change detected in checked zones".
> **CHRISTO:** "Mira's done, taps leave, walks out."

> **CHRISTO:** "It doesn't know that's an umbrella. It knows the window desk changed, and it said so before the door closed. Umbrella back: no change detected in checked zones."

> **ALT (desk check reverted):** "Today her phone asks her to check her desk before she goes."

> **ALT (speaker reverted):** "The door, the LED and her phone all say: please check the window desk."

### 1:35–1:45 · Owner ready
**Screen:** OWNER READY, booking protected. Staff strip.
> **CHRISTO:** "Owner ready, booking protected. The reclaimed minutes come from the board's own events."

### 1:45–2:00 · Close
**Screen:** Cam 2 stays OWNER READY.
> **CHRISTO:** "Every room decision was made on that board: camera, NPU, buttons, speaker. Our application exports no raw camera imagery; it processes frames locally. Lend, don't cancel. Zero steps when it works, one when it doesn't. HANDOVER."

> **ALT (speaker reverted):** "...camera, NPU, buttons."
