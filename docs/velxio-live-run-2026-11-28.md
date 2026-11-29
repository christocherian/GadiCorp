# Velxio live run: Sat 28 Nov 2026, 10:48–11:30 CET (operator: Claude; Velxio sign-in: Christo)

The first time the HANDOVER board code ran on a board target outside the laptop. The target is the **Seeed XIAO ESP32-S3 Sense in the Velxio simulator** (`esp32_velxio/`). It is not the PSOC Edge E84, and it has no NPU.

## Why Velxio and not the E84
- At 10:45 the Live Lab said "Board is already reserved by other user".
- Christo's account showed "No slots reserved currently", so the 10:00 slot was gone.
- Sat 28 Nov was fully booked. Sun 29 Nov was booked until 09:30.
- The submission deadline is **Sun 29 Nov 10:00**, so the E84 can't be used before it.

## Setup
| Part | What ran |
|---|---|
| Board | Velxio editor (Christo's free account), `handover_xiao_velxio.zip` from `make_velxio_bundle.py --topic-prefix <fresh private prefix>`. Velxio's cloud compile: **successful** (10:53–10:55); a later re-run used Velxio's build cache ("identical") |
| Link | public MQTT broker `broker.hivemq.com:1883`, demo data only, prefix not written down anywhere |
| Laptop | `uvicorn backend.app:app` (127.0.0.1:8000, `SOUNDKEY_DEV=1`) + `bridge/serial_bridge.py --mqtt … --allow-public-broker --backend ws://127.0.0.1:8000/ws/bridge` (bridge 1.2.1, CONTRACTS v1.2) |
| Camera | the laptop has **no webcam** ("Webcam error: No camera detected"). The synthetic scenes `demo_images/empty.png`, `person.png` and `umbrella.png` went in as a stand-in camera inside the Velxio tab. The board's camera driver and vision heuristic processed every frame. Now `esp32_velxio/tools/velxio_page_helpers.js` |
| Mic | the chime WAV (`GET /api/soundkey/Z.2.11b/chime.wav`, owner token) was fed digitally into Velxio's PDM pump (no air path). Also in the helper |
| Steps | driven through the backend's HTTP API (the same calls the web app makes); results read back from `GET /api/rooms/Z.2.11b` and the bridge log |

## Boot, as the board printed it (serial monitor)
`# mic: PDM RX CLK 42 DATA 41 16 kHz mono -> ok` · `# camera: init GRAYSCALE QQVGA -> ok` · `# wifi: joining Velxio-GUEST` · `# wifi: connected, IP 10.13.37.42` · `# mqtt: connected, subscribe <P>/down ok` · then `evt boot` unbound → the bridge sent one `bind_session` → `ack id 1 accepted` → `evt bound` (10:57:50–10:57:52). State frames arrived at **0.98 per second** (120 frames in 122.6 s). Velxio's guest clock ran at **0.991 × real time**.

## Run 1: the whole story (11:00–11:09)
| Time | Step | Board result (from the backend / bridge log) |
|---|---|---|
| 11:00:01 | camera stand-in on, empty room | `calibrated:true, frames 28, fps 3.8, valid:true, mask_pct 0.0` → FREE green |
| 11:00:59 | scene person | `presence=person, mask_pct 9.0` → IN_USE red (0.6 s) |
| 11:01:09 | scene empty | `presence=none` → FREE green (3.1 s: the absence rule needs ≥ 5 frames over ≥ 3 s) |
| 11:01:10 | director: scenario hero | BOOKED_HELD yellow, booking 7 (14:00–15:00), ×20 |
| 11:01:21 | capture_baseline (confirmed clean) | acked; desk `clear` |
| 11:01:49 | wait (no-show, ×20) | OFFERED purple |
| 11:01:57 | borrow `s-mira`, 20 min | acked → LENT red, lease |
| 11:02:07 | scene person | LENT + `presence=person` |
| 11:02:50 | clock ×1 | (a float `1.0` is refused with 400; the integer `1` works, as the web app sends it) |
| 11:03:20–11:06 | chime through Velxio's own mic path | **0 key events**: see finding 2 |
| 11:07:43 | **fallback:** director `inject_key current` (labelled `demo:inject_key`; the board still runs its HMAC check) | `key_ok` (source `injected_observation`) → `claimed` → `return_notice` → RETURN_NOTICE, 300 s |
| 11:07:47 | `inject_key replay` | `key_bad replay` |
| 11:07:57 | borrower_left | acked |
| 11:08:03 | scene umbrella | `desk_changed` → **DESK_CHECK coral, zone window** (door card "TISCH PRUEFEN / CHECK DESK, Fensterplatz") |
| 11:08:15 | scene person (~5 s), then empty | `desk_resolved` **`by:"diff"`** → `owner_ready` → OWNER_READY red, claimed |
| 11:08:29 | clock ×20, room empty | `early_leave_suspected` after ~30 s (no auto-release) |
| 11:09:02 | owner release | acked → **FREE green** |

## Run 2: Sound Key through the board's own decoder (11:14–11:28)
- **11:13–11:17**, on the page that still had my earlier hand-made audio shims: at 11:13:56, before the Run 2 reset, one frame came back `invalid` (a chime of the already released booking). From 11:15 on the board mostly reported `crc` (4×). One frame was fully decoded and checked at 11:16:16: `expired`, because that chime was about 50 s old.
- **11:24**, page reloaded = a power cut for the simulated board. The new boot was bound at 11:24:20. The backend **restored the last confirmed state**: LENT, booking 7, the loan. The desk reference came back `no_baseline`, with the `desk_baseline_lost` notice, as CONTRACTS asks.
- **11:27**, fresh page with `velxio_page_helpers.js` and one fresh chime fed 8 times:
  - 11:27:15 **`key_ok`** (booking 7, not injected), then `claimed by:"sound_key"`, then `return_notice notice_for:"loan"`, so RETURN_NOTICE;
  - 11:27:18 to 11:27:47: 5 × **`key_bad replay`**;
  - 11:27:49: `key_bad cooldown` (the board's rate limit).

  So 8 feeds gave 7 board results. The `key_ok` and the 5 `replay` were decoded and HMAC-checked on the board. The `cooldown` is the rate limit answering without a check. One feed gave no result.
  The `key_ok` carries `source:"camera_live_optical"`; Run 1's injected one carries `injected_observation`. Both runs show `claimed by:"sound_key"`, so `source` is what tells them apart.

## Findings
1. **No webcam on the laptop.** Velxio's Camera button needs one. The helper offers a stand-in camera that shows the demo scenes. Say "synthetic demo scenes fed into the simulated camera".
2. **Velxio mic pump bug.** The emulated PDM pulls `guestMicHz = 64000` samples per second (measured: 61,554 calls/s). It calls Velxio's 16 kHz browser ring buffer without the rate argument, so a real microphone reaches the board 4× too fast with about 75 % gaps. Velxio's own mic path therefore gives 0 decodes. The helper writes the WAV straight into the pump, one 16 kHz sample per call, and that decodes reliably. This would be worth reporting to Velxio; not done (it would be an outside post).
3. **Wrong labels, fixed.** The web app called the Velxio board "ECHTES BOARD / REAL BOARD" (door, corridor tile and corridor text), and the header said "PSOC™ Edge E84".
   - One board-kind rule now drives all of them: `mqtt` = VELXIO-SIM, `tcp` / source `simulator` = HOST-SIM, `serial` / `tcp-listen` = REAL BOARD, unknown = a neutral BOARD, MOCK = MOCK.
   - The page takes the link mode from the bridge's own message, so it no longer waits for the next 15 s rooms poll.
   - The camera badge said `LIVE CAM HEURISTIC` while synthetic scenes were fed. A new director button **Szene: Aufnahme / Scene: recorded** sends `set_source_mode camera_live_optical / recorded_scene`. Checked live (11:4x): the badge reads `REC SCENE HEURISTIC`, frames keep flowing, and presence keeps updating. Press it after every board boot, because the board starts with `scene: na`.
   - Web `?v=1.2.6`; `check_web.mjs` passes.
4. **Velxio forgets an imported workspace on reload.** It happens even after Ctrl+S. Import the zip again (≈ 5 s, then the cached compile), load the helper, then Run. Velxio turns the Camera and Mic back on at Run if they were on.
5. After the reload boot, `infer_ms` reports 0 (the first boot reported 140–415 ms per frame). This hasn't been looked into; it doesn't affect the policy.

## Not verified in this run
- The E84 (nothing has run on it).
- A real air path (speaker → mic).
- BTN1, BTN2 and the LED on the Velxio canvas (not clicked).
- The phone web app driving the steps by hand: the same API calls were made from a script; the web views were read live (provenance badge `LIVE CAM HEURISTIC` during the run; `REC SCENE HEURISTIC` after the fix in finding 3).
- The demo e-mails: not checked; the inbox call needs a role token.
