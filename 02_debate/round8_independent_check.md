# INDEPENDENT CHECK: competitor field, win odds, wow add-ons (Fri ~20:35)
Fresh agents (a field predictor, 3 jury personas, a wow strategist) with no stake in the tournament.

## Jury estimates
- **Infineon AE:** core real → C 7 / UI 6.5 / Board 8; P(win) 0.3, P(top3) 0.68; only simulated → P(win) 0.03
- **HCI prof:** core real → C 7 / UI 6.5 / Board 8.5; P(win) 0.38, P(top3) 0.75; only simulated → P(win) 0.03
- **Creativity juror:** core real → C 7 / UI 6.5 / Board 8.5; P(win) 0.3, P(top3) 0.65; only simulated → P(win) 0.03

### Infineon AE
**Already known:** Brutal answer: about 60% of what a judge sees in the 3 minutes is known. Judges have seen it as products, and Infineon has seen it in its own marketing. (1) "Booked but camera sees nobody, so the room can be reused." Occupancy-based no-show release is commercial: Density, VergeSense, Butlr, Robin/Condeco/Outlook auto-release after 15 min. Infineon sells presence sensing for meeting rooms. (2) A coloured door sign with status words and a QR code is what Joan, Evoko and Crestron panels already do. The organisers' own slide is a floor map of exactly these states. (3) A check-in or "still here" button, a phone web app with tabs and a staff dashboard are standard room-booking UX, and every team's AI assistant will build polished versions. (4) "Person segmentation on the NPU = occupancy" is the stock ml-aihub-deploy-vision example under a new label; Infineon engineers will recognise the YOLACT mask. (5) "Left-object detection" exists in airport and retail CCTV, and car rear-seat reminders exist, so the underlying concept is not unheard of. Also, our invisible engineering (nonce session binding, rev guards, dedupe, provenance labels, x20 policy clock, judge drawer) is excellent for Q&A but reads as defensive on stage and earns no creativity points. If the demo opens on an amber "booked, nobody here" card, a tired founder judge files it as "dashboard #7, but on the board" within 20 seconds.

**Genuinely new:** About 40% is new, and only one beat of it is a visible "wow". (a) LEND, DON'T CANCEL. The no-show owner keeps priority, the borrower gets interruptible minutes with a 5-minute hand-back notice, and the board refuses a second borrower. None of the predicted field archetypes (A-H) does this, and commercial panels mostly offer release or ad-hoc booking of free gaps, not sub-letting a booked room with return rights. It is clever, but on screen it is only a colour change (amber to blue), so it scores only if explained in one sentence: "we don't take the room away from the booker, we lend it". (b) THE LAST-OUT CALL-BACK. The teammate walks off leaving the umbrella, and the board's own speaker says "Moment! Please check the window desk" before they come back. This prevents a lost item instead of searching for one, it reframes the slide's third problem, it is physical, audible and human, and nobody else is likely to have it. It is the only true "wow", worth about +1.5 creativity on its own: with it creativity is about 7-7.5, without it about 5.5-6, i.e. the D/C band. (c) "A person beats the algorithm": a real button latch that no camera or timer can clear. Humane and quotable, and a small plus. (d) The "every room conflict is a handover" framing ties the three slide problems into one story. Founders like this pitch line, but it is narration, not a demo. (e) Every decision is made on the board (it refuses, it acks), which is rare among about 12 teams. Infineon judges reward it under Board, not Creativity. Net: HANDOVER is "clever and well-made", not "omg". It becomes memorable only if the umbrella moment happens live, or as a clearly labelled hardware recording, and the rest of the script stays out of its way. Our real advantage over the field is Use of the board (8 vs a field median of about 4), not creativity (7 vs the best rivals' 6-7).

**Single change that most raises our odds:** Make the forgotten-umbrella call-back the spine of the demo and make it real on the board. Spend the whole Tier-1B budget and the first Saturday slot after core.hex on just two things: the desk-zone diff and one speaker clip. Cut the pot dial, the Borrower-B refusal, the staff strip, the judge drawer and the x20 badge talk from the 3-minute script (keep them for Q&A). Re-cut the demo into 3 beats one person can follow on a projected Cam 2: (1) booked room, nobody here, "we lend it, we don't cancel it"; (2) Mira borrows and the door turns blue; (3) Mira leaves her umbrella and the board itself calls her back. Precondition, tonight: finish the ModusToolbox install and grab the earliest Live Lab slots, including overnight Saturday and the last slot before 11:00 Sunday. As of 20:15 no target build exists, and if the core never reaches the board our odds fall from about 30% to about 3% whatever the concept. Rough overall odds today: about 0.6 chance the core works, so about 19% to win and about 46% for a podium, against a random team's ~8% (12 teams). The umbrella being real live is the biggest lever on top of that.

