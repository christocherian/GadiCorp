# HANDOVER: the 20 hardest jury questions

The jury: Infineon engineers **[Infineon]**, an HCI professor **[HCI]**, a creativity juror **[Creativity]**.
Every answer is 2–4 sentences and true to `01_plan/PLAN.md` and `01_plan/CONTRACTS.md` (FROZEN v1.0.1). **Default speaker:** Christo for [Infineon] questions, the teammate for [HCI] and [Creativity]. Swap these in rehearsal if needed.
**Nail these three first:** Q1 (security camera), Q5 (is this common already?) and Q7 (why not RFID/NFC/radar?). They are the most likely openers, and each one turns the question into our point: the innovation is the fair handover protocol and the last-out prevention, decided on the board.

**Rules**
- If you don't know or haven't measured something, say "we haven't measured that". Never guess.
- Never claim a head count, object names, signed or attested events, voice control, CO2 or HVAC savings, a product price, or a number we didn't measure.
- Answer for the image we actually ran. If a Tier-1B feature (desk check, speaker, dial) was reverted, drop it from Q3. If Slot 1 forced a perception fallback, name its `source` label in Q3, Q12 and Q13.
- `[[MEASURED: ...]]` and `[[RESULT: ...]]` must be filled from our real runs before Sunday. If you can't fill one, delete its sentence.

### Q1 · [Creativity] Isn't this just a security camera with AI?
No. A security camera records footage for a person to watch; our application records no footage and exports no raw camera imagery. On the board, each frame is reduced to binary presence and a changed-or-unchanged flag for two or three desk zones, and only that state goes out over UART. It never identifies, tracks or counts anyone, the door shows pictograms instead of images, and what it produces is a decision (lend, refuse, hand back, check the desk) in which a person's button press always outranks the camera.

### Q2 · [HCI] A camera in a study room: what about GDPR and the Austrian DSG?
An image of a person is personal data, so GDPR and the Austrian DSG apply even if only one bit leaves the device. We built for data minimisation: our application exports no raw camera imagery, it processes frames locally, the board reduces each frame to binary presence and desk-zone status, and the door shows pictograms, never an image or a name. A real deployment would still need a data-protection impact assessment, visible signage, the university's data-protection officer and, where staff are affected, the works council (ArbVG §96).

### Q3 · [Infineon] What did we just see that was real, and what was simulated?
Real: the board in Infineon's Live Lab, its USB camera filming our webcam feed on the Vision Simulation Display, the U55 inference, the on-board policy, the door card on Cam 2, BTN1, BTN2, the potentiometer and the speaker you heard through the lab microphone. Labelled and not real: the sped-up policy clock (sensor timing stays real-time), plus the other rooms and the bookings, which are backend fixtures marked "fixture". Every state frame carries a `source` label (`camera_live_optical`, `recorded_input_on_board`, `injected_observation` or `simulator`) and a `scene` label (`live_webcam` or `recorded_scene`), shown in the door footer and the judge drawer, and any video we play is announced and labelled as a recorded hardware run.

### Q4 · [HCI] Your webcam video went to Infineon's lab. Isn't that exporting imagery?
For this demo, yes: our webcam feed travels through the Live Lab's own media relay to Display 2, because the board is remote, and only our consenting team is on camera. That is the lab's path, not our application's. In a real room the camera sits on the board, and our application exports no raw camera imagery: what leaves over UART are state frames with binary presence, desk-zone status and timing diagnostics.

### Q5 · [Creativity] Isn't this common already? Room sensors and booking panels exist.
Occupancy-aware booking exists: Logitech's room booking, Joan's door panels and Microsoft Teams Rooms use check-in or presence to auto-release no-show bookings, and Density and Butlr sell occupancy sensing and analytics. As far as we found, they release or report; none lends an unused booking under the owner's opt-in, hands it back with a protected notice, or calls the last person back at the door before something is left behind. Most of them run through a vendor cloud, while HANDOVER makes every room decision on one microcontroller-class chip at the door, and our backend only relays. The organiser's example dashboard shows a ghost booking and a lost-item marker; we resolve the first and try to prevent the second.

