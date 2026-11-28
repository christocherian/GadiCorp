"""Synthetic demo scenes for the Velxio camera + the host tests (no people's photos, no names).

    python esp32_velxio/tools/make_demo_images.py

Writes esp32_velxio/demo_images/<scene>.png and .jpg (320x240, what you upload as the Velxio
camera image) and esp32_velxio/tests/frames/<scene>.pgm (160x120 luma after a JPEG round trip,
what the host tests feed into the same C adapter the board runs).

Scenes (the desks sit exactly in the adapter's desk zones, hx_vision.c):
  empty      the room, nobody, desks clear        -> presence none
  person     a person sitting at the centre desk  -> presence person
  umbrella   empty room + an umbrella on the window desk -> none + window-desk change
  dim        empty room, lights dimmed to 70 %    -> none (exposure compensation)
  moved      empty room, camera turned 40 px      -> global change (no valid inference)
"""
from __future__ import annotations

import io
import os

from PIL import Image, ImageDraw, ImageEnhance

HERE = os.path.dirname(os.path.abspath(__file__))
ESP = os.path.dirname(HERE)
OUT_IMG = os.path.join(ESP, "demo_images")
OUT_PGM = os.path.join(ESP, "tests", "frames")
W, H = 320, 240

# desk rectangles in 320x240 pixels = the adapter's zones (grid 40x30, 8 px per cell here):
# window cells x 1..13, center 14..26, door 27..39, rows 22..30
DESKS = {"window": (8, 176, 104, 240), "center": (112, 176, 208, 240), "door": (216, 176, 312, 240)}


def room() -> Image.Image:
    im = Image.new("RGB", (W, H), (200, 196, 188))
    d = ImageDraw.Draw(im)
    for y in range(0, 150):  # wall gradient
        c = 214 - y // 6
        d.line([(0, y), (W, y)], fill=(c, c - 4, c - 12))
    d.rectangle([0, 150, W, H], fill=(120, 118, 112))          # floor
    for x in range(0, W, 24):                                   # floor tiles
        d.line([(x, 150), (x - 30, H)], fill=(98, 96, 92), width=2)
    for i, x in enumerate(range(124, 236, 14)):                 # bookshelf with coloured spines
        d.rectangle([x, 34 + (i % 3) * 4, x + 10, 74], fill=[(150, 40, 40), (40, 90, 150), (200, 170, 60), (60, 120, 70)][i % 4])
    d.rectangle([120, 74, 240, 80], fill=(110, 80, 50))
    d.rectangle([120, 30, 240, 34], fill=(110, 80, 50))
    for y in range(96, 140, 8):                                 # striped poster
        d.rectangle([150, y, 214, y + 3], fill=(60, 60, 70))
    d.rectangle([14, 20, 110, 110], fill=(170, 205, 235))       # window
    d.line([(62, 20), (62, 110)], fill=(240, 240, 240), width=3)
    d.line([(14, 65), (110, 65)], fill=(240, 240, 240), width=3)
    d.rectangle([250, 30, 300, 150], outline=(90, 70, 50), width=4)  # door
    d.ellipse([288, 88, 296, 96], fill=(60, 60, 60))
    for (x0, y0, x1, y1) in DESKS.values():                     # desks
        d.rectangle([x0, y0, x1, y1], fill=(168, 128, 86))
        d.rectangle([x0, y0, x1, y0 + 5], fill=(190, 150, 104))
    return im


def person(im: Image.Image) -> Image.Image:
    im = im.copy()
    d = ImageDraw.Draw(im)
    d.ellipse([140, 52, 180, 96], fill=(222, 184, 150))          # head
    d.rounded_rectangle([122, 96, 198, 182], radius=14, fill=(40, 60, 110))  # torso (dark top)
    d.rectangle([108, 150, 126, 180], fill=(40, 60, 110))       # arms on the desk edge
    d.rectangle([194, 150, 212, 180], fill=(40, 60, 110))
    return im


def umbrella(im: Image.Image) -> Image.Image:
    im = im.copy()
    d = ImageDraw.Draw(im)
    d.polygon([(16, 214), (92, 196), (96, 210), (20, 228)], fill=(24, 28, 60))  # folded canopy
    d.line([(92, 203), (100, 200)], fill=(180, 30, 40), width=5)                 # handle
    d.arc([94, 192, 104, 206], 270, 90, fill=(180, 30, 40), width=4)
    return im


def scenes() -> dict[str, Image.Image]:
    base = room()
    shifted = Image.new("RGB", (W, H), (120, 118, 112))
    shifted.paste(base.crop((40, 0, W, H)), (0, 0))
    return {
        "empty": base,
        "person": person(base),
        "umbrella": umbrella(base),
        "dim": ImageEnhance.Brightness(base).enhance(0.7),
        "moved": shifted,
    }


def to_pgm(im: Image.Image) -> bytes:
    """What the board sees: JPEG (as the emulated OV2640 delivers it), decoded at 1/2 scale, luma."""
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=70)
    buf.seek(0)
    g = Image.open(buf).convert("RGB").resize((160, 120), Image.BOX).convert("L")
    return b"P5\n160 120\n255\n" + g.tobytes()


def main() -> int:
    os.makedirs(OUT_IMG, exist_ok=True)
    os.makedirs(OUT_PGM, exist_ok=True)
    for name, im in scenes().items():
        im.save(os.path.join(OUT_IMG, name + ".png"))
        im.save(os.path.join(OUT_IMG, name + ".jpg"), quality=85)
        with open(os.path.join(OUT_PGM, name + ".pgm"), "wb") as fh:
            fh.write(to_pgm(im))
        print(f"{name}: demo_images/{name}.png|.jpg + tests/frames/{name}.pgm")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
