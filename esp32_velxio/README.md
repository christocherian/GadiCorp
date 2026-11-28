# esp32_velxio: HANDOVER on a Seeed XIAO ESP32-S3 Sense in the Velxio simulator

A second target for the same HANDOVER door host. The organizers allowed it on Discord (Fri 19:48): "teams may alternatively use the Seeed XIAO ESP32-S3 Sense via the free Velxio online simulator". It plays the **same board role** as the PSOC Edge E84 firmware:

- the shared **v1.2 policy core** (`ho_core.c`, copied unchanged from `firmware/`);
- the **Sound Key** decoder and HMAC check (`soundkey/c`);
- the exact **CONTRACTS NDJSON frames** (boot unbound, then `bind_session` from the bridge, heartbeats, acks, evts).

The board talks to `bridge/serial_bridge.py --mqtt` through a public MQTT broker, and the bridge talks to the normal backend and web app. Nothing on the campus side changes.

> **Be honest in the pitch. This target is NOT the E84 and has no NPU.**
> - **Presence** comes from a change-detection **heuristic** that compares each frame with an empty-room reference (`hx_vision.c`). The state frames say `source:"camera_live_optical"` because a camera really is the input path. Every diagnostics line says `"algorithm":"heuristic","npu":false`.
> - **No speaker.** The clip's words are shown on the door card instead.
> - **Public broker.** Anyone who knows the 16-hex topic prefix can read and publish the frames, so send demo data only. The **public test key** is the Sound Key default.
> - The web app's provenance badge shows "LIVE CAM HEURISTIC" (not "+U55") for `camera_live_optical` when the bridge runs `--mqtt` (the backend's `board_link`, CONTRACTS §12.9 item 8).

---
## 1. What is in here

| Path | What |
|---|---|
| `handover_xiao/handover_xiao.ino` | Arduino sketch. It handles Wi-Fi + PubSubClient (`setBufferSize(1024)`), the esp32-camera task, the I2S PDM mic task, the ILI9341 door card, BTN1/BTN2, the LED and the optional pot. |
| `handover_xiao/hx_config.h` | **The only file you edit.** It holds the topic prefix, broker, pins, camera mode and key option. |
| `handover_xiao/hx_app.c/.h` | Portable C glue between the core, vision, Sound Key, buttons and the door view. The host tests run this exact file. |
| `handover_xiao/hx_vision.c/.h` | Camera adapter: the presence heuristic, the desk-zone signatures (window, center, door) and global-change detection. |
| `handover_xiao/hx_audio.c/.h` | PDM PCM → `sk_decoder` → key events, plus a level meter. |
| `handover_xiao/hx_card.c/.h` | The 320×240 door card as draw ops: colour, border pattern, DE/EN word, sub-lines, countdowns and Sound Key banners. |
| `handover_xiao/hx_tflm_person.cpp` | Optional TFLite Micro person detector behind `HX_USE_TFLM` (**unverified**, see §6). |
| `handover_xiao/ho_core.*`, `ho_json.*` | **Copied** from `firmware/app/proj_cm55/source/handover/` (v1.2). Do not edit. |
| `handover_xiao/sk_*.c/.h` | **Copied** from `soundkey/c`. Do not edit. |
| `handover_xiao/handover_card_palette.h` | **Copied** from `design/generated/` (v1.2 colours and words). |
| `handover_xiao/SYNC_MANIFEST.txt` | The exact source + copy SHA-256 of every copied file (see §7). |
| `tools/sync_core.py` | Re-copies the shared C (`--check` = report drift only). |
| `tools/make_velxio_bundle.py` | Builds `velxio_bundle/handover_xiao_velxio.zip`, a Wokwi-format project that Velxio imports (code + circuit + libraries). |
| `tools/make_demo_images.py` | Synthetic camera scenes in `demo_images/` (empty / person / umbrella / dim / moved), plus test frames. |
| `tools/card_preview.py` | PNG previews of the door cards from the host tests (`tests/out/cards/`). |
| `tests/` | Host harness (TinyCC), 16 pytest scenarios, and the MQTT end-to-end smoke test against the real bridge + backend. |

---
## 2. Laptop side: backend + bridge (do this first)

