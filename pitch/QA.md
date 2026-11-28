# HANDOVER: the 20 hardest jury questions (v1.2)

The jury: Infineon engineers **[Infineon]**, an HCI professor **[HCI]**, a creativity juror **[Creativity]**.
Every answer is 2–4 sentences and true to `01_plan/BLUEPRINT.md` §0 and `01_plan/CONTRACTS.md` §12 (v1.2 rules win). **Default speaker:** Christo for [Infineon], the teammate for [HCI] and [Creativity]. Swap in rehearsal if needed.
**Nail these three first:** Q1 (security camera), Q3 (record or relay the chime) and Q5 (is this common already?). Each one turns the question into our point: the Sound Key checks the booker in without a face or a badge, the room lends instead of cancelling, and the desk check speaks at the door.

**Rules**
- If you don't know or haven't measured something, say "we haven't measured that". Never guess.
- Never claim a head count, object names, "encrypted" or "proof of identity" for the Sound Key, "no lost state", voice control, CO2 or heating savings, a product price, or a number we didn't measure.
- Answer for the image we actually ran (the gates in PITCH §0). As of Sat 03:20 nothing had run on the E84: say what is verified on the board only after Slot 1/2 says so.
- `[[MEASURED: ...]]` and `[[RESULT: ...]]` must be filled from our real runs before Sunday. If you can't fill one, delete its sentence.

### Q1 · [Creativity] Isn't this just a security camera with AI?
No: a security camera records people so that someone can watch them, and HANDOVER records no footage. Our project firmware exports no camera imagery over its message channel, and on the board the camera only answers two questions: is a person in the camera's desk zone, and did a desk zone change. Who the booker is comes from the Sound Key, an authenticated acoustic check-in from his own phone, never from a face. What the room produces is a decision (lend, hand back, check the desk), and a person's button press always outranks the camera.

### Q2 · [Infineon] How does the Sound Key work, and how secure is it?
It is authenticated, not encrypted: the booker's logged-in phone fetches a 2.44 s chime of 9 tones, sent twice, that carries a 20-bit one-time code (the first bits of HMAC-SHA256 over room, booking and 30-s window, with a room key only the campus server and the board share) plus a CRC-8. The door's PDM mic 1 hears it, a Goertzel decoder and an HMAC-SHA256 check in portable C on the Cortex-M55 (not the crypto accelerator) verify it, and the board accepts only the windows w−1 to w+1 (at most 90 s), each code once: a replay gets "already used" and an older code "code expired". Five failed tries in 60 s trigger a 60-s cooldown, and with 20 bits the odds of a lucky guess are about 3 in a million per try. Whether the decode and the HMAC check pass on our E84 is the Slot 2 test: [[RESULT: on-board key_ok, replay and expired in Slot 2]].

### Q3 · [Infineon] Can't someone just record the chime, or relay it?
A recording is worthless: each code works once and only for about a minute, so a replay gets "already used" and an old recording "code expired". A live relay is different: an accomplice standing at the door could play Leon's chime the moment he fetches it, and we say so openly. That's why we call it demo-grade access control; production would add shorter windows and a camera presence cross-check at the moment of the key.

### Q4 · [Infineon] What did we just see that was real, and what was simulated?
Every state frame carries a `source` label (`camera_live_optical`, `recorded_input_on_board`, `injected_observation` or `simulator`) and a `scene` label (`live_webcam`, `recorded_scene` or `na`), shown on the card footer and in the judge drawer, and an injected Sound Key code carries `source: injected_observation` in its key event, shown in the judge drawer. The policy clock is sped up and labelled, sensor and Sound Key windows stay real time, and the other rooms are labelled demo fixtures. As of Saturday 03:20 nothing had run on the E84 yet, so what you saw today is [[RESULT: live board, recorded hardware run or simulator, per the gates]], and any video we play is announced as a recorded hardware run. Our Plan B board, a XIAO ESP32-S3 Sense in the Velxio simulator, carries the same C rules with a camera heuristic instead of an NPU; it compiles on Velxio's toolchain but hasn't run yet.

