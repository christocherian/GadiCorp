# PSOC Edge E84 Example Code Digest (facts only)

**Sources.** Reader notes on the official zips in `00_challenge_brief\infineon_docs\code-examples\<category>\mtb-example-psoc-edge-<name>-release-v<ver>.zip`. Only text files were read. Nothing was built, run or tested on the lab board. Paths are relative to each example's root. **GUESS** = inferred.

## 1. TL;DR

- Every example has 3 projects (`proj_cm33_s`, `proj_cm33_ns`, `proj_cm55`), runs XIP from QSPI and defaults to `KIT_PSE84_EVAL_EPC2`. We don't know whether the lab board is EPC2 or EPC4. *DEEPCRAFT deploy vision* has **no EPC4 template**.
- Camera→NPU→display already runs on CM55 in *DEEPCRAFT deploy vision v2.5.0*. It is the only vision example with open pre/postprocessing and a drop-in `model.c/.h`. Its model knows only Rock/Paper/Scissors. **No example ships an open person or COCO detector.**
- Lab camera path: browser webcam → Vision Simulation Display → EVK USB (UVC) camera, 320x240 YUYV. Only 4 camera VID/PIDs are accepted.
- Fastest board↔PC link: *wifi-tcp-client v2.1.0* + `tcp_server.py`, which matches the Live Lab Wi-Fi guide. Plain TCP on port 50007, server IP typed on UART. COM4 UART (115200) works as fallback I/O.
- Speaker prompts need no licence (*i2s v2.1.0*, WAV stored as a C array). Voice commands (*voice-assistant-deploy*) are English-US only, stop after about 15/30 min, and custom phrases need a cloud-tool account.
- LVGL 9.5.0 + the 4.3" panel are in *gfx-lvgl-demo* and *gfx-lvgl-smartwatch*, with `LV_USE_QRCODE 0`. The vision examples use VGLite, not LVGL. Smartwatch ULP drops 3V3 19.65 mA→68 µA and 1V8 11.48 mA→230 µA.
- Remote inputs that work: BTN1 P8[3], BTN2 P8[7], pot P15[1] (0–1.8 V), UART. Touch and CAPSENSE don't. No example scans BLE (all are GAP Peripheral only).
- Traps:
  - BOOT SW must be OFF for local-voice, switching-power-modes and Coremark, and ON for the rest. It can't be flipped remotely.
  - Toolchains: DEEPCRAFT vision needs GCC (Debug only) or LLVM; voice needs ARM or LLVM; RPS is GCC only.
  - Wi-Fi/BT run on CM33_NS, ML and graphics on CM55, so combining them needs IPC.

## 2. Vision (camera + NPU)

**Common to all 5.** CM55 FreeRTOS runs the USB camera task (emUSB-Host UVC), the inference task and the VGLite graphics task. There is no LVGL in any `deps/*.mtb`. CM33_NS starts CM55, then deep-sleeps.
- Accepted cameras (`usb_camera_task.c/.h`): C920 046D:08E5, C920e 046D:08B6, HBVCAM 058F:5608 and 05A3:2B01. Any other shows "camera not supported".
- Build limits: `common.mk` sets CONFIG=Debug, GCC+Release fails, hardfp only.

| Example | Kits | Toolchain | Model | Code |
|---|---|---|---|---|
| DEEPCRAFT deploy vision v2.5.0 | EPC2, AI, HMI, PSE846 (no EPC4) | GCC 14.2.1, LLVM 22.1; MTB 3.8+ | `proj_cm55/model/model.c`: uint8 224x224x3 in → float[5,7] {x,y,w,h,Scissors,Paper,Rock}; TFLM on U55 | open |
| AI Hub deploy vision v1.1.2 | EPC2 | GCC, LLVM | YOLACT person segmentation, MAX_PEOPLE 100 | closed `.a`, no count API |
| Rock-Paper-Scissors v1.2.0 | EPC2, EPC4, PSE846 | GCC | YOLOV5N, RPS labels, max 2 detections | closed postprocessing |
| Face ID v1.4.0 | EPC2, EPC4, AI, HMI, PSE846 | GCC, LLVM | `ifx_face_id.a`: ≤20 faces, 5 users in NVM, ~30 FPS inference / ~10 FPS app | closed |
| ML profiler v2.3.0 | EPC2, EPC4, AI | GCC, ARM, LLVM | prints CPU/NPU cycles for a model | tool |

