# HANDOVER: backup slides (max 5, v1.2)

Backup slides only. Open one only when a question needs it. Each slide has a title, 3 bullets and one visual. The Mermaid blocks render in GitHub, VS Code or mermaid.live; export them as PNG/SVG for the deck.

## Slide 1 · How HANDOVER is built
- The board decides: the camera feeds the U55 person mask and the desk diff, PDM mic 1 feeds the Sound Key decoder and the HMAC check, and one policy task drives the door card; speaker clips stay events until the audio-out driver exists. Phones and the server can only ask.
- One transport: NDJSON over the KitProg3 UART (COM4, 115200 8N1). The bridge binds a fresh 128-bit session nonce at every board start; the link is local and unauthenticated, so the bridge host is the trust boundary.
- The backend relays and never invents an ack. It serves the chime to the booker's account only, sends the no-show and left-early emails to the demo inbox, and restores the last board-acked state after a reset.

**Visual:** this architecture diagram.

```mermaid
flowchart LR
  WEBCAM["Our webcam via OBS<br/>exposure and white balance locked"] --> D2
  PHONE["Booker phone<br/>plays the 2.44 s chime"] -. acoustic .-> LABSPK
  subgraph LAB ["Infineon Live Lab"]
    D2["Vision Simulation Display<br/>shows our webcam feed"]
    LABSPK["Lab speaker next to the kit"]
    subgraph KIT ["PSOC Edge E84 Evaluation Kit"]
      CAM["USB camera"]
      MIC["PDM mic 1"]
      subgraph M55 ["Cortex-M55 + Ethos-U55"]
        U55["U55: stock YOLACT<br/>person segmentation"]
        PRES["Presence adapter<br/>person in the desk zone, real-time TTL"]
        DESK["Desk-zone diff in C<br/>person pixels excluded"]
        SKD["Sound Key decoder<br/>Goertzel in C"]
        HMAC["HMAC-SHA256 in portable C<br/>windows w-1 to w+1, single use"]
        POL["Policy task<br/>the only authority"]
        CARD["Door card<br/>CPU-drawn, 4.3in DSI"]
        SPK["Speaker clips DE and EN<br/>events only, playback not built"]
        CTRL["BTN1 still here<br/>BTN2 desk checked in CHECK DESK, else status"]
        UART["UART NDJSON<br/>one writer, one reader"]
      end
      M33["Cortex-M33<br/>secure boot, untouched"]
    end
    BRIDGE["Lab PC: bridge<br/>COM4 to WebSocket, binds the session nonce"]
  end
  D2 -. optical .-> CAM
  LABSPK -. acoustic .-> MIC
  CAM --> U55
  U55 --> PRES
  U55 --> DESK
  MIC --> SKD
  SKD --> HMAC
  PRES --> POL
  DESK --> POL
  HMAC --> POL
  CTRL --> POL
  POL --> CARD
  POL --> SPK
  POL --> UART
  UART <-->|KitProg3 USB-UART COM4| BRIDGE
  BRIDGE <-->|WebSocket| BACKEND["Backend<br/>FastAPI, bookings, chime WAV, emails, restore"]
  BACKEND <-->|HTTP and SSE| PWA["PWA<br/>Booker, Borrower, Demo inbox, Staff, judge drawer"]
  PWA -. the same phone .-> PHONE
```

## Slide 2 · The Sound Key
- Identity comes from the booking account: only the logged-in booker's phone can fetch the chime. Proximity comes from the board: a valid, current, unused code was heard by the door's microphone.
- 2.44 s of tones carry a 20-bit HMAC-SHA256 code for a 30-s window. The board accepts w−1 to w+1 (at most 90 s), each code once, and 5 failed tries in 60 s give a 60-s cooldown.
- An authenticated acoustic check-in, not encryption, and demo-grade: a live accomplice at the door could relay the sound. Production adds short windows plus a camera presence cross-check.

**Visual:** the check-in as a sequence diagram (CONTRACTS §11.4 and §12.2).

```mermaid
sequenceDiagram
  participant P as Booker phone
  participant B as Campus backend
  participant D as Door board
  P->>B: I'm here, as the logged-in booker
  B-->>P: chime WAV, 2.44 s, code for this 30 s window
  P->>D: plays the chime, PDM mic 1 hears it
  D->>D: decode, CRC, HMAC for w-1 to w+1, replay set
  alt valid, current, unused
    D->>B: key_ok, RETURN_NOTICE, notice up to 5 min
    B-->>P: Verified, the room asked them to wrap up
  else the same code again
    D->>B: key_bad replay, door says ALREADY USED
  else a code from w-2 or w-3
    D->>B: key_bad expired, door says CODE EXPIRED
  end
```

## Slide 3 · Fair by construction
- Lend, don't cancel: no lending during grace, a loan never crosses the booking end, and the booker's arrival only shortens it, to at most 5 minutes (R2, R4, R5).
- A timer never frees or confiscates a room: an unclear hand-back goes to HANDOVER_CHECK (amber), and BTN1 "still here" beats the camera in every state.
- Green only with a fresh absence and a clear desk (R10). `unknown` is never empty, so no fresh data means grey, never green.