### Q5 · [Creativity] Isn't this common already? Room sensors and booking panels exist.
Occupancy-aware booking exists: Logitech's room booking, Joan's door panels and Microsoft Teams Rooms use check-in or presence to auto-release no-show bookings, and Density and Butlr sell occupancy sensing and analytics. As far as we found, they release or report; none lends an unused booking and hands it back with a protected notice, checks the booker in with an acoustic one-time code, or calls the last person back to the desk at the door. Most of them run through a vendor cloud, while HANDOVER makes every room decision on one microcontroller-class chip at the door, and our backend only relays.

### Q6 · [Creativity] Why not just auto-cancel no-shows, like those systems do?
Auto-release punishes the booker who is ten minutes late and creates exactly the doorway argument a room should prevent. HANDOVER emails the booker first ("I'm on my way, +10 min" or "Cancel booking"), and only with no answer after the grace does the door turn purple and, if the booking allows it (`lend_ok`), lend the time instead of cancelling it. A loan never crosses the booking end, and the booker's arrival only shortens it, to at most five minutes of notice. A second phone trying to borrow the same room gets "already lent".

### Q7 · [Infineon] Why not RFID/NFC badges, radar or PIR?
The Live Lab's E84 kit has no radar and no NFC or RFID reader, and we can only reach it remotely, so nobody could tap a card on it anyway. The Sound Key uses what the board already has, its microphone and crypto, plus the phone every booker carries, so a door needs no extra reader. PIR sees motion and misses exactly the quiet student, while the person mask from the U55 also sees people sitting still. The sensors are replaceable: in a product, XENSIV radar or a badge reader could feed the same room rules.

### Q8 · [HCI] What about the quiet student who reads without moving?
We use person segmentation on the NPU, not motion, so sitting still doesn't make you invisible, and `unknown` never counts as empty. If the camera still misses someone, one press of BTN1 ("still here") is accepted in every state, withdraws any offer and blocks any release. No camera result or timer clears that hold: staff clear it, or it ends with the booking period, or after 60 minutes of fresh absence with no booking, which is logged. The phone has the same "Still here" button for anyone who can't reach the door.

### Q9 · [HCI] What if the borrower won't leave?
The booker's arrival starts a notice of up to five minutes on the door, so nobody is evicted on the spot and the booker never has to ask. If the notice runs out with someone still there, or the camera can't tell, the door turns amber (HANDOVER_CHECK, "please resolve") and the booking stays protected. A person then decides with `resolve_handover` (`owner_takes_over` or `borrower_extends`), logged as a human resolution, never as detected emptiness. No timer frees or confiscates a room.

### Q10 · [Infineon] What happens if the board resets, or you pull the plug?
It boots unbound in CHECKING (grey, never green) and refuses ordinary commands until our bridge binds a fresh 128-bit session nonce with the one-time `bind_session`; requests for the old session get `wrong_boot`, and pending ones are marked `failed:board_reset` and never resent. The backend then restores the last board-acked state it logged (claimed, loan, hold, notice, last key window), so the room recovers to the last confirmed state, and an old chime is still refused. The desk alert re-runs, and a change in the last second before the cut can be lost, which we say openly. This works end to end with our simulator; on the board it is [[RESULT: Power Cycle in Slot 2/3]].

### Q11 · [Infineon] Why UART and not Wi-Fi, and is that link secure?
We chose the one transport we could prove in a one-hour lab slot: the KitProg3 USB-UART (COM4, 115200 8N1) is already wired to the lab PC; the same NDJSON lines are designed to run over the kit's Wi-Fi as TCP, which we haven't built. That link is unauthenticated and physically local, so the trust boundary is the bridge host, and the session nonce gives freshness, not encryption. Production would add per-board MAC'd commands.

### Q12 · [Infineon] What does the NPU actually do, and how fast is it?
The Ethos-U55 runs Infineon's stock YOLACT person-segmentation model from the ml-aihub-deploy-vision example (v1.1.2), and the CM55 reduces the mask to "a person in the camera's desk zone, yes or no", with a frame ID and a real-time age. The same mask keeps people out of the desk-zone check, so the board compares desks, not people. We didn't train a model; the new part is what the board does with the mask. On our hardware run `infer_ms` was [[MEASURED: infer_ms from the Slot 2 UART log]], and the judge drawer shows it live.

