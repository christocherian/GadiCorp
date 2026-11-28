# Official info from the event Discord (read Fri 27 Nov ~18:55 by Claude)

## #infineon-challenge-info (official, posted 18:19)
**Infineon Challenge: Smart Campus Room Assistant**
> A room is booked, but nobody is inside. A student looking for a place to work needs to know whether it's free. Elsewhere on the same floor, someone is trying to find an item they lost. Your challenge is to build an interactive assistant that helps students or staff solve one of these everyday problems in shared campus spaces.
> These problems are just examples. **Feel free to come up with your own problem related to shared campus rooms!**
> **Choose one practical scenario** and build your assistant around it using the Infineon PSOC™ Edge E84 board **via the Infineon Live Lab**. You could help someone find an available room, spot a ghost booking, or locate a lost item. For a ghost booking, for example, the reservation and the actual occupancy tell different stories. **What could someone learn by interacting with your assistant?**
> In your demo, take us through the whole scenario. **Start with the problem the person faces, show how they use the assistant, and demonstrate how it helps them resolve it.** Show one scenario working end to end with the board. You can use remote hardware and simulated signals.

**Getting started:** create an account at infineon.com → log in to the Live Lab: https://infineon-live-lab.tenxerlabs.com/app/psoc-edge-e84

**⚠️ Boards: only TWO boards exist for ALL teams.** One team per board. If none is free, reserve a slot with the platform's booking system. **Max 1 consecutive hour per booking.**

Judging: Creativity 10 / User interaction 10 / Use of the board 10 (see JUDGING_CRITERIA.md). Infineon tech support on Discord: Mohankrishna, Rithick, Arjun.

**Official documentation:** https://transfer.it/t/j9oB0zRxiZKa → "Infineon Board Documentation.zip" (762 MB).

## #hackathon-updates / #help-desk
- **Teams of 2–4 people. Everyone must be checked in at the event.** The captain submits one registration form per team using members' Luma emails.
- Pizza at the Nexus at 18:30 (Fri).
- Open question in #infineon-challenge (moonlyloo, 16:36): "What are the board booking rules on the presentation day?" → **NOT answered yet.**

## Infineon Live Lab page (looked at without plugging in, so no board was used)
Panels on the page: **EVK Display Livestream** (the board's screen streamed to the browser) · **Live Stream** (webcam on the board) · **Mobile App Display** (a phone in the lab, e.g. for BLE apps) · **Console Output** (UART) · **Interactive CLI** (type commands to the board) · **Python Console** · **Live Parameters** · **1V8 + 3V3 MCU power-rail graphs** (live current) · Progress / Detailed Log · Lab Setup photo · Resources (App Notes, Datasheets & Schematics, Live Lab Docs, User Guides, Whitepapers) · TenXer "Knowledge Assistant" chatbot.
Features: **Application Demos** and **Developer Workspace (ModusToolbox™)**.
LiveBench objectives listed: Blink LED, Hello World, Bluetooth Find Me, Battery Server, Headset Speaker; "**Make live changes to example files → program the updated files onto the board → validate instantly**"; power profiling.
→ So we CAN edit and program code in the browser workspace. It's unclear whether we can create our own project or only edit the provided examples. Sessions auto-expire.

## Implications (facts, not a plan)
- Board time is scarce: about 2 boards shared by maybe 15–30 teams, 1 h per slot. Almost all development must happen against a simulator. Book slots early.
- The jury will most likely see the board through the Live Lab (display livestream + webcam + console + power graph). Nobody can physically touch the board, so inputs come through the Interactive CLI / Python console / BLE phone / network, if the board has internet.


## UPDATE Fri 19:48 (#infineon-challenge-info, tybiriukov)
Most Live Lab slots are booked, so teams may **alternatively use the Seeed XIAO ESP32-S3 Sense via the free Velxio online simulator** (https://velxio.dev/xiao-esp32s3-sense-simulator/). "The focus remains on innovation, solving the problem and demonstrating a working end-to-end solution. Simulated sensor signals are also accepted." Velxio facts (velxio.dev docs): the camera is fed from a webcam or an uploaded/synthetic image; the PDM mic is fed from the browser microphone (I2S PDM RX, CLK GPIO42, DATA GPIO41, 16 kHz); Wi-Fi with NAT to the internet (sockets/HTTP/MQTT work; localhost/LAN needs the paid gateway); Arduino C++ / MicroPython / ESP-IDF 5.5; Arduino libraries from the registry + .zip upload; displays SSD1306/ILI9341/GC9A01; free runs are time-capped; no account needed.