### HCI prof
**Already known:** I am judging this as an Infineon application engineer. About 70% of HANDOVER is ground I already know well. It is done carefully, but it is not new.
(1) "Camera sees nobody, so it's a ghost booking, so release or lend the room." Our own smart-building marketing already says this, using XENSIV radar for occupancy. Commercial door panels (Evoko, Joan, Teams Rooms) already do check-in plus auto-release, and the organisers' slide shows the same dashboard.
(2) The stock YOLACT person segmentation in Deploy Vision. Every application engineer has watched that blue person mask in the Live Lab dozens of times, along with Face ID, gesture and RPS. Just running it earns nothing. The only credit is for what you do with mask_buffer.
(3) The door-state colours, the QR code, the phone PWA, the staff strip and the event log. These are commodity. With AI assistants, every team will have a polished web UI, so it doesn't separate you.
(4) BTN1 and the pot. Every team uses them because they are the only remote inputs. The pot as a "duration dial" looks like "we used the pot because it was there". It earns no extra credit on "why it matters" and costs about 25 s of a 3-min demo.
(5) The algorithm itself. Frame differencing to find a left-behind object is classic "abandoned object detection" from CCTV analytics.
(6) Speaker prompts. The stock i2s example makes these easy.
(7) What is missing. The PSOC Edge headline, AI at microamp-level power, is absent, and we will notice. A voice team, if one exists, will look more like a literal "assistant".
(8) Complexity. Nine states, two phone tabs, the pot, BTN1, a staff strip and a x20 clock, all watched through a projected Live Lab stream. Judges will lose the thread before the climax.

**Genuinely new:** What is genuinely new is small, but it is real.
(1) The technical idea I would respect. It uses the NPU's person mask, pulled out of the closed embedUR library after ml_pipeline_post_process(), as a "don't care" mask for a classical luma+edge desk-zone diff on the CM55. That is the NPU where AI is needed and cheap pixel maths where it is not. It suits a microcontroller well, and I have not seen a hackathon team do it. It needs one clear sentence in the pitch, or the jury will just see a frame diff.
(2) The one wow moment. The room speaks to the last person leaving: "Moment! Please check the window desk". The lost-item problem is stopped when the item is left, not searched for later. That is emotional, easy to follow in a projected room, and shown through the real camera chain (webcam to Vision Simulation Display to EVK camera to U55). People would remember you as "the umbrella team".
(3) Lending instead of cancelling, with a hand-back. This is a fresh social idea compared with auto-release, but it is abstract. It takes words to explain and earns smart points, not wow points.
(4) The board as the only authority. The cloud only mirrors the board's acks, sources are labelled, and the judge drawer shows infer_ms and sensor_age_ms. This builds credibility and wins Q&A. It is not wow.
(5) A custom VGLite door card in place of the stock blue overlay. This is visible proof to an application engineer that the team really went into the code.
Verdict: it is a wow only if the umbrella call-back runs live on the board, or as a clearly labelled hardware recording. Without that, it is a well-made version of the slide idea, and it lands in the same band as a good embedded door-panel team.

**Single change that most raises our odds:** Make the left-behind call-back, not the lending, the core of the product, the build order and the demo.

1. Shrink Slot 1 to one goal. Flash stock ml-aihub-deploy-vision plus about 30 lines after ml_pipeline_post_process(). They print mask_pct and 2-3 zone luma/edge sums as NDJSON on COM4. Meanwhile the teammate sits down, leaves, and leaves a big bright umbrella in front of the webcam. One hour then shows whether both signals (presence, and the desk change) survive the real optical path. The current S1.1-S1.6 list, which includes the custom card, the COM4 round trip, a loan and the BTN veto, is too much for a first 60-min slot that also has to cover learning the remote PC.

2. Move the desk check and the speaker clip into Tier 1, ahead of the pot dial, the phone lend flow, the second-tab refusal, RETURN_NOTICE and the staff strip.

3. Cut the demo to 3 beats. Open with the problem ("every week someone loses an umbrella or charger in Z.2.11b"). Beat 1: the booked, empty room is lent with one tap, and the board decides. Beat 2: the borrower leaves without the umbrella. Beat 3: the room calls them back by voice, they return, and the card says "thanks". The pot, the BTN1 veto and the hand-back become 10-s cameos or Q&A material.

4. Add one sentence for the Infineon judges: "In a product: XENSIV radar for presence, and the camera wakes only for the exit check." It shows you know our portfolio and answers the privacy question before it is asked.

Why this is the lever: the umbrella moment is the only part no rival will have. It moves creativity from about 6 to 7.5, makes the interaction readable (about 6.5 to 7.5), and keeps board use at about 8.5.

My honest overall odds as planned now:
- Chance that the core, umbrella included, really works on the board: about 0.30.
- Chance of winning: about 15-18%.
- Chance of a podium: about 40%.
- Baseline for a random team: 8% to win, 25% podium.

The earlier estimate of 20-25% to win and 50% podium is somewhat optimistic. It rests on a plan scored by same-model judges, and it underrates the risk of custom firmware on a closed library with only 2-3 board slots. With this change I would expect about 22-25% to win and about 50% podium.