### Q6 · [Creativity] Why not just auto-cancel no-shows, like those systems do?
Auto-release punishes the owner who is sixteen minutes late and creates exactly the doorway argument a room should prevent. Lending is opt-in by the owner (`lend_ok`) and reversible. The borrower sees "interruptible · 5-min return notice" before committing, and the booking stays protected the whole time. Minutes get reclaimed without anyone losing a booking.

### Q7 · [Infineon] Why not RFID/NFC badges, radar or PIR?
The Live Lab's E84 Evaluation Kit has no radar and no NFC or RFID reader, and we can only reach it remotely, so nobody can tap a card on it or plug a sensor into its headers. A badge tap would also only prove that someone checked in, not that the room is empty now or that a desk still holds something, and PIR sees motion, so it misses exactly the quiet student. The camera does both jobs on one chip, without exporting any image: binary presence from the U55 person mask, and the desk-zone check on the CM55. The sensor is replaceable, though: our innovation is the fair handover protocol and the last-out prevention, and in a real door unit a radar or a badge reader could feed the same policy.

### Q8 · [HCI] What about the quiet student who reads without moving?
We use person segmentation on the NPU, not motion, so sitting still doesn't make you invisible. If the camera still misses someone, or someone covers it, one press of BTN1 ("still here") is accepted in every state regardless of the sensor and withdraws any offer. No camera result, silence or timer clears that hold: an unleased hold is cleared only by staff or the director, and a hold during a loan also by the borrower's own checkout. And `unknown` never counts as empty: an offer needs a complete window of at least five fresh inferences over at least three real seconds.

### Q9 · [HCI] What if the owner arrives early, or the borrower won't leave?
If the owner arrives before anyone has borrowed, their presence simply withdraws the offer. During a loan, the owner's "I'm here" always starts the full return notice, even while the borrower is sitting there, so nobody is evicted on the spot. If the notice or the loan runs out without a completed return, the room goes to HANDOVER_CHECK ("KLÄREN · PLEASE RESOLVE") and the booking stays protected. It leaves that state only through a completed return or an authorised `resolve_handover` (`owner_takes_over` or `borrower_extends`), which is logged as a human resolution, never as detected emptiness, and no timer frees or confiscates the room.

### Q10 · [Infineon] What happens if the board resets in the middle of a loan?
After a reset the board comes up unbound in CHECKING (grey, never green) and rejects every ordinary command until our lab relay binds a fresh 128-bit session nonce with the one-time `bind_session`. The relay drops its queue, and the backend marks every pending request `failed:board_reset` and never resends it. Anything still addressed to the old session gets `wrong_boot`; these are acceptance tests T1, T8 and T16 [[RESULT: T1/T8/T16 on sim and board]]. In v1 the lease is not persisted across a reset, so the director re-syncs the booking: the owner's booking is intact, a borrower who is still there shows as in use, and restoring the lease is a next step.

### Q11 · [Infineon] Why UART and not Wi-Fi?
We chose one transport we could prove in a one-hour lab slot: the KitProg3 USB-UART (COM4, 115200 8N1) is already wired to the lab PC, and the Cortex-M55 that runs vision already owns that debug UART. In the Infineon examples we build on, the Wi-Fi stack lives on the CM33 side, so adding it to the vision image means a cross-core port, and that's not where we wanted our risk this weekend. The protocol is plain NDJSON and transport-agnostic: the same lines can run over the kit's Wi-Fi as TCP, which is our documented single switch and the obvious step for a real door.

### Q12 · [Infineon] What does the NPU actually do, and how fast is it?
The Ethos-U55 runs Infineon's stock YOLACT person-segmentation model from the ml-aihub-deploy-vision example (v1.1.2). The CM55 reads the resulting person mask, reduces it to binary presence with a frame ID and a real-time age, and uses the same mask to exclude people from the desk-zone check. We didn't train a model: the new part is what the board does with the mask. On our recorded hardware run `infer_ms` was [[MEASURED: infer_ms]], and the judge drawer shows it live.

