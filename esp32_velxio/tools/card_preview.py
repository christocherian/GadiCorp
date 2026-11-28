"""Rasterise the door-card SVGs written by the host tests (tests/out/cards/*.svg) to PNG previews.

    python esp32_velxio/tools/card_preview.py      -> tests/out/cards/*.png (+ contact.png)

Approximation only: the board draws text with the Adafruit-GFX 6x8 font; here PIL's default font
is scaled to the same box. Rectangles are exact.
"""
from __future__ import annotations

import glob
import os
import re

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
CARDS = os.path.join(os.path.dirname(HERE), "tests", "out", "cards")
RECT = re.compile(r'<rect x="(-?\d+)" y="(-?\d+)" width="(\d+)" height="(\d+)" fill="#([0-9a-f]{6})"/>')
TEXT = re.compile(r'<text x="(-?\d+)" y="(-?\d+)" font-family="monospace" font-size="(\d+)" textLength="(\d+)" fill="#([0-9a-f]{6})">(.*?)</text>')


def render(svg: str) -> Image.Image:
    im = Image.new("RGB", (320, 240), (0, 0, 0))
    d = ImageDraw.Draw(im)
    for line in open(svg, encoding="utf-8"):
        m = RECT.search(line)
        if m:
            x, y, w, h = (int(v) for v in m.groups()[:4])
            d.rectangle([x, y, x + w - 1, y + h - 1], fill="#" + m.group(5))
            continue
        m = TEXT.search(line)
        if m:
            x, y, fs, tl = (int(v) for v in m.groups()[:4])
            txt = m.group(6).replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
            size = fs // 8
            font = ImageFont.load_default(size=max(6, int(fs * 1.05)))
            d.text((x, y - 7 * size), txt, fill="#" + m.group(5), font=font)
    return im


def main() -> int:
    files = sorted(glob.glob(os.path.join(CARDS, "*.svg")))
    ims = []
    for f in files:
        im = render(f)
        im.save(f[:-4] + ".png")
        ims.append(im)
        print(os.path.basename(f)[:-4] + ".png")
    if ims:
        cols = 3
        rows = (len(ims) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * 330, rows * 250), (40, 40, 40))
        for i, im in enumerate(ims):
            sheet.paste(im, ((i % cols) * 330 + 5, (i // cols) * 250 + 5))
        sheet.save(os.path.join(CARDS, "contact.png"))
        print("contact.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