### Creativity juror
**Already known:** Honest verdict: most of what HANDOVER is built on is already known, and the Infineon judges know it best.

(1) Using occupancy sensing to catch a ghost booking and free the room is a standard product. Infineon already markets presence sensing for meeting-room occupancy. VergeSense, Density and Butlr sell occupancy sensing, and Robin and Condeco release a room after a 15-minute no-show.

(2) The traffic-light door panel (big state word, LED, QR code to book) is what Evoko, Logitech Tap Scheduler, Crestron and Joan already sell. Our three reading distances, patterns as well as colour, and German plus English are good craft, not novelty.

(3) Spotting objects left behind is a textbook surveillance computer-vision task (abandoned-object benchmarks since PETS 2006). Reminders when you walk away already exist in cars (rear-seat reminders) and in trackers (AirTag and Tile left-behind alerts).

(4) Every team has AI coding assistants, so every team will have a polished web app with roles, a staff dashboard and an event log. Our app, staff strip and judge drawer earn no extra points as a UI.

(5) Using the lab potentiometer as a "duration dial" on a door looks like "the lab has a pot", not like something a person at a door would want. An HCI judge will notice. Two phone tabs, the pot, BTN1, BTN2, the staff strip and the judge drawer, shown on a 4.3-inch screen filmed by a webcam and projected with a few seconds of lag, is the classic over-stuffed feature demo. That costs points on "how easy is it to use".

Compared with the predicted field: 3–5 teams will lead with "presence shows a ghost booking", and 1–2 will actually show it. If our demo opens with that, our first 35 seconds look like theirs.

**Genuinely new:** (1) "Lend, don't cancel." Today a ghost booking is a yes/no rule: cancel the room or keep it. HANDOVER turns it into an opt-in loan that the owner can interrupt, with a protected hand-back. The closest things that exist are library "temporary leave" seat timers and auto-release, and neither keeps the owner's right while someone else uses the room. It also handles the social side: the board is a neutral referee, so nobody has to throw anyone out at the door. This is our strongest HCI idea, but only if the pitch says out loud why the owner gains: with normal auto-release they lose the room, with HANDOVER they keep it. The script never says this yet.

(2) Preventing loss instead of a lost-and-found. The room speaks at the one moment that matters, when the last person leaves, instead of marking a lost item afterwards. I expect no other team to do this.

(3) A person outranks the algorithm. The BTN1 "still here" latch can't be cleared by any camera result or timer. The phone shows "Requesting..." until the board confirms, so it never claims success too early. Both are sound and rare at hackathons, though not wow on their own.

(4) Privacy is part of the design. The board keeps only "person there or not", ignores person pixels when it checks the desk, shows no names or images on the door, and labels on the door itself whether the input is live or simulated.

(5) The real "omg" is a loop, not an idea. A person in Klagenfurt walks away from a desk on a webcam. A board in Infineon's lab sees it through its own camera and AI chip (the Ethos-U55 NPU), decides on the chip, and calls her back out loud through the lab speaker. If that is real and audible, it is the most memorable 20 seconds of the Infineon track. If it is simulated, most of the novelty disappears, because judges score an idea they can't see working like a slide.

Overall: a clever but incremental twist on how room booking works, built on a known base. It is not a new kind of interaction. If the core works but the umbrella check or the speaker fails, I would score it about 6 / 6.5 / 7.5 = 20, which sits right on the predicted top-3 cut.

**Single change that most raises our odds:** Build everything around the umbrella call-back, and make it the core build instead of a 2-hour optional spike.

- **The camera alone should trigger it.** The board fires when a person disappears over a short, debounced real-time window and a desk zone has changed. No phone "leave" tap. In the current script Christo taps "leave" at the exact moment Mira walks out. That looks staged and contradicts our own line "zero steps when it works".
- **The speaker clip is part of the core.** Build it and record it on the board in Slot 2, before any lending polish.
- **Cut the 3 minutes to three beats** a jury can follow on a lagging webcam stream:
  1. An empty booked room shows CAN LEND, and the owner keeps the booking. Say why that beats auto-release.
  2. The owner arrives, and the door shows HAND BACK with the full notice time.
  3. The last person walks away and the room calls her back.
- **Move to Q&A:** the pot dial, the second-tab refusal, BTN2 and the judge drawer.
- **Consider opening** with 10 seconds of the call-back.

Effect, as I estimate it: about +1 creativity and +1 interaction when it works, and the only thing that sets us apart is no longer in the riskiest part of the build. That moves P(win | core works) from about 0.30 to about 0.38.

Overall odds: I put P(core works on the board) nearer 0.5 than the predictor's 0.65, because there are 2 boards for everyone and the vision library is closed source. That gives about a 15–20% chance of winning and about 40% of a podium. The baseline for a random team is about 8% and 25%.

---
# Predicted competitor field
# How the ~12 Infineon teams will compete on Sunday (judge's prediction)

