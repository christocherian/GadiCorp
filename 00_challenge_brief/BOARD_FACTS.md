# BOARD FACTS: PSOC™ Edge E84 + Infineon Live Lab  (facts only, no ideas; shared by all agents)
Researched Fri 27 Nov 18:40 by Claude's research agents. [C] = confirmed in an Infineon doc or GitHub · [G] = guess. Please add corrections under "Corrections" at the bottom; don't delete anything.

## Which board?
- The Infineon Live Lab (https://infineon-live-lab.tenxerlabs.com/) lists exactly one PSOC Edge setup: **"PSOC Edge E84 Evaluation"** [C]. That makes it very likely **KIT_PSE84_EVAL** with its bundled 4.3" touch display, which matches the slide photo [G].
- ⚠️ **KIT_PSE84_EVAL has NO radar, NO pressure sensor, NO humidity/temp sensor** [C]. Radar exists only on KIT_PSE84_AI and KIT_PSE84_HMI.

## KIT_PSE84_EVAL: https://www.infineon.com/KIT_PSE84_EVAL
- MCU PSE846GPS2DBZC4A (EPC2) or PSE846GPS4DBZC4A (EPC4) [C]
- **Cortex-M55 @400 MHz + Ethos-U55 NPU** (Helium, 512 KB TCM); **Cortex-M33 @200 MHz + NNLite** always-on accelerator, TrustZone [C]
- 2.5D GPU, MIPI-DSI; 4.3" capacitive touch display (likely 800×480; touch interrupt not wired, so touch is polled) [C/G]
- Up to 6 MB SRAM, 512 KB RRAM; 128 Mb QSPI, 1 Gb Octal NOR, 128 Mb HYPERRAM, microSD [C]
- **0.3 MP USB camera** [C]
- **Audio: 2 PDM mics + 2 analog mics + speaker** [C]
- Sensors: **BMI270 IMU, BMM350 magnetometer** only [C]
- **CAPSENSE** (PSOC 4000T co-processor): 5-segment slider + 2 buttons [C]; RGB LED, user button
- **Wi-Fi 6/6E + Bluetooth LE 5.4** (AIROC CYW55513, Murata module) [C]
- Security: **Edge Protect Category 4 (PSA L4)**, lock-step Secure Enclave, crypto accelerators, TF-M; EPC4 adds Secure Enclave runtime services (DICE keys) [C]
- Power modes: HP active / Sleep / Deep Sleep / Hibernate; current-measurement headers [C]
- Headers: Arduino, mikroBUS, Shield2Go (so external sensors such as an XENSIV radar or CO2 shield could be added) [C]
- Debug: KitProg3 (SWD + UART) [C]
- Other kits, for reference: KIT_PSE84_AI (radar BGT60TR13C, DPS368, SHT40, no display) · KIT_PSE84_HMI (3.95" display, radar, 4 mics, camera, SHT40, wall-mount enclosure) [C]. No kit has a CO2 sensor [C].

## Software [C]
- ModusToolbox 3.8+ (newest examples "tested with 3.9"); Zephyr also supported. Every example = 3 projects (CM33_S, CM33_NS, CM55), runs in place from external flash.
- Code examples: `https://github.com/Infineon/mtb-example-psoc-edge-<name>`. Some of them:
  - GUI: `gfx-lvgl-demo`, `gfx-lvgl-multiscreen-pos`; `hmi-thermostat` (HMI kit: LVGL + wake word + radar presence + MQTT)
  - Voice/audio: `voice-assistant-deploy` (DEEPCRAFT Voice Assistant: wake word + commands + Voice ID), `mains-powered-local-voice`, `local-voice-sensory-deploy`, `ae-application` (beamforming/noise suppression/echo cancel), `ml-deepcraft-deploy-audio`, `ml-deepcraft-deploy-ready-model`
  - Vision: `ml-aihub-deploy-vision`, `ml-deepcraft-deploy-vision`, `ml-face-id`
  - Connectivity: `wifi-mqtt-client`, `wifi-web-server`, `btstack-wifi-onboarding`, `btstack-multi-beacon`, `btstack-capsense-buttons-slider`
  - Security/power: `tfm-attestation`, `epc4-tfm-attestation`, `psa-crypto`, `switching-power-modes`, `power-measurements`, `wlan-lowpower`
  - Data: `ml-deepcraft-data-collection`
  - Radar presence lib: https://github.com/Infineon/xensiv-radar-presence (no standalone E84 presence example)
- DEEPCRAFT Ready Models: baby cry, cough, factory alarm, siren, sound direction-of-arrival, radar gesture, IMU fall. These are evaluation builds with limited inferences.
- DEEPCRAFT Model Zoo (https://github.com/Infineon/deepcraft-model-zoo-for-psoc): **Yolov8nPersonDetection with a ready-to-flash E84 .hex**, Yolov8nPose, MobileFaceNet, YoloX. RadarEntranceCounter is PSoC 6 only.
- Studio Accelerators (https://github.com/Infineon/deepcraft-studio-accelerators): KeywordDetector, PresenceDetectionVision, HomeSoundsDetection, GlassBreakDetection, GesturesDetectionCapsense.

## Live Lab (remote hardware) [C unless marked]
- Real kits used from the browser: multi-angle webcams, audio streamed to the browser, power monitor + oscilloscope graphs, out-of-box demos + 74 programmable example projects, and in some labs a "Developer Workspace" with ModusToolbox + DEEPCRAFT Studio (https://www.edge-ai-vision.com/?p=58021).
- UNKNOWN (asked on Discord): can we flash our OWN build? UART access? Does the board have internet (MQTT)? Slot length? Physical board available? [G]
- We probably can't physically trigger sensors remotely (voice, gestures, objects), which is likely why "simulated signals OK".

## Known firmware risks [C]
- GCC RELEASE builds fail on Helium code; the Voice Assistant / thermostat examples need the ARM or LLVM compilers.
- The audio / Voice Assistant libraries stop after ~15–30 min (evaluation licence). Ready Models have limited inferences. Reboot before the demo.
- Camera + voice + LVGL together on the CM55 may hit memory/CPU limits.

## Problem facts [C]
- Ghost bookings: a defensible range is 15–35% of booked room time (VergeSense, Density). The common policy is auto-release after a 15-min no-show with check-in.
- AAU library rooms are booked via open-source **MRBS** (https://ub-cgi.aau.at/MRBS/prodsys/eng/) in 30-min slots: Groupwork rooms Z.3.04a (12 people), Z.2.11b (15), Smart Boxes 1–4 (2–4 people; Smart Box 3 barrier-free).
- Lost items most often: bottles, keys, ID cards, phones, earbuds, chargers, umbrellas. Austrian ABGB §§390–391: items worth more than €10 go to the Fundbehörde (national database fundamt.gv.at).
- Privacy: GDPR + Austrian DSG on image processing; ArbVG §96 (works council) for staff monitoring; EU AI Act Art. 5(1)(f) bans emotion recognition in education/workplaces.
- Energy: occupancy-based control saves 30–40% (studies up to 80%). Klagenfurt district heat is ~90% renewable, so pitch kWh/€/space saved, not just CO₂.


## ⭐ LIVE LAB, CONFIRMED from Infineon's official docs (Claude 19:40). Source: `infineon_docs/live-lab/*.pdf` (text versions *.txt next to them)
- **Two cameras**: Cam 1 = whole kit + the **Vision Simulation Display (Display 2)**; Cam 2 = the board's 4.3" 800×480 display.
- **🎥 Vision Simulation Display = REAL camera input.** Display 2 sits in front of the EVK's USB camera and shows **your browser webcam feed (or media)**. The EVK camera films it, so the board's camera + NPU process what YOU show on your webcam, live. Used by the Hand Gesture, Face ID and Rock-Paper-Scissors demos. → **Person/object detection on a real live feed is possible; no simulation needed.** (A virtual webcam such as OBS can feed a prepared video.)
- **🎤 Speaker + mic bridge.** Audio from your browser plays from a lab speaker next to the EVK, so the EVK mics hear you (the Music Player demo does wake word "Ok Infineon" this way). A lab mic sends the EVK's speaker sound back to the browser. → **Voice commands and spoken replies are real remotely.**
- **📱 A mobile phone** is integrated for Wi-Fi + BLE apps, with a live "Mobile Stream" view.
- **🖥 Remote Windows PC** ("Developer Workspace") with ModusToolbox, DEEPCRAFT Studio, VS Code, Tera Term (**board UART = COM4 KitProg3, 115200 8N1**), Audacity. **We CAN write, build and flash our own firmware.** You can upload files to the PC (`C:\Users\DELL\AppData\Local\Programs\Imagimob Studio\USER_UPLOADED_FILE\`).
- **📶 Wi-Fi:** a dedicated configurable Wi-Fi network for the board. Steps: VS Code → `wifi_connect.bat` (set SSID/password + the PC's Wi-Fi IP from `ipconfig`) → run `tcp_server.py` on the PC. → **The board can talk TCP/MQTT to the lab PC.** A Python bridge on the lab PC can relay to the internet [internet egress from the PC: assumed, not yet tested].
- **🎛 Remote board controls:** USER BTN1 (SW2), USER BTN2 (SW4), XRES reset, boot switch, D2-D3 short, **potentiometer 0–1.8 V (ADC)**, power cycle. ⚠️ **CAPSENSE is NOT listed as remotely operable** (no robot finger), and nobody can touch the touchscreen.
- **⚡ Power graphs:** 1V8 (J26) + 3V3 VBAT_MCU (J25) live V/I/P, **downloadable as PNG/CSV**.
- **Session:** booking via "Reserve for Later"; 2 boards for all teams; max 1 h per booking (Discord).
- **Supported examples in the lab (official list) include:** hello-world, empty-app, LVGL demo, smartwatch, cpu-vs-gpu, RLAD, vglite, **rock-paper-scissors**, **ml-aihub-deploy-vision ("Deploy Vision")**, **ml-deepcraft-deploy-vision**, deepcraft data-collection / deploy-audio / deploy-motion / deploy-ready-model / profiler, **mains-powered-local-voice (special case)**, **voice-assistant-deploy**, BLE FindMe / Hello Sensor / **Multi-Beacon** / Peripheral Privacy / Sensorhub / ESS / CAPSENSE-buttons-slider, **Wi-Fi TCP/UDP client+server, secure TCP, HTTPS client/server, MQTT (lab-capable)**, ADC, GPIO, UART DMA, IPC pipes/semaphore, PDM-PCM, RTC wakeup, IMU BMI270, sensor-hub acquisition, PSA crypto and other security examples. NOT supported: anything needing two kits, Avnet boards, Ethernet.
- **Out-of-box demos to show the jury how the lab works:** Carousel, Music Player (voice), Vision Hand Gesture, Vision Face ID, Video Player (SD card), Rock-Paper-Scissors.
- **Local copies of 60+ official code examples** are in `infineon_docs/code-examples/<category>/*.zip`, with app notes in `application-notes/`, board docs in `board/`, chip docs in `chip/`, tools in `tools/`. Start with `infineon_docs/README.md`.

## Corrections (append below)
- [Claude 18:55] Discord confirms: build via the **Infineon Live Lab**, only **2 boards** for all teams, max **1 h** per booking. The Live Lab has: display livestream, webcam, Mobile App Display (BLE phone), UART console, **Interactive CLI**, **Python console**, 1V8/3V3 **power-rail graphs**, and a **Developer Workspace (ModusToolbox)** where example files can be edited and programmed. See `DISCORD_INFO.md`.