### Q13 · [Infineon] How do you know presence is fresh and not a stale mask buffer?
Every observation carries a `frame_id` and a real monotonic age. If no valid completed inference arrives within `sensor_ttl_ms` (5 s by default, or four times the measured frame period if that is longer), presence becomes `unknown`, which never counts as empty. The demo clock speeds up only booking timers: sensor TTL, observation windows and retransmits stay real-time. The mask hook was the first thing we tested on the real board (person, empty, person, empty, with our door card drawing): [[RESULT: S1.2/S1.3 outcome, or which fallback label we run]].

### Q14 · [HCI] How does it know it's an umbrella? What about keys or earbuds?
It doesn't know: HANDOVER never names objects. It compares two or three desk zones with a baseline that a person confirmed clean, skips pixels the NPU marks as person, debounces over two frames, and says only "Please check the window desk" or "No change detected in checked zones". Small or low-contrast things like keys or earbuds may not change a zone enough, an item already there at baseline isn't reported, and a lighting change can cause a false call-back that one button press resolves. That's a stated limitation, and it's why the phone's leave checklist stays as a backstop.

### Q15 · [Infineon] How does it scale to a campus, and what would it cost?
AAU's library rooms are already booked in MRBS, so a campus deployment is one door unit per room plus an adapter for each room's MRBS booking and the owner's lend opt-in; today the bookings are labelled fixtures and the adapter isn't built. Each board stays the authority for its own room and the backend never invents an ack, so adding rooms adds boards, not central logic. On cost, we won't derive a product price from a dev-kit price: the E84 Evaluation Kit is our prototype platform, not a bill of materials. A product would be a door panel built around the PSOC Edge MCU with a small camera, display and speaker, which we'd cost properly with Infineon before promising a number.

### Q16 · [Infineon] What about energy?
We only quote what we measured. The ECO state runs a reduced duty cycle when the room is free and idle, and the Live Lab exports the J25 (3V3) and J26 (1V8) rails as CSV: [[MEASURED: ECO vs active rail delta from our CSV]]. A board-rail trace says nothing about heating, CO2 or building energy, so we make no such claim.

### Q17 · [HCI] Is it accessible?
Every alert is redundant: speech in German and English, the LED, text on the card and the phone. States differ by border pattern, not only by colour. BTN2 reads the status aloud, and the phone app needs no install, has screen-reader labels and touch targets of at least 48 px, and the corridor view filters for step-free rooms. We haven't tested with disabled users yet, and that would be the first study we run.

### Q18 · [HCI] Where does this sit under the EU AI Act?
HANDOVER does no emotion recognition, no identification and no behaviour or attention scoring: the model's output is reduced on the board to binary presence, and the desk zones to changed or unchanged. That keeps us clear of Art. 5(1)(f), which bans emotion recognition in workplaces and education. We haven't done a formal AI Act classification, and a deployment would do that with the university.

### Q19 · [Creativity] What would you build next?
These are next steps only, and none of them is built: an MRBS adapter and persisted leases, Wi-Fi instead of the lab relay, BLE so a phone at the door can say "on my way" or "I'm leaving", signed state frames using the chip's PSA crypto so the backend can verify them end to end, and German and English voice requests. Before any of that, we'd run a hallway test at the library with real students.

### Q20 · [HCI] Won't a talking door annoy a quiet study area, and did you test with users?
The clips are three seconds or shorter and play only at transitions (a loan, a return notice, the last-out check), never continuously. In a silent zone the same alert works with LED, card and phone alone, which is also our fallback if audio fails, but a quiet-mode setting isn't built yet. We haven't run a user study, because this is a weekend build, so our claims are about the design, not measured satisfaction.