Sources read: CHALLENGE.md, JUDGING_CRITERIA.md, DISCORD_INFO.md, BOARD_FACTS.md (including the Live Lab section), EXAMPLES_DIGEST.md and 01_plan/PLAN.md, all under C:\Users\chris\Desktop\hackathon\. All numbers below are my own estimates, not measurements.

## 0. What limits every team

- **Board time is the bottleneck, not code.**
  - There are 2 boards, and about 38.75 h remain, so at most about 77 board-hours exist, roughly 6 h per team in theory.
  - In practice Saturday 10:00–22:00 and Sunday 06:00–11:00 will be fully booked. Most teams will get only 1–3 slots, and each team's first slot is usually spent learning the remote Windows PC, ModusToolbox builds, the BOOT SW position and the COM4 port.
  - AI assistants make code cheap but do not create board time. So web UIs will be polished and look much the same across the field, and the board work is what separates teams.
- **The rules for the board on presentation day are unknown**, so many teams will show recordings. The jury watches the board through the Live Lab streams, and nobody touches it.
- **Inputs other teams can fake on stage:** the Vision Simulation Display (the camera sees whatever their webcam shows), the lab speaker (the board's mics hear their browser audio), BTN1/BTN2, the potentiometer and UART.
  - The 6 out-of-box demos (Face ID, Hand Gesture, Rock-Paper-Scissors, Music Player with voice, Carousel, Video Player) run immediately. They are the easiest real thing to show, and several teams will simply rename them.
- **What I expect the field to achieve on the board:**
  - ~6–7 of 12 teams: the board does token work (hello-world, LED, a few printed lines, or an unmodified demo shown for 20 s).
  - ~3–4 teams: real but mostly unmodified example firmware, re-explained to fit the room story.
  - ~1–3 teams: custom firmware where the board actually makes decisions.
- **Local context:** Infineon's big Villach site is about 40 km away, so a team with ModusToolbox or PSOC experience from working-student jobs or internships is likely.
- **Infineon already sells this story.** Its marketing for smart buildings already uses presence sensing for meeting-room occupancy. "Sensor sees nobody, so the room is free" is old news to Infineon judges.

## 1. Archetype distribution (primary archetype per team; counts overlap, total ≈ 12)

C / I / B = Creativity / Interaction / Use of the board, each out of 10.

| # | Archetype | Teams | What they show | Real board work? | Strengths | Weaknesses | C / I / B | Total |
|---|---|---|---|---|---|---|---|---|
| A | **Slide-clone dashboard**: the slide's floor map (occupied / ghost / free / lost tiles) with simulated sensor JSON, check-in QR and auto-release countdown | 3 (2–5) | Polished React map; the board blinks an LED, prints fake occupancy on UART, or a button press marks "checked in" | No. Hello-world or example level | Looks finished; clear problem statement | Exactly the organisers' own example; Infineon judges see the board as decoration | 3–4 / 5–6 / 2–3 | **11–13** |
| B | **LLM concierge**: chat or voice on a laptop or phone (GPT/Claude/Gemini with tool calls over a mock booking database), e.g. "find me a quiet room for 4 at 14:00" | 2 (1–3) | Slick chat UI; the board shows the answer text or an LED, or acts as a "terminal" | Mostly no; all intelligence is off-board | Fits "AI hackathon" and "interactive assistant"; faculty judges like it | The board could be removed without loss; usually no sensing; hard questions about hallucinated bookings | 4–6 / 6–7 / 2–4 | **13–16** |
| C | **Stock vision demo, re-explained**: Face ID check-in ("the booker shows their face, so no ghost booking"), person segmentation as occupancy, or hand gesture check-in | 2–3 | An out-of-box or stock example on Cam 2 with its stock overlay; maybe a Python script parsing UART into a dashboard fed partly by simulated data | Partly. Real camera and NPU, but no custom logic on the board | Real hardware working live, cheap to get | Stock UI on the door; Face ID raises GDPR Art. 9 biometrics questions; the room logic is off-board | 4–6 / 4–6 / 5–7 | **14–18** |
| D | **Embedded door panel**: custom LVGL door UI on the 4.3" screen, BTN1/BTN2 check-in and extend, pot, Wi-Fi TCP/MQTT/web server to a dashboard, auto-release, maybe display sleep with the power graph as evidence | 1–2 | A clean, live door sign that changes state; maybe a µA power trace | **Yes.** Custom firmware | Reliable and simple; low power is Infineon's favourite PSOC Edge message; strong "why this capability" answers | Creatively it is the default (check-in plus auto-release); presence often comes from buttons, not sensing | 5–6 / 6–8 / 7–8 | **18–22** |
| E | **Voice room assistant**: "OK Infineon, I'm here / find me a free room", push-to-talk on BTN1, spoken replies, text on the display | 1 (0–2); about half reach demo quality | Mics, wake word and intents on the NPU over the lab audio path, a spoken answer, a display card | **Yes**, if they repurpose intents (custom phrases need a cloud account) | Literally an "interactive assistant"; audible, so easy for a room to follow; heavy board use | English only; licence resets after 15–30 min; weak signal-to-noise through the lab speaker; flaky live | 6–7 / 7–8 / 7–9 if it works (falls to 14–16 if it breaks) | **20–24** |
| F | **Lost-item specialist**: BLE FindMe, where "the board is the lost tag" and the lab phone makes it beep; or a before/after desk photo diff; or photo upload plus LLM matching on a laptop | 1 (0–2) | A cute phone-to-board ping, or a matching web app | Small to medium | Funny and memorable; tackles the least-covered slide problem | Barely about rooms; the BLE example is stock; LLM matching is off-board | 5–7 / 5–6 / 3–6 | **13–19** |
| G | **Sensor-zoo smart node**: microphone loudness as a "quiet room finder", IMU knocks, pot as fake temperature, power graph, Wi-Fi | 0.5–1 | A list of features, each a stock example | Medium, but disconnected | Covers many capabilities | No complete scenario; "why it matters" is thin | 4–6 / 4–5 / 5–7 | **14–17** |
| H | **Didn't make it**: no slot or a failed build; slides, Figma and a video of a stock demo | 1–2 | Slides | No | — | — | 3–5 / 3–5 / 0–2 | **7–11** |

**Expected scores across the field:** the median team scores about 14–15/30, the top-3 cut is about 19–20, and the winner scores about 21–24. Judges usually score 4–8 with about ±2 points of noise, so pitch delivery decides close calls. Use of the board is where the field is weakest: about 8 of 12 teams will score 5 or less there.

## 2. The 2–3 rivals that could beat us

**1. Voice door assistant (E) done well.** Chance that a demo-quality one exists among the 12 teams: about 20–30%.
- **Their demo:** push-to-talk or the wake word through the lab speaker, "I'm here for room 2.1.07", then a spoken "Checked in, room held until 15:00" and a display card. Then "Where's a free room?" and the answer "2.1.10, 20 m left".
- **Why it beats us:**
  - It is the literal reading of "interactive assistant".
  - Audio carries in a projected demo far better than a 4.3" screen filmed by a webcam.
  - It is one input and one output, with no phones, pot or staff strip to follow.
  - Mics, the NPU, the speaker and the display all work on the board.
- **Where it fails:** wake-word accuracy over the lab audio path, the licence reset, and English-only intents. Repurposed music intents can sound hacky if the speaker says the wrong thing.
- **Its score:** 21–24 if it works live, about 15 if it breaks.

**2. The experienced embedded team (D), possibly Infineon working students.** Chance that at least one exists: about 40–50%.
- **Their demo:** a crisp custom LVGL door sign, two-button check-in and extend, an MQTT dashboard, auto-release, and "display drops to ULP when the room is empty", with the live 1V8/3V3 graph going from 19.65 mA to 68 µA as proof.
- **Why it beats us:**
  - It is reliable, short and live.
  - It speaks Infineon's own language (edge AI at low power, measured).
  - It gives an excellent answer to "why these capabilities".
- **Where it is weak:** creativity of about 5–6, because it is the slide's idea done properly. The presence signal is often a button, not sensing.
- **Its score:** 19–22. It wins if our demo looks complex or partly simulated.

**3. Real vision plus an LLM agent (a C+B hybrid).** Chance: about 30–40%.
- **Their demo:**
  - Stock person segmentation or Face ID on the board feeds an LLM that explains the situation: "2.1.07 booked but empty for 14 min; shall I message the booker and offer it to you?"
  - The booker is offered a conversational "release / keep".
  - The interface is a polished AI-built phone app.
- **Why it beats us:**
  - It is very much an AI-hackathon project, with natural language.
  - The "negotiation with the booker" story partly overlaps our lend idea.
  - Faculty or organiser judges may rank it first.
- **Where it is weak:** the board runs stock firmware and the decision logic is off-board, so expect about 5–6 on board use. Face ID brings biometrics questions.
- **Its score:** 19–21.

**Wildcard:** a Face ID check-in team (C at its best), which is live, real and simple, at about 18–19.

## 3. What this means for HANDOVER

- **Not unique.** "Camera presence means a ghost booking, so release the room" is something 3–5 teams will try and 1–2 will show. Infineon already knows the concept. Do not lead with it.
- **Likely unique (expected 0 other teams):**
  - lending with a hand-back, decided on the board;
  - the spoken call-back on exit when something is left on the desk (the umbrella);
  - the human "still here" button latch;
  - the provenance labels and the judge telemetry drawer.
- **The umbrella call-back is our only "wow" moment.** If it isn't real (live, or a clearly labelled hardware recording), our creativity falls to about 6 and we land in the D/C band.
- **Structural edge.** With Tier 1 + 1B working we score 8–9 on board use while the field median is about 4. That is a cushion of roughly 4 points, and it puts us level with D/E, not ahead.
- **Gaps the rivals exploit:**
  - **No voice input**, so E wins on "assistant" literalness. Speaker output partly answers this.
  - **The power story is cut**, so D wins Infineon's favourite talking point. A 10–15 s measured power beat would close it cheaply, but only if the measurement shows a real difference.
  - **"AI" is barely visible**, so say "on-device AI on the Ethos-U55 NPU" out loud.
- **Complexity is our main risk on the interaction score.** The demo has 9 states, 2 phone tabs, the pot, BTN1 and a staff strip in 3 minutes, watched through a projected Live Lab stream. Judges may lose the thread. A simple voice demo will feel easier.
  - Make it 3 clear beats: ghost booking → lend, hand-back, umbrella.
  - Check that the door card is readable at Cam 2 stream resolution.
- **Slots:** take overnight Saturday slots and the last slot before Sunday 11:00 now.

## 4. Rough chances of winning (subjective)

| Scenario | Chance it happens | Our score | Chance of 1st | Chance of top 3 |
|---|---|---|---|---|
| S1: Tier 1 + desk call-back + speaker all real | ~0.30 | 22–25 | ~50% | ~85% |
| S2: Tier 1 real, 1B partial | ~0.35 | 19–22 | ~22% | ~60% |
| S3: firmware mostly fails; simulator + stock demo | ~0.35 | 14–17 | ~4% | ~15% |

Overall that is about a **20–25% chance of winning** and about a **50% chance of a podium**, against an 8% baseline for a random team. The deciding factors are making the umbrella moment real and keeping the demo legible, not adding features.

---
# Wow add-on strategy
# Wow add-ons for HANDOVER, ranked (ruthless view)

Sources read: CHALLENGE.md, JUDGING_CRITERIA.md, DISCORD_INFO.md, BOARD_FACTS.md (incl. the LIVE LAB section), EXAMPLES_DIGEST.md, 01_plan/PLAN.md, plus CONTRACTS.md (borrow/already_lent/session rules), HUMAN_ROLES.md and the Live Lab user manual and supported-examples text under 00_challenge_brief/infineon_docs/live-lab/. Every probability and point value below is my own estimate. Nothing was measured.

## Verdict
- **One addition is clearly worth doing:** (b) "the jury plays the user", reshaped into a **borrow race that the board settles**. It needs no new firmware and no extra board slot beyond a 3-minute internet probe. It also strengthens the umbrella climax.
- **One more is worth it only if a strict condition holds:** a new idea, "**Knock, and the room answers**". It uses the board's mics to hear a door knock. Build it only after the umbrella call-back is recorded on the board. If it fails, the BTN2 "doorbell" covers it.
- **Not worth the risk:** the Sound Key in either direction (a), the combined idea (c) and BLE (d). They take firmware and slot time away from the umbrella, they pass through 3 to 5 unknown audio stages, and (c) undermines its own claim (see below).
- **Bigger than any add-on:** making the umbrella call-back real on the board. Nothing below may touch Codex's critical path before Backup Video #2.

## Ranking
Score = (points gained if it works) × P(works by Sun 11:00, given the core runs on the board) − (expected points lost from the core).

| # | Idea | Points if it works (C/I/B) | P | Cost | Risk to core | Score | Verdict |
|---|---|---|---|---|---|---|---|
| 1 | **(b)+ Jury borrow race**; the winning judge's phone also gets the umbrella call-back | +1.5 (C +0.4, I +0.8, B +0.3) | ~0.45 if the board is live at the pitch; ~0.30 overall | Claude 3–4 h, Antigravity ~3 h, Codex 0–1 h | ~0.05 | **+0.4** | **DO** |
| 2 | **(e) Knock → the room answers** (PDM mic, transient-pattern detector on the CM55, spoken reply) | +1.2 (C +0.4, I +0.4, B +0.4) | ~0.30 | Claude 2–3 h, Codex 2–3 h + 10 min of board time, Antigravity 1 h | ~0.10 if gated | **+0.25** | **Only after Backup Video #2** |
| 3 | (e) Duty-cycled NPU power beat (inference at 1 Hz in stable states, shown on the live 1V8 graph) | +0.4 (B) | ~0.5 | Codex 1 h + 10 min | 0.1 | +0.1 | Optional Q&A slide |
| 4 | (a1) Sound Key, board→phone (speaker chime carries a code; the phone web page decodes it) | +0.5 | ~0.4 | Antigravity ~4 h, Codex 0.5 h, 10 min | 0.15 | ~+0.05 | **NO** |
| 5 | (a2) Sound Key, phone→board (on-device decode with Helium) | +1.0 | ~0.2 | Codex 4–6 h | 0.4 | −0.2 | **NO** |
| 6 | (c) The jury's phones check in from the hall-speaker chime | +2.0 | ~0.08 | high | 0.3 | −0.15 | **NO** |
| 7 | (d) BLE beacon / left-phone detection | +0.3 | ~0.1 | Codex 3–5 h | 0.3 | −0.25 | **NO** |

### Why the lower ones lose
- **(a1) Sound Key, board→phone.** Data-over-sound is a known technique (Chirp, ggwave). For "presence proof", a rotating 4-digit code on the door card does the same job with no audio risk. The audio path is long: EVK speaker → lab mic → stream → laptop → hall PA → reverberant hall → phone mic, and iOS may keep its voice processing on. A chirping study room is also bad UX.
- **(a2) Sound Key, phone→board.** It needs PDM capture plus an FSK decoder inside the vision image. That is the same integration cost as the knock, with a fragile signal and a less natural interaction.
- **(c) Combined.** This one undermines its own claim. A judge in Klagenfurt passing a "physical presence" check by listening to a stream from the remote lab shows that the check can be relayed. On top of that, the judges would have to grant microphone permission to an unknown URL, which looks bad in a pitch built around privacy.
- **(d) BLE.**
  - No example scans BLE; all of them are peripheral only.
  - A PWA cannot advertise BLE (Web Bluetooth is central only), and phone MAC addresses are randomised.
  - The lab phone is probably view-only.
  - The judges' phones are far outside BLE range of the lab.
  - At best the jury sees one row in a scanner list.

## TOP 1: the jury borrow race (b), with the call-back on the winning judge's phone
**Why it wins.**
- It turns the judges into the student in the corridor. That is the brief's own "start with the problem the person faces, show how they use it", and it is direct evidence for the interaction score.
- "The board is the only authority" becomes visible on 4 phones at once. The second-tab refusal that the jury said to cut becomes a natural, funny moment instead.
- The umbrella climax lands on a judge's own phone.

**Demo moment.**
1. **0:00–0:15.** "Z.2.11b is booked 14–15, it's 14:13, nobody is in it. You're the student in the corridor. Scan." The slide shows a large, sharp QR next to the Cam 2 door feed.
2. **0:15–0:40.** The judges' phones show the board's live state: "AUSLEIHBAR · CAN LEND · up to 20 min · the booking holder keeps priority" and a single [Borrow 20 min] button. Each tap shows "Requesting…".
   - About 2–3 s later, one phone shows "Yours until 14:45 · returns to the booking holder".
   - The others show "The board said no: already lent · Smart Box 1 free (fixture)".
   - Cam 2 turns blue, "GELIEHEN · LENT", and the speaker says "Raum geliehen".
   - A slide counter reads "4 requests → 1 granted, 3 refused, decided on the board".
3. The teammate sits down as the winner's stand-in.
4. There is a 10-s hand-back cameo.
5. **Climax.** The teammate leaves, the umbrella stays.
   - The board's voice over the hall PA: "Moment! Bitte Fensterplatz prüfen."
   - At the same moment the winning judge's phone turns coral and plays a sound (Android also vibrates; iOS cannot vibrate from a web page): "You left something on the window desk".
   - The teammate comes back, and both the card and the phone show "No change detected · thanks".

**Effort split.**
- **Claude (backend/bridge).**
  - Public reachability. Preferably a stable URL; a quick tunnel's random URL must not be baked into the firmware QR. The humans choose and create any hosting or tunnel account.
  - A director "jury mode" window (on for about 2 min, then off). It mints one anonymous borrower session per scan (s-j1…) and rate-limits per token and per IP. It never exposes owner, staff or director tokens and collects no personal data.
  - **Concurrent borrows are sent to the board one at a time**, each with a fresh expect_rev, so the losers get the board's own `already_lent` and not `rev_mismatch`.
  - SSE fan-out to all phones, and the DESK_CHECK alert pushed to the lease holder's session.
  - A stdlib-only HTTPS long-poll fallback in the bridge in case WSS is blocked by a proxy. pyserial is vendored or uploaded, so no pip is needed on the lab PC.
  - A load test with 15 simultaneous clients against `sim/`.
- **Antigravity (web/demo).**
  - A one-screen first-time flow, then winner and refused screens.
  - The coral desk-check alert, with audio unlocked by the Borrow tap.
  - The slide QR, the request counter and a QR-size check on the Cam 2 stream.
  - A rehearsal with 3 phones on mobile data.
- **Codex.** Nothing for the race itself. About 1 h for a **camera-only exit trigger**, which juror 2 also asked for: in LENT/RETURN_NOTICE, presence person→none over the full window runs the desk check without ending the lease. This needs a CONTRACTS amendment, because a judge holds the borrower session and cannot sensibly tap "I've left".

**Slot 1 go/no-go (about 3 min, no flash).**
- On the lab PC, run PowerShell `Invoke-WebRequest https://<our host>/healthz`.
- Then run `python bridge\probe.py` over WSS, and over HTTPS long-poll if WSS fails.
- Also try the Live Lab Python Console as a second egress path.
- **GO** if either transport round-trips in under 1 s. **NO-GO** if there is no egress: drop (b) and keep the plan's local mode (backend and PWA on the lab PC).
- Slot 2 confirmation: 3 phones scan the QR from the stream at 3 m and tap at the same time. Exactly one LENT ack should arrive within 3 s and two board-issued `already_lent` within 5 s.

**Fallback.**
- If no judge scans within 12 s, or the tunnel is down, the presenter's pre-loaded phone borrows and a second pre-loaded phone shows the refusal. This is today's plan.
- If the bridge drops, the phones honestly show "board not reachable · still checking" and the button-driven beats carry on.
- **Hard dependency:** the board must be live during the pitch. The organisers have not yet said whether it will be, so keep asking on Discord. If they require recordings, (b) loses most of its value.

## TOP 2: "Knock, and the room answers" (gated stretch)
**Why.**
- Knocking is how people already ask "is anyone in there?".
- The room answers for the absent booker and explains the loan in one spoken sentence. That fixes the jury's "lending is abstract" complaint.
- It adds "hears" to "sees · decides · speaks · shows": the mics are used, with a clear reason.
- It is much more robust than FSK: an impulsive, broadband signal and simple DSP.

**Demo moment (it can open the pitch, before the race).** The presenter knocks twice on the table by the laptop mic. About 1.5–2.5 s later the hall hears the board: "Gebucht, aber niemand da, ich kann ihn 20 Minuten verleihen · Booked, nobody's here, I can lend it for 20 minutes." Cam 2 shows CAN LEND. In LENT the reply is "Occupied · lent until 14:45".

**Effort split.**
- **Claude.** A portable C99 `knock.c/.h`: envelope follower, adaptive noise floor, onset detection with a crest-factor and short-decay check, and a 2–3 onset pattern with 120–600 ms between onsets. Plus a host test harness running on real lab-path recordings, and a CONTRACTS amendment (`evt knock` → state-to-clip mapping).
- **Codex.** PDM-PCM on the CM55 inside the 1B audio build (16 kHz mono, one mic), ring buffer → low-priority task → `knock_feed()`. Detection is **muted while the board's own clip plays, plus 400 ms**, so it cannot trigger itself.
- **Antigravity.** 3 reply clips in DE and EN (the teammate's voice, 3 s or less each), a `knock.wav` fallback injected through the Live Lab mic selector, and a judge-drawer line ("heard: knock, 2 onsets").

**Slot 1 go/no-go (about 2 min, no flash, no custom firmware).**
- Knock 10 times and talk for 20 s into the Live Lab mic.
- Record the lab-mic return, which hears the lab speaker, on our laptop (or in Audacity on the lab PC). This shows what WebRTC NS/AGC, and any keyboard-click suppressor in Chrome, do to knocks. It also characterises the return path for the speaker clips.
- **GO to build** if the onsets survive at 15 dB or more above the floor and the host detector scores at least 9/10 with 0 false positives on the speech.
- On-board gate in Slot 2 or 3: at least 8/10 detected within 1.5 s, and 0 false triggers over 60 s of talking plus own-clip playback.
- **Cut** if the umbrella is not recorded on the board by about Sat 18:00.

**Fallback.** BTN2 as a "doorbell" gives the same spoken answer. It is already a Tier-2 item, so the beat survives. Keep the laptop mic muted except during the knock, to avoid a feedback loop (laptop mic → lab speaker → lab mic → hall PA).

## If someone still insists on the Sound Key, the robust design
- **Modulation.** One tone at a time (single-tone MFSK), not simultaneous multi-tone or DTMF. In-band DTMF over compressed voice codecs is known to be unreliable, which is why RFC 4733 exists.
  - 8 pentatonic tones between about 1.0 and 2.7 kHz (3 bits per symbol), so it sounds like a melody.
  - 80 ms symbols with 10 ms raised-cosine ramps, and every tone different from the one before. This keeps the signal non-stationary for noise suppression and makes it self-clocking.
  - A 3-note rising preamble.
  - A payload of a 16-bit code + 8-bit CRC, about 1.1 s in total, sent twice.
  - Decoding with a Goertzel filter bank on a 20 ms hop. The code is valid in the current and the previous window, and **the board checks it**.
- **Band.** Stay between 0.8 and 4 kHz. Narrow or wideband Opus, laptop speakers and PAs all handle that range.
- **Phone capture.** Request `echoCancellation/noiseSuppression/autoGainControl:false` (iOS may ignore it).
- **Fastest path.** Precompute the clips on the host (for example with ggwave, MIT licence; check its low-end-device protocols) and store them as WAV C-arrays, so the board only plays a clip.
- **Fallback.** The same code as 4 large digits on the door card.

## Free changes
- Say "on-device AI on the Ethos-U55" out loud.
- Add one line: "In a product: XENSIV radar for presence, and the camera wakes only for the exit check."
- Cut the pot dial, the BTN1 veto and the second-tab refusal from the 3-minute script. The race replaces the refusal. Keep the others for Q&A.

## Effect on the odds (subjective)
- **Baseline.** The jury put us at about 15–20% to win and 40–46% for a podium as planned, and about 22–25% to win with the umbrella-first change.
- **With the race working live,** I estimate an extra 3–5 points of win probability and about 5 points of podium probability, and a further 1–2 points with the knock.
- **If the pitch has to use recordings,** the gain is only about 1–2 points.
- **The deciding factor is unchanged:** the umbrella call-back real on the board, with a legible 3-beat demo (knock or problem → race → call-back).