### Q13 · [Infineon] How do you know presence is fresh and not a stale mask buffer?
Every observation carries a `frame_id` and a real monotonic age, and absence needs at least five valid frames spanning at least three real seconds. With no valid inference within `sensor_ttl_ms` (5 s by default, or four times the measured frame period if that is longer), presence becomes `unknown`, which never counts as empty and never turns the door green. The demo clock speeds up only booking timers; sensor windows stay real time. The mask hook is the first thing Slot 1 tests: [[RESULT: Slot 1 mask hook, or the fallback label we run]].

### Q14 · [HCI] How does it know it's an umbrella? What about keys or earbuds?
It doesn't know: it compares three desk zones with a baseline a person confirmed clean, skips the pixels the NPU marks as a person, and says only "Something changed on the window desk, please check" or "No change detected in checked zones". Small or low-contrast things like keys or earbuds may not change a zone enough, and a lighting change drops the baseline, after which the door only says "please take your belongings": that's a stated limitation. A desk flag becomes a found-property record only after a person confirms it, and under Austrian law items clearly important to the owner, like keys or documents, are reported regardless of value.

### Q15 · [Infineon] How does it scale to a campus, and what would it cost?
AAU's library rooms are already booked in MRBS, so a campus needs one door unit per room plus an MRBS adapter, which isn't built: today the bookings are labelled demo fixtures. Each board stays the authority for its own room and the backend never invents an ack, so adding rooms adds boards, not central logic. Our prototype is a €245 evaluation kit, not a product, and a production BOM is not yet estimated. The honest promise is better use of existing rooms, not fewer rooms.

### Q16 · [Infineon] What about energy?
We only quote what we measured. The ECO state runs a reduced duty cycle when the room is free and idle, and the Live Lab exports the J25 (3V3) and J26 (1V8) rails as CSV: [[MEASURED: ECO vs active rail delta from our CSV]]. A board-rail trace says nothing about heating, CO2 or building energy, so we make no such claim.

### Q17 · [HCI] Is it accessible, and won't a talking door annoy a quiet study area?
Every alert is redundant: colour plus border pattern plus DE/EN words on the card and the same words on the phone, and the phone offers "Still here", "Desk checked" and "I'm here without sound" for anyone who can't reach the buttons or play a chime; speaker clips and the RGB LED are designed but not built in our current firmware. BTN2 confirms the desk in CHECK DESK and otherwise reads the status aloud, if that Tier-2 feature is built. The clips are designed to be three seconds or shorter and to play only at transitions; a quiet mode isn't built, and in a silent zone the card and the phone carry every alert. Colour and pattern read across a corridor and the words at about two metres on the 4.3-inch panel; a product panel would be larger.

### Q18 · [HCI] A camera and check-ins in a study room: what about GDPR, the DSG, the AI Act and the works council?
An image of a person is personal data, so GDPR and the Austrian DSG apply even though our project firmware exports no camera imagery over its message channel; the stock Infineon example used in Slot 1 does show the camera image on the board's screen, and the Live Lab streams are Infineon's. Sound Key check-ins are linkable to a booker in the backend, so a deployment needs a data map and a DPIA first. There is no emotion recognition, no identification and no behaviour scoring, which keeps us clear of the AI Act's ban on emotion recognition in education (Art. 5(1)(f)). Where staff could be monitored, the works council has a say (ArbVG §96(1) Z3 and §96a), so the actual placement must be assessed.

### Q19 · [HCI] Could a link preview or a spam scanner release my room by accident?
No: opening a magic link (GET) only shows a confirmation page, and only the POST from its button acts. Each link is single-use, scoped to the booking's owner and expires at the booking end. There's at most one no-show and one left-early email per booking, and "Keep" keeps the room with no further left-early emails.

### Q20 · [Creativity] What would you build next, and did you test with users?
We haven't run a user study, since this is a weekend build, so our claims are about the design; the first of our next steps is a hallway test at the library with real students. After that, and none of it is built yet: an MRBS adapter, per-board MAC'd commands between the bridge and the board, a camera presence cross-check for the Sound Key, and a quiet mode.
