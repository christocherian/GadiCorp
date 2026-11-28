#!/usr/bin/env python3
"""
Convert PNG image(s) into C static const arrays for PSOC Edge E84 (VGLite / ifx_gui_render).

Formats supported:
  - rgb565   : 16-bit MSB R5-G6-B5 LSB (matches Vivante VG_LITE_BGR565 & ifx_pixel_RGB888_to_RGB565)
  - bgra8888 : 32-bit 0xAARRGGBB little-endian B,G,R,A bytes (matches VG_LITE_BGRA8888)

Usage (Windows PowerShell):
  python design/png_to_c.py design/assets -o design/generated/handover_assets_rgb565.h --format rgb565
  python design/png_to_c.py design/assets -o design/generated/handover_assets_bgra8888.h --format bgra8888
"""

from __future__ import annotations

import argparse
import os
import re
from pathlib import Path
from typing import Iterable, List

from PIL import Image


def sanitize_c_ident(name: str) -> str:
    ident = re.sub(r"[^0-9A-Za-z_]", "_", name).lower()
    if ident and ident[0].isdigit():
        ident = "img_" + ident
    return ident


def rgb888_to_rgb565(r: int, g: int, b: int) -> int:
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def rgba8888_to_bgra8888_u32(r: int, g: int, b: int, a: int) -> int:
    # Little-endian uint32_t layout in memory: byte0=B, byte1=G, byte2=R, byte3=A
    return ((a & 0xFF) << 24) | ((r & 0xFF) << 16) | ((g & 0xFF) << 8) | (b & 0xFF)


def alpha_composite_on_bg(img: Image.Image, bg_rgb: tuple[int, int, int]) -> Image.Image:
    rgba = img.convert("RGBA")
    bg = Image.new("RGBA", rgba.size, (*bg_rgb, 255))
    return Image.alpha_composite(bg, rgba).convert("RGB")


def convert_image_to_c(
    png_path: Path,
    fmt: str,
    stride_align: int,
    bg_rgb: tuple[int, int, int],
) -> str:
    ident = sanitize_c_ident(png_path.stem)
    img = Image.open(png_path)
    w, h = img.size

    if fmt == "rgb565":
        rgb = alpha_composite_on_bg(img, bg_rgb)
        bpp = 2
        row_bytes = w * bpp
        aligned_row_bytes = ((row_bytes + stride_align - 1) // stride_align) * stride_align if stride_align > 1 else row_bytes
        padded_w = aligned_row_bytes // bpp
        values: List[int] = []
        pixels = rgb.load()
        for y in range(h):
            for x in range(padded_w):
                if x < w:
                    r, g, b = pixels[x, y]
                    values.append(rgb888_to_rgb565(r, g, b))
                else:
                    values.append(0)
        c_type = "uint16_t"
        hex_fmt = "0x{:04X}"
        per_line = 12
        vg_fmt_comment = "16-bit 5-6-5, red in bits 15..11 = VGLite enum VG_LITE_BGR565 (same as ifx_pixel_RGB888_to_RGB565)"
    elif fmt == "bgra8888":
        rgba = img.convert("RGBA")
        bpp = 4
        row_bytes = w * bpp
        aligned_row_bytes = ((row_bytes + stride_align - 1) // stride_align) * stride_align if stride_align > 1 else row_bytes
        padded_w = aligned_row_bytes // bpp
        values = []
        pixels = rgba.load()
        for y in range(h):
            for x in range(padded_w):
                if x < w:
                    r, g, b, a = pixels[x, y]
                    values.append(rgba8888_to_bgra8888_u32(r, g, b, a))
                else:
                    values.append(0)
        c_type = "uint32_t"
        hex_fmt = "0x{:08X}"
        per_line = 8
        vg_fmt_comment = "VG_LITE_BGRA8888 (uint32_t 0xAARRGGBB LE -> B,G,R,A bytes)"
    else:
        raise ValueError(f"Unsupported format: {fmt}")

    lines: List[str] = [
        f"/* Asset: {png_path.name} ({w}x{h}, stride={aligned_row_bytes} B, {vg_fmt_comment}) */",
        f"#define ASSET_{ident.upper()}_WIDTH   ({w}U)",
        f"#define ASSET_{ident.upper()}_HEIGHT  ({h}U)",
        f"#define ASSET_{ident.upper()}_STRIDE  ({aligned_row_bytes}U)",
        f"static const {c_type} asset_{ident}_{fmt}[{len(values)}] = {{",
    ]
    for i in range(0, len(values), per_line):
        chunk = ", ".join(hex_fmt.format(v) for v in values[i : i + per_line])
        lines.append(f"    {chunk},")
    lines.append("};")
    lines.append("")
    return "\n".join(lines)


def collect_pngs(inputs: Iterable[str]) -> List[Path]:
    files: List[Path] = []
    for raw in inputs:
        p = Path(raw)
        if p.is_dir():
            files.extend(sorted(p.glob("*.png")))
        elif p.is_file() and p.suffix.lower() == ".png":
            files.append(p)
    return files


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert PNG assets to C arrays for PSOC Edge E84.")
    parser.add_argument("inputs", nargs="+", help="PNG file(s) or directory containing PNGs")
    parser.add_argument("-o", "--output", required=True, help="Output .h file path")
    parser.add_argument("--format", choices=["rgb565", "bgra8888"], default="rgb565")
    parser.add_argument(
        "--stride-align",
        type=int,
        default=1,
        help="Row byte alignment (1 for packed CPU blit, 64 for VGLite vg_lite_buffer_t)",
    )
    parser.add_argument(
        "--bg",
        default="0F172A",
        help="Hex RGB background for alpha compositing in rgb565 mode (default: 0F172A)",
    )
    args = parser.parse_args()

    bg_hex = args.bg.lstrip("#")
    bg_rgb = (int(bg_hex[0:2], 16), int(bg_hex[2:4], 16), int(bg_hex[4:6], 16))
    pngs = collect_pngs(args.inputs)
    if not pngs:
        raise SystemExit("No PNG files found.")

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    guard = sanitize_c_ident(out_path.name).upper() + "_"

    header_parts = [
        f"/* Auto-generated by design/png_to_c.py — format={args.format}, align={args.stride_align} */",
        f"#ifndef {guard}",
        f"#define {guard}",
        "",
        "#include <stdint.h>",
        "",
        "/* Pixel format (rgb565 mode): one uint16_t per pixel, R in bits 15..11, G in 10..5, B in 4..0.",
        " * VGLite calls this VG_LITE_BGR565 (Vivante lists channels from the LSB), so the header file name says",
        " * rgb565 while the vg_lite_buffer_t format enum is VG_LITE_BGR565. Rows are packed unless --stride-align. */",
        "",
    ]
    total_bytes = 0
    for png in pngs:
        block = convert_image_to_c(png, args.format, args.stride_align, bg_rgb)
        header_parts.append(block)
        img = Image.open(png)
        bpp = 2 if args.format == "rgb565" else 4
        row_bytes = img.width * bpp
        aligned = ((row_bytes + args.stride_align - 1) // args.stride_align) * args.stride_align if args.stride_align > 1 else row_bytes
        total_bytes += aligned * img.height

    header_parts.append(f"/* Total immutable asset size in QSPI XIP .rodata: {total_bytes} bytes ({total_bytes / 1024:.1f} KB) */")
    header_parts.append(f"#endif /* {guard} */")
    header_parts.append("")

    out_path.write_text("\n".join(header_parts), encoding="utf-8")
    print(f"Wrote {out_path} ({len(pngs)} assets, {total_bytes} bytes / {total_bytes / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
