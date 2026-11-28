# HANDOVER v1.1: AMENDMENT (owner: Claude · approved by Christo Fri 21:20 · pending a quick review by Codex + Antigravity)
v1.0 (frozen by all 3 AIs) stays the base. v1.1 **adds** 3 things requested by Christo + his teammate, and re-orders the build tiers. Contract additions: `CONTRACTS.md` §11.

## Why
Christo's own pain point: *"I booked 14–15, I arrive, someone is already inside, I have to ask them to leave, and I'm late."* v1.0 solved ghost bookings and lost items, but it had **no proof that the person at the door is the real booker** and **no way for the room to handle the squatter conversation**. The teammate added the booker-facing flows (email confirmations) and a simpler colour scheme.

## A. SOUND KEY: an encrypted phone-to-door key (the headline innovation)
- The booker taps **"I'm here"** on their phone, and the phone plays a **~1-second chime** (a pleasant melody, 8 tones between 1.0 and 2.7 kHz).
- The chime carries a **one-time code**: `HMAC-SHA256(room_key, booking_id ‖ 30-s time window)`, truncated, plus a CRC.
- **The board's microphones hear it. The CM55 decodes it on-chip** (a Goertzel filter bank, Helium) **and verifies the HMAC** (the PSA Crypto / MXCrypto hardware accelerator if available, a portable SHA-256 otherwise).
- Codes expire after 30 s (±1 window accepted), and each code is accepted **once**, so a recorded chime is useless.
- **Effect:**
  - **empty room** → "Welcome", the booking is **claimed** (red);
  - **someone inside** (a borrower or a squatter) → the board speaks: *"The booking holder for 14:00 has arrived. Please wrap up within 5 minutes. Thank you!"*, then the countdown (the RETURN_NOTICE flow). **The booker never has to confront anyone.**
- **Identity without face recognition:** there are no biometrics, only possession of the booker's phone + physical presence at the door.
- **Demo path:** the phone plays the chime near our laptop mic → Live Lab browser audio → lab speaker → the board's mics. This is the same path Infineon uses for its own voice demo.
- **Slot-1 GO/NO-GO:**
  - Play the test chime 10× through the Live Lab audio path and record the board-side PCM (or the lab-mic return).
  - **GO** if the host decoder gets ≥ 9/10.
  - **NO-GO:** the fallback is the existing phone tap "I'm here" (`owner_arrived` via the owner token, labelled "no presence proof"), and Sound Key is shown decoding live on the host + in any recorded board run.

## B. Teammate's spec: the colour scheme + email confirmations
**Door colours (+ border pattern + word, never colour alone):**
| Colour | Meaning | From states |
|---|---|---|
| 🟢 **GREEN "FREI · FREE"** | free, bookable/borrowable | FREE (no booking soon) |
| 🟡 **YELLOW "BALD BELEGT · STARTING SOON"** | a booking starts within 15 min, **or** it has started but the booker hasn't arrived yet (grace) | FREE + next booking soon; BOOKED_HELD without the booker or a person |
| 🔴 **RED "BELEGT · OCCUPIED"** | in use: the booker keyed in, a person present, or lent | BOOKED_HELD (claimed or person), IN_USE, LENT, RETURN_NOTICE (+ countdown) |
| 🟣 **PURPLE "NICHT ABGEHOLT · UNCLAIMED"** | booked, but the booker didn't show (or left early) and the room is empty → **lendable** | OFFERED |
| overlays | coral pulse "TISCH PRÜFEN · CHECK DESK"; amber stripes "KLÄREN · PLEASE RESOLVE"; grey "PRÜFE · CHECKING" | DESK_CHECK, HANDOVER_CHECK, CHECKING |

**Email (backend; a demo inbox in the web app, plus optional real SMTP only with Christo's own credentials in `.env`):**
- **Scenario 2, no-show:**
  - When the booking starts and nobody keys in or is present, the board emits `evt no_show_suspected` → the email *"Nobody has checked in to Z.2.11b (14:00–15:00). [I'm on my way, +10 min] [Cancel booking]"*.
  - Cancel → `release` → **GREEN** (bookable). On my way → `owner_on_way` (grace extended once).
  - No answer by the grace end → **PURPLE** (unclaimed → lendable, v1.0's "lend, don't cancel").
- **Scenario 3, left early:**
  - The booker had keyed in or been present, then the room is empty for `early_leave_s` while the booking runs → `evt early_leave_suspected`.
  - The **desk check runs at that moment** (umbrella call-back), and then the email *"You left Z.2.11b at 14:40. Release the remaining 20 min? [Release] [Keep]"*.
  - Release → GREEN. No answer → PURPLE after the grace.
- **Scenario 1, showed up:** Sound Key, or a person detected at the start → **RED**, and no email.

## C. Easter egg (Tier 2, only after the core + Sound Key are recorded on the board): "Pull the plug"
- A hardware **watchdog** (WDT) + the Live Lab's real **remote Power Cycle** button.
- Mid-demo, or in Q&A: *"I'm cutting the power to the board in Infineon's lab right now."* The board reboots → boots in safe CHECKING → the bridge re-binds with a fresh encrypted session → **the backend restores the booking + active loan** (`sync_policy.restore`, allowed only right after a boot) → the door shows the right colour again within seconds, and nobody loses their room.
- It proves *stable*: no hang, no stale command survives (Codex's protocol), and no lost state.
- **Cost:** WDT ~1 h (Codex), restore ~1.5 h (Claude backend + sim), and 2 min of board time to test.

## Updated build tiers (the order matters)
1. **Tier 1 (core, frozen first as `core.hex`):** camera/NPU binary presence, the policy, the door card **with the new colours**, BTN1, UART, **the umbrella desk-check with auto-resolve (v1.0.2) + the speaker clips** (both now core, as all judges demanded).
2. **Tier 1B:** **Sound Key** (PDM mic capture + decode + HMAC on CM55; Slot-1 gate) · **email flows** (host only, zero board risk) · the pot dial.
3. **Tier 2:** the "Pull the plug" easter egg · BTN2 spoken status · the eco power beat.
4. **Not built:** radar (not on this board; pitch: "production uses XENSIV radar"), BLE, LVGL, voice commands, knock.

## Demo (3 min, 3 beats + egg)
1. **"Someone's in my room."**
   - 14:00. The door is 🔴 occupied by a borrower (it was 🟣 unclaimed and lent earlier).
   - The booker Leon taps "I'm here" → **chime** → the board verifies → it speaks the polite hand-back → countdown.
   - A replayed old chime → **"code expired"**.
2. **"The umbrella."** The occupant leaves → *"Moment! Please check the window desk!"* → they come back → "No change detected" → 🔴 claimed by Leon.
3. **"Left early."** Leon leaves at 14:40 → the desk check is clear → the email in the demo inbox: *"Release the remaining 20 min?"* → [Release] → 🟢 **FREE**.
4. **Egg (if built):** Power Cycle → back in seconds, booking intact.
- **Say out loud:** "on-device AI on the Ethos-U55 NPU", "the decode + crypto check run on the board", "no images leave the board".