COCO-80 labels (Backpack, Umbrella, Handbag, Bottle, Laptop, Cell Phone…) appear only in the AI Hub `model_info.h` table, which nothing references. No shipped model detects them.

**DEEPCRAFT deploy vision internals**
- **Pipeline** (`lcd_task.c` `draw()`): GPU YUYV→BGR565 and scale, CPU letterbox to RGB888, `IMAI_compute`, postprocessing in `inference_task.c`, VGLite boxes.
- **Memory:** 157,731 B buffers + 471,056 B state; 2,431,440 B flash. Weights and arena sit in SoCMEM (`CY_ML_MODEL_MEM=.cy_socmem_data`).
- **Model swap:** the input size (≤320x320), class count and output schema are worked out at runtime. Labels come from model metadata (`model.c:76536`).
  - `MAX_PREDICTIONS=5` is a hard check and must equal the model's output rows.
  - `MAX_CLASS_LEN=10` truncates "Cell Phone".
- **UART:** `lcd_task.c:653-654` prints only the class string per detection. FPS is not stated. RPS prints FPS (`lcd_task.c:2446`).

**Adding a left-behind check (untested mechanics)**
- Generate an object-class model in DEEPCRAFT Studio (GUESS: a zoo YOLOv8n may not fit the IMAI layout). Time it with the ML profiler.
- Hook in at `lcd_task.c:653` / `inference_task.c`: debounce a per-frame person count. When it stays 0 for T s, diff the object detections against an empty-room baseline.

**Frame injection**
- **Face ID:** `TEST_SAVED_IMAGE=true` loads a 320x240 RGB888 frame from `application_code/include/one_detection.h` (`lcd_task.c:1993`).
- **AI Hub:** `STATIC_IMAGE` (`lcd_task.c:148,331`) copies an image into the camera buffer but still waits for the camera.
- **DEEPCRAFT vision:** no hook. You would feed a const array into `bgr888_uint8` and skip the `USE_USB_CAM` wait.
- **Live webcam:** whatever the browser webcam shows reaches the camera. Image quality is unknown.

**Reusable bits**
- RPS `inference_task.c:155-177`: the pot (SAR ADC) sets the confidence threshold.
- RPS `oob_command_handler.c`: TenXer UART on SCB1 P9.2/P9.3; frames `0xCC,len,seq,app,opcode`. The debug UART is SCB2 (COM4). GUESS: this is how the lab drives its demos.

## 3. Audio / voice

| Example | BOOT SW | Toolchain | Licence |
|---|---|---|---|
| i2s v2.1.0 (CM33_NS) | ON | all | none |
| pdm-pcm v2.2.0 | ON | — | none |
| voice-assistant-deploy v1.6.0 | ON | ARM, LLVM | ~15 min audio core / ~30 min VA, then reset |
| mains-powered-local-voice v2.2.0 | **OFF** | ARM, LLVM (GCC fails) | same |
| ml-deepcraft-deploy-audio v2.3.0 | ON | GCC Debug, ARM, LLVM | none stated |
| ml-deepcraft-deploy-ready-model v1.4.1 | ON | — | max 1 h; 60-day evaluation; no public display (`LICENSE_Imagimob.txt`) |

**Speaker prompts**
- *i2s*: TLV320DAC3100 over I2C at 0x18, 16 kHz 16-bit (`source/app_i2s/app_i2s.h`).
- BTN1 plays `proj_cm33_ns/audio_data/wave.h` `const uint8_t hex_array[]` (full WAV, 65,804 B ≈ 2 s). Budget ≈ 32 KB per second of audio.
- CM55 variant: local-voice `COMPONENT_MUSICPLAYER/app_i2s.c`.
- The lab mic returns the EVK speaker audio.

**Voice commands**
- *voice-assistant-deploy* models: Smart_Lights_Demo (default); LED_Demo (TurnOn, TurnOff, Increase, Decrease, SetBrightness 0–10, Toggle); Cooktop_Demo.
- `RUNNING_MODE` in `va_task.c`. BTN1 push-to-talk skips the wake word. Voice ID uses BTN2 to enrol.
- It has **no speaker code**, though `design.modus` defines the TDM and I2C controllers.
- *Local-voice* runs "OK Infineon", 15 music intents, LVGL and playback together on CM55.
- **Custom phrases:** DEEPCRAFT Voice-Assistant cloud tool. Needs an account; approval time unknown (`docs/local_voice_design_guide.md`).
- **Language:** `"dict": "English-US"` in all 4 model JSONs. German is not mentioned anywhere.
- **Lab path:** browser mic → lab speaker → EVK mics. The wake word over this path is untested (GUESS: weak SNR).