**Visual:** the demo path as a state diagram (CONTRACTS §12.5; reference implementation `sim/policy.py`).

```mermaid
stateDiagram-v2
  [*] --> CHECKING : boot, unbound
  CHECKING --> BOOKED_HELD : bind_session, sync_policy, booking started
  BOOKED_HELD --> OFFERED : grace over, nobody for vacancy_s, lend_ok
  OFFERED --> LENT : borrow, board ack
  LENT --> RETURN_NOTICE : key_ok or owner_arrived, notice up to 5 min
  LENT --> HANDOVER_CHECK : loan ends, someone still there
  RETURN_NOTICE --> HANDOVER_CHECK : notice ends, someone there or unknown
  RETURN_NOTICE --> DESK_CHECK : borrower_left, fresh absence, desk zone changed
  RETURN_NOTICE --> OWNER_READY : borrower_left, fresh absence, desk clear
  HANDOVER_CHECK --> OWNER_READY : resolve_handover owner_takes_over
  DESK_CHECK --> OWNER_READY : clear diff, or BTN2 desk checked
  OWNER_READY --> FREE : release, fresh absence, desk clear
  FREE --> ECO : idle
```

## Slide 4 · What's real
- Every state frame carries `source` (how the observation reached the policy) and `scene` (what was in front of the camera). Injected observations and injected Sound Key codes are labelled as injected.
- Success exists only as a board ack: the phone shows "Requesting…" until then, and any video we play is announced as a recorded hardware run.
- Our project firmware exports no camera imagery over its message channel. The stock example used in Slot 1 shows the camera image on the board's screen, and the Live Lab streams are Infineon's.

**Visual:** the provenance table.

| What you saw | Status in our demo | Label |
|---|---|---|
| Board, camera, U55, mic, policy, door card, BTN1/BTN2 (speaker playback not built) | Real hardware in Infineon's Live Lab once the gates pass; nothing had run on the E84 by Sat 03:20: [[RESULT: Slot 1/2 outcome]] | footer badge; Cam 1 / Cam 2 streams |
| Scene in front of the board camera | our live webcam on Display 2, or our recorded desk clip through the same optical path | `scene`: `live_webcam` / `recorded_scene` / `na` |
| Observation path into the policy | live optics by default; the labelled fallbacks are on-board recorded input, injected observation and the host simulator | `source`: `camera_live_optical` / `recorded_input_on_board` / `injected_observation` / `simulator`; badge INJECTED OBS (web) / INJ (card) |
| Sound Key | the phone's chime through the lab speaker to PDM mic 1; fallbacks: an injected code or the tap "I'm here without sound" | key result on the card; `source: injected_observation` on the key event (judge drawer) |
| Booking timers | ×1 in beats 1 and 2, ×20 in beat 3; sensor and Sound Key windows stay real time | footer ×1 / ×20 |
| Other rooms and all bookings | labelled demo fixtures (no MRBS adapter yet) | `fixture` tag in the UI |
| Emails | the demo inbox only; no real email is sent | Demo inbox tab |
| Plan B board | a XIAO ESP32-S3 Sense in Velxio with the same C rules, a camera heuristic instead of the NPU, no speaker; compiled on Velxio's cloud toolchain (0 errors), not yet run | LIVE CAM HEURISTIC badge |
| Backup video | a run of the real board recorded earlier, only if Slot 2 produced one | "RECORDED HARDWARE RUN" + time + build ID |

## Slide 5 · Measured, not promised
- Every board number on this slide comes from our recorded hardware run. If a value is blank, we delete the row rather than guess.
- Simulator results are labelled as simulator results: they show the rules, not the board.
- Not built: an MRBS adapter, per-board MAC'd commands, a camera cross-check for the Sound Key, a quiet mode.

**Visual:** the measurement table. Fill it from the logs. Delete any board row we can't fill.

| Quantity | Value | Source |
|---|---|---|
| `infer_ms` (U55 inference) | [[MEASURED: infer_ms]] | UART state frames, recorded run |
| Frame period, so `sensor_ttl_ms` = max(5000, 4 × period) | [[MEASURED: frame period]] | Slot 1 log |
| Last-out alert, from leaving the frame to the clip starting | [[MEASURED: alert latency]] | recorded run video + UART timestamps |
| Sound Key, from the tap to `key_ok` over the Live Lab audio path | [[MEASURED: key latency]] | Slot 2 recording + UART log |
| Sound Key on the board: ok / replay / expired | [[RESULT: Slot 2 on-board key results]] | Slot 2 log |
| Power Cycle to the restored colour | [[MEASURED: restore time, or delete row]] | Slot 2/3 recording |
| ECO vs active rail delta (J25/J26) | [[MEASURED: rail delta, or delete row]] | Live Lab CSV |
| Simulator only: `pytest` sim / soundkey / backend, and the 26-step end to end | 94 / 71 / 159 passed; 26/26 steps on the Python and the C core (Sat 05:19–05:28) | MORNING_REPORT.md, laptop runs |
