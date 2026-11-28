"""Pack the sketch for Velxio: a Wokwi-format project zip (code + circuit + libraries) and a flat
folder for manual copy/paste.

    python esp32_velxio/tools/make_velxio_bundle.py --topic-prefix 0e21af9550117d7e

Writes esp32_velxio/velxio_bundle/handover_xiao_velxio.zip and esp32_velxio/velxio_bundle/files/.
Velxio: open the XIAO ESP32-S3 Sense simulator -> the "open project" icon above the file tree ->
pick the zip (Velxio imports Wokwi zips: diagram.json + sketch.ino + .c/.h/.cpp + libraries.txt;
its importer flattens folders, so everything here is flat).

The zip NEVER contains sk_room_key.h (the secret room key). With --topic-prefix the bundle's copy
of hx_config.h gets your prefix (the source file is not changed).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ESP = os.path.dirname(HERE)
SKETCH = os.path.join(ESP, "handover_xiao")
OUT = os.path.join(ESP, "velxio_bundle")
CODE_EXT = (".c", ".h", ".cpp", ".ino")
NEVER = {"sk_room_key.h"}
# Velxio's library resolver scans every #include line, even inside "#if 0" blocks, so bundling the
# optional TFLM file pulls in the TensorFlowLite_ESP32 library, which does not build on Velxio's
# current ESP-IDF (portTICK_RATE_MS / gpio_pad_select_gpio errors, seen in a real Velxio compile on
# Sat 28 Nov). Leave it out unless --with-tflm is given.
OPTIONAL_TFLM = "hx_tflm_person.cpp"
LIBRARIES = ["PubSubClient", "Adafruit ILI9341", "Adafruit GFX Library", "Adafruit BusIO"]

# Velxio board kind of the XIAO ESP32-S3 Sense (from its URLs: /docs/boards/reference/
# xiao-esp32s3-sense/; confirmed Sat 28 Nov: Velxio's import recognised it, README §5). If a later
# Velxio says "No board recognised": place the board yourself; the wires name the same part id (README).
BOARD_TYPE = "board-velxio-xiao-esp32s3-sense"
BOARD_ID = "xiao-esp32s3-sense"


def diagram(with_pot: bool) -> dict:
    b = BOARD_ID
    parts = [
        {"type": BOARD_TYPE, "id": b, "top": 0, "left": 0, "attrs": {}},
        {"type": "wokwi-ili9341", "id": "tft1", "top": -60, "left": 260, "rotate": 90, "attrs": {}},
        {"type": "wokwi-pushbutton", "id": "btn1", "top": 230, "left": 40, "attrs": {"color": "blue", "label": "BTN1 still here"}},
        {"type": "wokwi-pushbutton", "id": "btn2", "top": 230, "left": 150, "attrs": {"color": "green", "label": "BTN2 desk ok"}},
        {"type": "wokwi-resistor", "id": "r1", "top": 140, "left": -120, "attrs": {"value": "220"}},
        {"type": "wokwi-led", "id": "led1", "top": 80, "left": -170, "attrs": {"color": "red"}},
    ]
    c = [
        ["tft1:VCC", f"{b}:3V3", "red", []],
        ["tft1:GND", f"{b}:GND", "black", []],
        ["tft1:CS", f"{b}:D1", "blue", []],
        ["tft1:RST", f"{b}:D2", "orange", []],
        ["tft1:D/C", f"{b}:D3", "green", []],
        ["tft1:SCK", f"{b}:D8", "yellow", []],
        ["tft1:MISO", f"{b}:D9", "purple", []],
        ["tft1:MOSI", f"{b}:D10", "cyan", []],
        ["tft1:LED", f"{b}:3V3", "red", []],
        ["btn1:1.l", f"{b}:D4", "blue", []],
        ["btn1:2.l", f"{b}:GND", "black", []],
        ["btn2:1.l", f"{b}:D5", "green", []],
        ["btn2:2.l", f"{b}:GND", "black", []],
        ["r1:1", f"{b}:D6", "orange", []],
        ["r1:2", "led1:A", "orange", []],
        ["led1:C", f"{b}:GND", "black", []],
    ]
    if with_pot:
        parts.append({"type": "wokwi-potentiometer", "id": "pot1", "top": 230, "left": 260, "attrs": {}})
        c += [["pot1:VCC", f"{b}:3V3", "red", []], ["pot1:GND", f"{b}:GND", "black", []],
              ["pot1:SIG", f"{b}:D0", "gold", []]]
    return {"version": 1, "author": "HANDOVER", "editor": "wokwi", "parts": parts, "connections": c}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--topic-prefix", help="written into the bundle's hx_config.h (16 hex from --new-topic-prefix)")
    ap.add_argument("--with-pot", action="store_true", help="add a potentiometer on D0 (sets HX_PIN_POT 1)")
    ap.add_argument("--with-tflm", action="store_true",
                    help=f"also bundle the optional {OPTIONAL_TFLM} (needs HX_USE_TFLM 1 + a model; unverified)")
    a = ap.parse_args(argv)
    if a.topic_prefix and not re.fullmatch(r"[A-Za-z0-9_-]{4,40}", a.topic_prefix):
        print("error: --topic-prefix must be 4..40 of [A-Za-z0-9_-] (use --new-topic-prefix of the bridge)", file=sys.stderr)
        return 2

    files: dict[str, str] = {}
    for name in sorted(os.listdir(SKETCH)):
        if name in NEVER or not name.endswith(CODE_EXT):
            continue
        if name == OPTIONAL_TFLM and not a.with_tflm:
            continue
        text = open(os.path.join(SKETCH, name), encoding="utf-8").read()
        if name == "hx_config.h":
            if "HX_USE_ROOM_KEY_HEADER 1" in text:
                print("note: HX_USE_ROOM_KEY_HEADER is 1 but sk_room_key.h is never bundled; add it in Velxio yourself")
            if a.topic_prefix:
                text = re.sub(r'#define HX_TOPIC_PREFIX "[^"]*"', f'#define HX_TOPIC_PREFIX "{a.topic_prefix}"', text)
            if a.with_pot:
                text = re.sub(r"#define HX_PIN_POT -1", "#define HX_PIN_POT 1", text)
        if name == "handover_xiao.ino":
            name = "sketch.ino"  # Velxio/Wokwi main sketch name
        files[name] = text

    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    flat = os.path.join(OUT, "files")
    os.makedirs(flat)
    for name, text in files.items():
        with open(os.path.join(flat, name), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    dj = json.dumps(diagram(a.with_pot), indent=2)
    libs = "# Wokwi Library List\n" + "\n".join(LIBRARIES) + "\n"
    with open(os.path.join(OUT, "diagram.json"), "w", encoding="utf-8") as fh:
        fh.write(dj)
    zpath = os.path.join(OUT, "handover_xiao_velxio.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("diagram.json", dj)
        z.writestr("libraries.txt", libs)
        z.writestr("wokwi-project.txt", "HANDOVER door host - XIAO ESP32-S3 Sense (Velxio)\n")
        for name, text in files.items():
            z.writestr(name, text)
    print(f"wrote {os.path.relpath(zpath, ESP)} ({len(files)} code files + diagram.json + libraries.txt)")
    print("prefix: " + (a.topic_prefix or "CHANGE_ME (edit hx_config.h in Velxio, or re-run with --topic-prefix)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