**Other audio**
- *deploy-audio*: DEEPCRAFT Studio sound classifier on 16 kHz PCM (ships with baby-cry).
- *pdm-pcm*: prints the volume level on UART.
- No example combines camera and voice. SoCMEM is almost fully partitioned in local-voice (3 MB + 1.87 MB `gfx_mem`).

## 4. Connectivity

**Common to all.** All Wi-Fi/BT code is in `proj_cm33_ns` (CYW55513 over SDIO), and `proj_cm55` suspends.

**Live Lab support list** (`live-lab/PSOC-Live-Lab-Supported-Code-Examples.pdf`):
- Supported: TCP Client, MQTT Client, HTTPS Server, Web Server, FindMe, Hello Sensor, Multi Beacon, Privacy, UART DMA, BT Wi-Fi Onboarding.
- Not Supported: HTTPS Client.

**TCP** (`wifi-tcp-client`, EPC2/EPC4)
- `proj_cm33_ns/tcp_client.c:67-106` holds SSID, password and security. Server IP is typed on UART (l.508-516).
- The receive handler (l.855) takes '1'/'0' → LED. `MAX_TCP_DATA_PACKET_LENGTH 20`.
- UART line reader: l.314-414 (`Cy_SCB_UART_GetNumInRxFifo(SCB2)`).
- `tcp_server.py` binds `gethostbyname(gethostname()):50007` (GUESS: bind `0.0.0.0` instead).

**MQTT** (`wifi-mqtt-client`): `mqtt_client_config.h` has an empty broker address and port 1883 with TLS off, topic "ledstatus". No lab broker or internet is documented.

**UART DMA:** it drives the same debug UART as printf and only echoes. Don't merge it; use the tcp_client reader instead.

**Web server** (`wifi-web-server v2.5.0`)
- SoftAP at 192.168.0.2 serves the provisioning page, then the STA IP is printed on UART.
- http-server on port 80; `/events` uses Server-Sent Events (`web_server.c:707-813`); the page is in `html_web_page.h`.
- Drop the PSOC 4000T CAPSENSE DFU step and `sensors.c`.
- GUESS: only the lab PC browser can view it.

**BLE**
- Examples: *multi-beacon*, *findme*, *hello-sensor* (custom GATT + notifications), *peripheral-privacy*. All `design.cybt`: Peripheral=true, Observer=false.
- No scanning code exists. Adding it means enabling Observer in the Bluetooth Configurator. API (GUESS): `wiced_bt_ble_observe()` / `wiced_bt_ble_scan()`, which return addr and RSSI.
- GUESS: phone MAC randomisation and earbuds inside their case limit detection.
- The lab phone appears in a "Mobile Stream" view (User Manual :116, :498). GUESS: view-only.

## 5. Display, IPC, power, crypto, inputs

**LVGL** (`gfx-lvgl-demo v2.7.0`)
- `proj_cm55/deps/lvgl.mtb` = v9.5.0.
- `CONFIG_DISPLAY=W4P3INCH_DISP` selects the Waveshare DSI driver + FT5406 touch.
- `lv_conf.h`: VG-Lite GPU draw, 16-bit colour, Montserrat 12–24, `LV_USE_QRCODE 0` (l.983). GUESS: setting it to 1 enables `lv_qrcode`.
- Double framebuffer ≈ 1560 KB. Benchmark ≈ 50 FPS.

**Power** (`gfx-lvgl-smartwatch v2.2.1`, EPC2/EPC4): BTN1 cycles HP / LP (GPU off, 1 Hz) / ULP (display ULPM + Deep Sleep). The ULP code is in `app_state_manager.c` ~l.598-615.

| State | 3.3 V | 1.8 V |
|---|---|---|
| HP | 19.65 mA | 11.48 mA |
| LP | 4.88 mA | 11.47 mA |
| ULP | 68 µA | 230 µA |

`switching-power-modes` covers HP/LP/ULP/Deep Sleep/Hibernate (`Cy_SysPm_System*`) but needs BOOT SW OFF.