**One command for the demo:** `powershell -ExecutionPolicy Bypass -File esp32_velxio\tools\start_demo_stack.ps1` opens the backend and the bridge in two windows, takes the topic prefix from the imported bundle and makes a fresh `BRIDGE_TOKEN` (checked Sat 13:33). The manual steps follow.

Run in PowerShell from `C:\Users\chris\Desktop\hackathon`.

**2a. Make a topic prefix and the Velxio project zip (once):**
```powershell
$P = .\.venv\Scripts\python bridge\serial_bridge.py --new-topic-prefix      # 16 random hex, e.g. 0e21af9550117d7e
.\.venv\Scripts\python esp32_velxio\tools\make_velxio_bundle.py --topic-prefix $P
#   -> esp32_velxio\velxio_bundle\handover_xiao_velxio.zip   (add --with-pot for the dial on D0)
```
Keep `$P` private. Do not paste it into Discord or slides, because it is the only protection on the public broker.

**2b. Backend.** `SOUNDKEY_DEV=1` uses the public dev key, which is the same key as the sketch default `HX_USE_ROOM_KEY_HEADER 0`:
```powershell
$env:BRIDGE_TOKEN = '<any 16+ char secret>'; $env:SOUNDKEY_DEV = '1'
.\.venv\Scripts\python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000 --no-access-log
```

**2c. Bridge.** The board and the bridge meet at the public broker. The token comes from the environment (`BRIDGE_TOKEN`), so it never appears on the command line:
```powershell
$env:BRIDGE_TOKEN = '<the same secret>'
.\.venv\Scripts\python bridge\serial_bridge.py --mqtt broker.hivemq.com:1883 --allow-public-broker --topic-prefix $P --backend ws://127.0.0.1:8000/ws/bridge
# the same with --local instead of --backend; BRIDGE_TOKEN (env or .env) is sent as an Authorization header.
# --allow-public-broker: a public broker is outside the CONTRACTS 12.3 trust model (whoever reads the topic
# can inject commands); demo data only, a random 16-hex prefix is required, stop the bridge after the demo.
# check the broker round trip without a board:  ... --probe https://example.com/ --local --mqtt broker.hivemq.com:1883 --allow-public-broker --topic-prefix $P
```
You should see `board link up: mqtt://broker.hivemq.com:1883 (sub <P>/up, pub <P>/down)`. After Velxio starts, you should see `board is UNBOUND (evt boot) ... sending bind_session once`, then `board BOUND boot=…`, then `HB` lines at about 1 per second.

**2d. Web app.** Open `http://127.0.0.1:8000/` on the laptop. For the booker's phone, the backend must be reachable from the phone, as for the E84 demo.

---
## 3. Velxio steps (exact)

The free plan runs ESP32 boards for **1 hour per run**. A simulation idle for 2 hours stops by itself. **Anonymous users get only 3 compiles** (seen Sat 28 Nov: "Anonymous compile limit reached (3). Please sign in to keep building."), and all 3 were used for the compile check on Sat 28 Nov, so **sign in (free account) first**. Velxio does **not** keep an imported workspace across a page reload (seen Sat 28 Nov, even after Ctrl+S): after a reload, import the zip again; the compile then comes from Velxio's build cache in seconds.

