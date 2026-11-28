# HANDOVER: backup slides (max 5)

Backup slides only. Open one only when a question needs it. Each slide has a title, 3 bullets and one visual. The Mermaid blocks render in GitHub, VS Code or mermaid.live: export them as PNG/SVG for the deck.

## Slide 1 · How HANDOVER is built
- The board decides. The CM55 runs camera → U55 → binary presence → policy → door card, and the phone only *requests*.
- One transport: NDJSON over the KitProg3 UART (COM4, 115200 8N1). The relay binds a fresh 128-bit session per board start.
- The backend relays and never invents an ack. Fixture rooms are labelled `fixture`.

**Visual:** this architecture diagram.

```mermaid
flowchart LR
  WEBCAM["Our webcam via OBS<br/>exposure and white balance locked"] --> D2
  subgraph LAB ["Infineon Live Lab"]
    D2["Vision Simulation Display<br/>shows our webcam feed"]
    subgraph KIT ["PSOC Edge E84 Evaluation Kit"]
      CAM["USB camera 320x240"]
      subgraph M55 ["Cortex-M55 + Ethos-U55"]
        U55["U55: stock YOLACT<br/>person segmentation"]
        PRES["Presence adapter<br/>binary presence, frame_id, real-time TTL"]
        DESK["Desk-zone check<br/>person pixels excluded"]
        POL["Policy task<br/>the only authority"]
        CARD["Door card<br/>2.5D GPU, VGLite, 4.3in DSI"]
        CTRL["BTN1, BTN2, potentiometer, RGB LED"]
        SPK["Speaker<br/>TLV320DAC3100, I2S"]
        UART["UART NDJSON<br/>one writer, one reader"]
      end
      M33NS["Cortex-M33 NS<br/>stock startup"]
      M33S["Cortex-M33 S<br/>secure boot, untouched"]
    end
    BRIDGE["Lab PC: bridge<br/>COM4 to WebSocket, binds session nonce"]
  end
  D2 -. optical .-> CAM
  CAM --> U55
  U55 --> PRES
  U55 --> DESK
  PRES --> POL
  DESK --> POL
  CTRL --> POL
  POL --> CARD
  POL --> SPK
  POL --> UART
  UART <-->|KitProg3 USB-UART COM4| BRIDGE
  BRIDGE <-->|WebSocket| BACKEND["Backend<br/>FastAPI, SQLite, SSE, role tokens, fixtures"]
  BACKEND <-->|HTTP and SSE| PWA["PWA<br/>Borrower, Owner, Corridor, Staff, Judge drawer"]
```

## Slide 2 · What's real
- Every state frame carries `source` (how the observation reached the policy) and `scene` (what was in front of the camera).
- Success exists only as a board ack. The phone shows "Requesting…" until then.
- Any video we play is announced and labelled as a recorded hardware run.

**Visual:** the provenance table.

| What you saw | Status in our demo | Label |
|---|---|---|
| Board, USB camera, U55, policy, door card, BTN1/BTN2/potentiometer, speaker | Real hardware in Infineon's Live Lab | footer badge CAM+U55; Cam 1 / Cam 2 streams |
| Scene in front of the board camera | Our live webcam on Display 2, or a prepared clip through the same optical path | `scene`: `live_webcam` / `recorded_scene` / `na` |
| Observation path into the policy | Live optics is the default. The labelled fallbacks are on-board recorded input, injected observation and host simulator | `source`: `camera_live_optical` / `recorded_input_on_board` / `injected_observation` / `simulator` |
| Booking timers | Sped up for the demo. Sensor TTL and observation windows stay real-time | policy-clock badge on the card |
| Other rooms and all bookings | Backend fixtures (MRBS adapter not built) | `fixture` tag in the UI |
| Phones | PWA tabs on our laptop, or in the lab PC browser if the lab has no internet (disclosed) | tab names |
| Backup video | A run of the real board, recorded earlier | "RECORDED HARDWARE RUN" + timestamp |

## Slide 3 · Fair by construction
- A timer never frees or confiscates a room: an overdue loan goes to HANDOVER_CHECK, never to FREE.
- BTN1 beats the camera. It is accepted in every state, and only staff, the director or the holder's own checkout clears it.
- `unknown` is not empty: an offer needs at least 5 fresh inferences across at least 3 real seconds, plus no hold.

**Visual:** the main-path state diagram.

```mermaid
stateDiagram-v2
  [*] --> CHECKING : start, unbound
  CHECKING --> BOOKED_HELD : bind_session, sync_policy
  BOOKED_HELD --> OFFERED : grace over, lend_ok, fresh absence, no hold
  OFFERED --> BOOKED_HELD : BTN1 or a person
  OFFERED --> LENT : borrow, board ack
  LENT --> RETURN_NOTICE : owner_arrived, full notice
  LENT --> HANDOVER_CHECK : loan expires, no return
  RETURN_NOTICE --> HANDOVER_CHECK : notice expires, no return
  RETURN_NOTICE --> DESK_CHECK : borrower_left, fresh absence, zone changed
  RETURN_NOTICE --> OWNER_READY : borrower_left, fresh absence, zones clear
  HANDOVER_CHECK --> DESK_CHECK : completed return
  HANDOVER_CHECK --> OWNER_READY : resolve_handover owner_takes_over
  HANDOVER_CHECK --> LENT : resolve_handover borrower_extends
  DESK_CHECK --> OWNER_READY : resolved, or BTN1
  OWNER_READY --> FREE : booking ends, nobody present
  FREE --> ECO : idle
```

## Slide 4 · Privacy by design
- Our application exports no raw camera imagery; it processes frames locally.
- What leaves the board over UART: binary presence, desk-zone status, timers and diagnostics (`infer_ms`, `mask_pct`, `sensor_age_ms`).
- The door shows roles and pictograms, never names or images. There is no emotion recognition and no identification.

**Visual:** a two-column "stays on the board / leaves the board" table.

| Stays on the board | Leaves the board (UART state frames) |
|---|---|
| Camera frames and the U55 person mask | `presence`: none / person / unknown |
| Desk-zone baseline and diff | `desk`: zone + clear / changed / resolved |
| Policy state, the hold latch, timers | `state`, `rev`, `seq`, `lease`, `booking` |
| — | `infer_ms`, `mask_pct`, `sensor_age_ms`, `frame_id` (diagnostics) |

## Slide 5 · Measured, not promised
- Every number on this slide comes from our recorded hardware run. If a value is blank, we delete it rather than guess.
- Acceptance tests T1–T16 from CONTRACTS, run against the simulator and the board: the pass counts are below, and a count we don't have is deleted.
- Next steps (not built): an MRBS adapter, Wi-Fi, BLE, signed state frames, voice.

**Visual:** the measurement table. Fill it from the logs. Delete any row we can't fill.

| Quantity | Value | Source |
|---|---|---|
| `infer_ms` (U55 inference) | [[MEASURED: infer_ms]] | UART state frames, recorded run |
| Frame period, so `sensor_ttl_ms` = max(5000, 4 x period) | [[MEASURED: frame period]] | Slot 1 log |
| Last-out alert, from leaving the frame to the clip starting | [[MEASURED: alert latency]] | recorded run video + UART timestamps |
| ECO vs active rail delta (J25/J26) | [[MEASURED: rail delta, or delete row]] | Live Lab CSV |
| Acceptance tests T1–T16 | [[RESULT: sim pass count / board pass count]] | sim/ tests, hardware_checks/ |