**IPC** (`ipc-pipes`, `shared/include/ipc_communication.h`)
- Message: `ipc_msg_t {client_id, intr_mask, cmd, uint32 value}`, which must live in `CY_SECTION_SHAREDMEM`.
- Call `Cy_IPC_Pipe_SendMessage` to send. EP1 = CM33, EP2 = CM55.

**PSA** (`psa-crypto v2.1.0`)
- Runs on CM33_NS with the MXCrypto hardware and is not TrustZone-isolated. The demo does SHA-256 and AES-CCM with a volatile key.
- The config enables ECDSA P-256 and key generate/export. GUESS: `psa_sign_message` works as is.
- No persistent key storage.

**Inputs**
- **Pot** (`adc-basic`): `Cy_AutAnalog_SAR_ReadResult`, VREF 1800 mV, pot on P15[1].
- **Buttons** (`gpio-interrupt`): BTN1 P8[3], BTN2 P8[7], active-low. They share one IRQ, so clear both flags. Debounce 300 ms.

## 6. Firmware skeleton (roles as found in the examples) + first 2 hours

| Core | Role | Source |
|---|---|---|
| CM33_S | secure side, unchanged | all |
| CM33_NS | starts CM55; Wi-Fi/TCP, BLE, ADC, PSA, UART reader | wifi-tcp-client, adc-basic, psa-crypto |
| CM55 | camera, U55 inference, graphics/LVGL, power states, buttons, I2S, VA | DEEPCRAFT vision, smartwatch, local-voice |
| Link | IPC pipe | ipc-pipes |

GUESS: adding Wi-Fi to the vision example means porting `tcp_client.c` and its deps into its `proj_cm33_ns`.

**First 2 hours on the board**
1. Open Tera Term on COM4 at 115200, reset the board and log the boot output.
2. Establish EPC2 vs EPC4, the BOOT SW position, and whether the 4.3" panel is attached and visible.
3. On the lab PC, check the MTB version (≥3.8), the toolchains, internet for `getlibs`, file transfer and the build time.
4. Flash stock DEEPCRAFT deploy vision. Confirm the camera is accepted and RPS labels appear on UART.
5. Flash `wifi-tcp-client`. Run `wifi_connect.bat` and `tcp_server.py`, then send '1'/'0'.
6. Flash the smartwatch and capture HP/LP/ULP on the 1V8/3V3 graphs.
7. Flash `i2s` and listen via the lab mic. Flash `adc-basic` and turn the pot.
8. Check whether a broker or internet is reachable.

## 7. Open questions

- EPC2 or EPC4? Does an EPC4 template copied from RPS/Face ID work for DEEPCRAFT vision?
- BOOT SW position; whether the display is attached and remotely visible; the camera VID/PID.
- Lab PC toolchains, internet access and file transfer; whether a hex built off-site can be flashed.
- MQTT broker or internet on the lab Wi-Fi; whether the lab phone can be operated.
- Does a person/object model fit IMAI and SoCMEM, and what are its latency and FPS?
- Can camera + Wi-Fi (or + voice) run in one image?
- BLE scan API names, `lv_qrcode`, and whether PSA ECDSA works.
- Can the power graphs resolve µA, and do they include the backlight?
- Wake-word accuracy on the lab audio path; cloud account approval time.
- README says all 82 examples are supported vs the PDF list. Is the Ready-Model licence OK for a demo?


## Corrections / additions
- **[Claude 19:35] Person count from `ml-aihub-deploy-vision` IS obtainable (read from source, not yet run).** The pipeline (`ml_pipeline_eur_libs/pipeline.h`, embedUR closed lib) exposes only `getData / ml_pipeline_preprocess / ml_pipeline_inference / ml_pipeline_post_process`. Post-processing paints person pixels into **`vg_lite_buffer_t mask_buffer`** (320×240, BGRA8888, person = `BLUE_COLOR 0x0300009F`, threshold 0.5), which is declared `extern` in `proj_cm55/source/lcd_task.h`. → **Presence = number of mask pixels above a threshold. A rough head count = connected blobs in the mask.** Both are computed in our own code after `ml_pipeline_post_process()` in the `inference_task.c` loop (CM55). Bonus: the desk-zone diff can **exclude pixels the NPU marks as person**. To verify in Slot 1: does the mask buffer reset per frame, how large is the mask area for one seated person on the Vision Simulation Display, and what is the FPS. `Box` struct: x,y,w,h,score + 32 mask coefficients, MAX_PEOPLE 100.