1. **Open** https://velxio.dev/xiao-esp32s3-sense-simulator/ in Chrome. The XIAO ESP32-S3 Sense is pre-placed.
2. **Import the project.** Click the **open-project icon above the file tree** and pick `esp32_velxio\velxio_bundle\handover_xiao_velxio.zip`. Velxio imports Wokwi zips: `diagram.json` (circuit), `sketch.ino` + every `.c/.h/.cpp` (its importer keeps `.c`), and `libraries.txt`. It **offers to install the libraries**: accept.
   - Confirmed Sat 28 Nov: Velxio recognised `board-velxio-xiao-esp32s3-sense` (§5). Only if a later Velxio version says **"No board recognised"**: add **XIAO ESP32S3 Sense** yourself (Add Component → search "XIAO ESP32S3 Sense"). The wires name the same part id and should attach. If they don't, wire by hand (step 4).
   - If the import is not possible at all, use the manual way: in the file tree, create each file of `esp32_velxio\velxio_bundle\files\` with **exactly the same name** and paste its content. `sketch.ino` replaces the default sketch. Then do steps 3 and 4.
3. **Libraries** (only if they were not installed by the import). Click **Libraries** in the toolbar, then search and add **PubSubClient** (Nick O'Leary), **Adafruit ILI9341**, **Adafruit GFX Library** and **Adafruit BusIO**. esp32-camera (`esp_camera.h`, `img_converters.h`) and `ESP_I2S.h` ship with the ESP32 core.
4. **Wiring on the canvas** (only if it was not imported). Add Component → **ILI9341**, 2 × **Pushbutton**, **LED**, **Resistor** (220 Ω), and optionally a **Potentiometer**. To wire, click a pin, then the destination pin.

   | Part pin | XIAO pin (label = GPIO) | Notes |
   |---|---|---|
   | ILI9341 VCC, LED | 3V3 | LED = backlight |
   | ILI9341 GND | GND | |
   | ILI9341 CS | D1 (GPIO2) | `HX_PIN_TFT_CS` |
   | ILI9341 RST | D2 (GPIO3) | `HX_PIN_TFT_RST` |
   | ILI9341 D/C | D3 (GPIO4) | `HX_PIN_TFT_DC` |
   | ILI9341 SCK | D8 (GPIO7) | hardware SPI |
   | ILI9341 MOSI | D10 (GPIO9) | |
   | ILI9341 MISO | D9 (GPIO8) | optional |
   | BTN1 pin 1.l / 2.l | D4 (GPIO5) / GND | "still here" (input pull-up) |
   | BTN2 pin 1.l / 2.l | D5 (GPIO6) / GND | "desk checked" in CHECK DESK, else status; **hold ≥ 3 s = recalibrate the empty-room reference** |
   | Resistor 1 → 2 → LED A; LED C | D6 (GPIO43) → LED → GND | colour code below |
   | Pot VCC / SIG / GND (optional) | 3V3 / D0 (GPIO1) / GND | then set `HX_PIN_POT 1` (or bundle with `--with-pot`) |
   | Camera, PDM mic | on the Sense board | mic CLK GPIO42, DATA GPIO41, 16 kHz (fixed) |

   Rotate the ILI9341 by 90° if its text is sideways (the sketch uses `setRotation(1)` = landscape 320×240).
5. **Topic prefix.** If you built the zip with `--topic-prefix $P`, `hx_config.h` already holds it. Otherwise set `#define HX_TOPIC_PREFIX "<P>"` in `hx_config.h`. The door card shows "SETUP: Set HX_TOPIC_PREFIX" until you do.
6. **Camera + mic.** Velxio's **Camera** button needs a real webcam, and its **Mic** path is broken for this sketch (see §5, live run). So, after importing the zip and **before pressing Run**, paste `esp32_velxio\tools\velxio_page_helpers.js` into the DevTools console (F12 → Console) of the Velxio tab. If Chrome warns about pasting, type `allow pasting`, press Enter and paste again; it prints `HANDOVER helpers loaded`. A small panel appears: pick `demo_images\empty.png`, `person.png` and `umbrella.png` together. Then press **Run** and turn **Camera** and **Mic** on (Velxio gets the synthetic scenes as its camera and silence as its microphone, so there is no permission prompt; it turns Camera and Mic back on by itself at the next Run if they were on). The panel's Empty / Person / Umbrella buttons switch the scene (never touch Velxio's Camera button during the demo), and **Feed chime** writes a chime WAV straight into the board's PDM input. After the board is bound (and after every reboot), press **Szene: Aufnahme / Scene: recorded** in the web app's director panel, so the camera badge reads `REC SCENE HEURISTIC`, not `LIVE CAM`. After a page reload: import the zip, paste the helper and pick the PNGs again.
   - **Calibration rule:** the first ~6 frames after the camera starts become the empty-room reference. If someone was in view, switch to the empty scene and **hold BTN2 for 3 s**.
7. **Run.** The Serial monitor should show, in this order:
   - `# wifi: joining Velxio-GUEST`. Velxio's log says "Connecting to Espressif"; that is Velxio's SSID rewrite and is normal.
   - `# wifi: connected, IP 10.13.37.x`
   - `# camera: init GRAYSCALE QQVGA -> ok`. If grayscale delivers nothing usable, the sketch switches by itself: `-> switching format` / `JPEG QVGA`.
   - `# mic: PDM RX CLK=42 DATA=41 16 kHz mono -> ok`
   - `# mqtt: connected, subscribe <P>/down ok`
   - `{"v":1,"kind":"evt","boot":"unbound",…"type":"boot"…}`
   - the bridge binds it: `ack id 1 accepted`, `evt bound`
   - every 10 s: `# {"diag":"vision",…,"algorithm":"heuristic","npu":false,…}`

   The door card goes grey "PRUEFE / CHECKING" with an **UNBOUND** badge, then the bound boot. After the director loads the hero, it turns yellow "BALD BELEGT".

### Demo beats with this target (same backend/web flow as the E84)
| Beat | Velxio action | Board result (tested on the host, §5) |
|---|---|---|
| setup | web director: **Szene: Aufnahme**, load **hero**; keep the **Empty** scene for ≥ 3 s, then **capture baseline** (confirmed clean) | BOOKED_HELD yellow, `no_show_suspected` → demo email |
| no-show → lend | wait ~36 s (grace + vacancy at ×20); web borrower: borrow | OFFERED purple → LENT red |
| someone inside | helper panel: **Person** | presence person |
| 1. Sound Key | set the director clock to ×1. Easiest: in the app tab opened by the helper's **Open the HANDOVER app (linked)** button, tap **I'm here**: the app plays the chime and hands the same WAV to the board's mic (verified Sat 13:30: `key_ok`, source `camera_live_optical`). By hand instead: in PowerShell `$t = (Invoke-RestMethod http://127.0.0.1:8000/api/demo/tokens).tokens.owner; Invoke-WebRequest http://127.0.0.1:8000/api/soundkey/Z.2.11b/chime.wav -Headers @{Authorization="Bearer $t"} -OutFile "$env:TEMP\chime.wav"`; pick `%TEMP%\chime.wav` in the helper panel and click **Feed chime** at once (valid about 30–60 s; digital: the simulator has no air path, say so) | `key_ok` → RETURN_NOTICE + "booking holder has arrived" on the card; replaying the same chime → "SCHON BENUTZT / ALREADY USED" |
| 2. umbrella | web borrower "I've left", then helper panel: **Umbrella** | DESK_CHECK coral, window desk |
| | helper panel: **Person** for ~5 s, then **Empty** | `desk_resolved` by diff → OWNER_READY red |
| 3. left early | as on the E84 (×20, empty room, email, release) | early_leave → email → release → FREE green |

If the chime path fails, use the director panel's **inject the browser-decoded chime code** (`inject_key`). It is labelled as injected (`source: injected_observation`), and the board still runs its HMAC check. Say so. Do not rely on Velxio's own Mic button with a real microphone: its pump reads the 16 kHz browser buffer at 64 kHz (§5), and the board decodes nothing.

**LED code:** off = green / grey (short flash every 2 s while checking); on = yellow / red; 0.5 Hz = purple; 1 Hz = amber; fast blink = coral.

---
## 4. Honest scope of the heuristic (`hx_vision.c`)
- The frame (QQVGA grayscale, or QVGA JPEG decoded at ½) becomes a 40×30 grid of cell means. It is compared with the empty-room reference after **exposure compensation** (the median reference/current ratio).
- **Presence** is the largest connected blob of changed cells **outside the desk zones**, as a % of the frame (`mask_pct`). Blobs under 1 % count as noise. The core applies `p_on`/`p_off` (1.5 % / 0.5 %), 3-of-5 frames for person, and ≥ 5 frames over ≥ 3 s for absence (CONTRACTS §12.7). So "unknown ≠ empty" holds here too.
- **Desk zones** are the bottom quarter of the view: window = left, center = middle, door = right. Each frame without a person gives a per-zone signature (luma + texture). The signature is *anchored*: noise never changes it, and the identical value returns when the scene returns. The core compares it with the human-confirmed baseline (2-frame debounce).
- **Camera moved or lights changed:** > 60 % of cells changed, or an extreme gain, or a clearly better match at a 2–6-cell shift. Such frames count as "no valid inference", and two in a row make the core drop the baseline ("please take your belongings" only, no claim).
- **Limits:** people sitting *only* inside a desk zone are missed. Slow lighting drift can create a desk "change". A heuristic is not a person detector: it reacts to any large change, a moving chair included. The demo scenes in `demo_images/` match the zone layout; with a webcam, frame the desks along the bottom quarter.

---
## 5. Verification: what was run, and what was not

**Run and passing (real output, Sat 28 Nov ~00:55, Windows, TinyCC 0.9.27, Python 3.12):**
- `tools/sync_core.py`: copied the v1.2 core + Sound Key + palette, and every `.c` compiles with `tcc -std=c99 -Wall` (see `SYNC_MANIFEST.txt`).
- `bash esp32_velxio/tests/build_host.sh`: the host harness builds from the **same** `hx_*.c` + copied core + `sk_*.c` with `-Wall -Werror`.
- `.venv\Scripts\python -m pytest esp32_velxio/tests -q` → **16 passed**:
  - boot unbound, bind, `already_bound`;
  - frames ≤ 768 B and `seq` strictly rising;
  - vision on every scene (empty / person / umbrella / dim / moved, with ±3–4 luma noise and a JPEG round trip);
  - no camera → `unknown`, never green;
  - global change → `baseline_lost`;
  - **hero:** yellow → baseline → `no_show_suspected` → purple → borrow → LENT → person → **chime WAV through the C decoder** → `key_ok` → RETURN_NOTICE + `key_handback` → borrower_left + umbrella → DESK_CHECK window + `check_desk_window` → back + empty → `desk_resolved by diff` → OWNER_READY;
  - replay / expired / wrong-key → `replay` / `expired` / `invalid`;
  - BTN1 hold, BTN2 status, BTN2 3-s recalibration;
  - BTN2 resolves DESK_CHECK manually (`by:"manual"`); BTN1 does not;
  - notice expiry with a person → HANDOVER_CHECK amber;
  - **left early:** claimed booking + empty room for `early_leave_s` → `early_leave_suspected` (no auto-release) → owner release → FREE green;
  - every card colour fits 320×240 (no op dropped or out of bounds; previews in `tests/out/cards/`).
- `.venv\Scripts\python esp32_velxio\tests\stack_smoke_mqtt.py` → **19/19 PASS**. This is the host board in real time, with a paho client standing in for PubSubClient, connected over MQTT (the in-process fake broker from `bridge/tests`) to the **real** `bridge/serial_bridge.py --mqtt` and the **real** backend (uvicorn), driven through the web app's HTTP API and SSE:
  - bind over MQTT;
  - hero `sync_policy` → yellow;
  - `capture_baseline`;
  - no-show email;
  - OFFERED → borrow → LENT;
  - person;
  - the backend's own `chime.wav` (owner token) into the board's mic path → `key_ok` → RETURN_NOTICE, claimed;
  - replay → `key_bad replay`;
  - umbrella → DESK_CHECK window;
  - `desk_resolved by diff` → OWNER_READY;
  - the heuristic diagnostics line in the bridge log.

**Compiled on Velxio itself (Sat 28 Nov overnight, lead, via Claude in Chrome):**
- The import works as described in §3. `handover_xiao_velxio.zip` → Open project: Velxio recognised the board (**XIAO ESP32S3 Sense**) and placed the ILI9341, BTN1 "still here", BTN2 "desk ok", the LED and the resistor, all wired. The `board-velxio-xiao-esp32s3-sense` kind and the `D0…D10` pin names are therefore right.
- **Velxio's cloud compiler** (`esp32:esp32:XIAO_ESP32S3`, PSRAM OPI, 8 MB flash, GCC 14.2 / ESP-IDF toolchain) went through 3 builds:
  1. **14 errors**, all inside the auto-added `TensorFlowLite_ESP32` library (`portTICK_RATE_MS`, `gpio_pad_select_gpio`). Velxio's library resolver scans every `#include`, even inside `#if HX_USE_TFLM`. **Fix:** `make_velxio_bundle.py` leaves `hx_tflm_person.cpp` out unless `--with-tflm`.
  2. **2 errors** in `sketch.ino`: `jpg_scale_t` is not declared in Velxio's esp32-camera version. **Fix:** the scale enum type is now taken from `jpg2rgb565`'s own signature (`hxJpgScale`), so it builds with either name.
  3. **SUCCESS: 0 errors, 0 warnings, a 1.04 MB firmware image.** PubSubClient, Adafruit ILI9341/GFX/BusIO, ESP_I2S, esp32-camera, FreeRTOS and all our C files compiled and linked.
- **Not run yet:** the 4th compile (with a real topic prefix, for the live run) was refused with "Anonymous compile limit reached (3). Please sign in to keep building." **Sign in to Velxio (free account) before the live run.** Each change to `hx_config.h` (prefix) costs one compile, so build the zip with `--topic-prefix` once and keep it.

**Live run on Velxio (Sat 28 Nov 10:48–11:30, real output in `hardware_checks/runs/velxio-live-2026-11-28.md`):**
- **Ran:** Wi-Fi (`10.13.37.42`) and MQTT to `broker.hivemq.com`, bind over MQTT, state frames at 0.98/s, the camera task (GRAYSCALE QQVGA, 0.6–5 fps on the synthetic scenes, typically ~4), presence person/none, the ILI9341 door card (PRUEFE, BELEGT, TISCH PRUEFEN), the whole hero story (yellow → no-show → purple → LENT → person → key_ok → RETURN_NOTICE → umbrella → DESK_CHECK window → `desk_resolved by diff` → OWNER_READY → early leave → release → FREE; its key_ok came from the labelled `inject_key`, `source: injected_observation`), the restore after a page reload (LENT restored, `desk_baseline_lost`), and, in a second run, the Sound Key through the board's own decoder from a digitally fed chime: `key_ok` with `source: camera_live_optical`, then 5 × `replay`, then `cooldown`.
- **Velxio mic bug (found live):** the emulated PDM pump calls the browser's 16 kHz ring buffer 64,000 times per second without the rate argument, so a real microphone reaches the board 4× too fast with ~75 % gaps (0 decodes). `tools/velxio_page_helpers.js` feeds the WAV into the pump at one 16 kHz sample per call instead.
- **No webcam on the demo laptop:** the same helper offers the synthetic scenes as the camera.

**Still not verified:**
- Button timing (BTN1/BTN2 were not clicked in the live run), the LED code.
- A real webcam scene (only the synthetic scenes ran). GRAYSCALE QQVGA delivered frames, so the JPEG fallback did not run.
- The RGB565 byte order of `jpg2rgb565`. It is auto-detected from image smoothness, and a wrong guess only lowers contrast.
- A real air path (speaker → microphone) into the simulated board: Velxio's mic pump bug blocks it today (see above).
- Emulator CPU headroom for JPEG decode + vision at ~5 fps + Goertzel at 16 kHz + MQTT. On real silicon this is small; under QEMU it is unknown.
- `HX_USE_TFLM` (§6) is not compiled anywhere.

---
## 6. Optional: TFLite Micro person detection (`HX_USE_TFLM 1`), UNVERIFIED
`hx_tflm_person.cpp` follows the classic TFLM `person_detection` example as shipped by the Arduino library **TensorFlowLite_ESP32**. Other registry ports (Chirale_TensorFlowLite, tflm_esp32) differ in headers and constructors, and it is unknown which one Velxio's library registry offers and whether it builds with the current ESP32 core. To try it:
0. build the bundle with `python esp32_velxio\tools\make_velxio_bundle.py --with-tflm` (without it `hx_tflm_person.cpp` is left out, see §5);
1. add the library;
2. copy `person_detect_model_data.cpp/.h` (~300 KB) from its `examples/person_detection` into the sketch;
3. set `HX_USE_TFLM 1`.

The 96×96 score (≥ 60 person, < 40 none) then replaces the blob decision, and the desk zones stay heuristic. Still **not** the E84 NPU: label it as on-device TFLM on the ESP32-S3.

---
## 7. Core versions and re-sync (for the integrator)
Last synced **03:37:36 Sat 28 Nov** by `tools/sync_core.py` (after the R11 re-claim fix; `ho_core.c` source 03:37:20, `ho_core.h` 00:30:18). The exact hashes are in `handover_xiao/SYNC_MANIFEST.txt`; `sync_core.py --check` reports any drift:

| File | Source SHA-256 (first 16) | Source |
|---|---|---|
| ho_core.c | e07479916a080010 | firmware/…/handover/ho_core.c (v1.2 + v1.2.1 R11 re-claim fix) |
| ho_core.h | a758561d0caf9467 | firmware/…/handover/ho_core.h (v1.2; `#include "soundkey/sk_verify.h"` flattened to `"sk_verify.h"`) |
| ho_json.c / .h | c2ee718d30aa820b / 40534e8b2582c757 | firmware/…/handover/ |
| sk_*.c / .h | identical to `soundkey/c` and to firmware's vendored copy (VERSION.txt) | soundkey/c |
| handover_card_palette.h | eeb7f2ca185d290e | design/generated (v1.2) |

Re-sync after any change in those folders:
```powershell
.\.venv\Scripts\python esp32_velxio\tools\sync_core.py --check   # exit 1 = drift
.\.venv\Scripts\python esp32_velxio\tools\sync_core.py           # copy + compile check + manifest
.\.venv\Scripts\python -m pytest esp32_velxio\tests -q            # the board role still behaves
.\.venv\Scripts\python esp32_velxio\tools\make_velxio_bundle.py --topic-prefix $P
```
The glue uses only the public `ho_core.h` API (`ho_init`, `ho_line`, `ho_observe`, `ho_btn1/2`, `ho_pot`, `ho_key_event`, `ho_tick`, `ho_set_now`, `ho_set_clip_hook`, the read-only views), plus a few public fields for the door view: `state`, `booking`, `next_booking`, `lease`, `notice_*`, `desk_*`, `key_*`, `claimed_by`, `baseline.present`, `baseline_ver`, `bound_set`, `scale`, `rev`, `source`, `dial_min`. If the core renames one of those fields, `hx_app.c` is the only file to adjust.

---
## 8. Sound Key key options
- **Default (`HX_USE_ROOM_KEY_HEADER 0`):** the **public test key**, `sha256("HANDOVER-SOUNDKEY-PUBLIC-TEST-KEY-NOT-SECRET")`. It is computed at runtime, so no key bytes sit in any file. The backend must run with `SOUNDKEY_DEV=1`. Anyone can make valid chimes with this key: demo only.
- **Real key:** `python soundkey/gen_key_header.py --out esp32_velxio/handover_xiao/sk_room_key.h` (from `SOUNDKEY_ROOM_KEY_HEX`), then set the define to 1. The bundle tool never packs `sk_room_key.h`, and `.gitignore` excludes it. Pasting it into Velxio uploads the key to Velxio's servers, so make a key used only for the Velxio demo room.

---
## 9. Troubleshooting
| Symptom | Fix |
|---|---|
| Card says "SETUP: Set HX_TOPIC_PREFIX" | Edit `hx_config.h` or rebuild the zip with `--topic-prefix`. |
| `# mqtt: connect failed, state -2` | No route to the broker. Check the Wi-Fi line, and try `broker.emqx.io` / `test.mosquitto.org` (set `HX_MQTT_HOST`). The bridge must use the same broker. |
| Bridge: `no line from the board for 5 s` | Velxio not running, wrong prefix, or a different broker. |
| Bridge: `board still unbound N s after bind_session` | The single bind was lost. Press **Reset** in Velxio (a new startup gets a new bind). |
| Card stays grey, `presence unknown` | Camera button off / no frames. The sketch alternates the camera format every 15 s while it gets none. |
| Person detected in an empty room | The reference was taken with someone in view. Show the empty scene and hold BTN2 for 3 s. |
| Chime not decoded (`key_events` stays 0 in the diag line) | Mic button on? Hold the phone close to the laptop mic, or turn off the browser's noise suppression. Fallback: director `inject_key` (labelled). |
| `key_bad clock_stale` | No `sync_policy`/`time_sync` from the backend in 5 min. Check the bridge/backend link. |

## 10. Open items for other folders (not edited from here)
- **web/**: done Sat 28 Nov. `app.js` shows "LIVE CAM HEURISTIC" for `camera_live_optical` when the backend's `board_link` is `mqtt` (this target), and no NPU suffix while the link mode is unknown. A board identity field (e.g. an additive `"algorithm"` state field) would still be more direct, if the contract owner agrees.
- **bridge/**: `#` diagnostics are logged but not forwarded by default (`--forward-diag` exists). Forwarding the vision diag line would let the judge drawer show "heuristic" live.
