# esp32_velxio: the HANDOVER door on a Seeed XIAO ESP32-S3 Sense (Velxio simulator)

The door board.
- **It senses:** camera and microphone.
- **It decides:** every room state, by itself.
- **It shows:** the door card on an ILI9341 screen, and an LED.
- **It talks** NDJSON frames over Wi-Fi/MQTT to `bridge/`, which connects it to the backend and the apps. The frames follow `docs/CONTRACTS.md`.

The board has no NPU. Presence and desk changes come from a heuristic that compares camera zones with an empty-room reference. Every diagnostics line says `"algorithm":"heuristic","npu":false`.

## Files
| Path | What |
|---|---|
| `handover_xiao/handover_xiao.ino` | the sketch: Wi-Fi + MQTT (PubSubClient), camera task, PDM microphone task, door screen, BTN1/BTN2, LED |
| `handover_xiao/hx_config.h` | topic prefix, broker, pins, camera mode (the only file you normally edit; the bundle tool fills in the prefix) |
| `handover_xiao/ho_core.c/.h`, `ho_json.c/.h` | the room rules (state machine) and the message parser |
| `handover_xiao/hx_vision.c/.h` | camera heuristic: presence (largest changed blob outside the desk zones), desk-zone signatures (window / middle / door = bottom quarter), "camera moved / light changed" detection |
| `handover_xiao/hx_audio.c/.h`, `sk_*.c/.h` | Sound Key: PDM samples → Goertzel tone decoder → CRC + HMAC-SHA256 check |
| `handover_xiao/hx_card.c/.h`, `handover_card_palette.h` | the door card: colour, border pattern, DE/EN words, countdowns |
| `handover_xiao/hx_app.c/.h` | glue between the rules, camera, microphone, buttons and screen (the host tests run this exact file) |
| `tools/make_velxio_bundle.py` | builds `velxio_bundle/handover_xiao_velxio.zip` (sketch + circuit + libraries) for Velxio's importer |
| `tools/start_demo_stack.ps1` | starts the backend + MQTT bridge in one command (topic prefix from the bundle) |
| `tools/velxio_webcam_helpers.js` | paste into the Velxio tab: laptop webcam (or prepared pictures) as the camera, the chime into the microphone, "Open the STUDENT app (linked)" |
| `tools/velxio_page_helpers.js` | the older pictures-only helper |
| `demo_images/` | prepared scenes: empty, person, umbrella (+ dim, moved for the tests) |
| `tests/` | 16 host tests: the same C files built for the PC with TinyCC/gcc, driven scene by scene |

## Velxio notes
1. **Sign in.** Anonymous users get only 3 compiles.
2. **Import the zip.** Velxio forgets an imported project on every page reload, so import it again; the compile then comes from Velxio's build cache in seconds.
3. **Camera:** Velxio's Camera button needs a webcam. The helper feeds the laptop webcam, centre-cropped to 4:3, or the prepared pictures.
4. **Microphone:** Velxio's microphone pump requests 64 kHz but reads its 16 kHz browser buffer without the rate, so a real microphone arrives garbled. The helper writes the chime WAV straight into the pump at the right rate, and the board then decodes and checks it itself.

## Tests
- **What runs:** from Git Bash, `.venv/Scripts/python -m pytest esp32_velxio/tests -q` (16 passed). It needs TinyCC or gcc; set `CC` if it is not found.
- **What they cover:** boot/bind, frame sizes, every camera scene, no camera → unknown (never green), camera moved → baseline lost, the full hero story with a chime WAV through the C decoder, replay / expired / wrong key, buttons, early leave → release → free, and every door card fitting 320×240.
