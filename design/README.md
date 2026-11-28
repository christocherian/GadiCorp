# `design/`: 800×480 door card spec and embedded C assets (v1.2)

Pixel-exact visual spec, PNG assets, 800×480 Cam 2 previews and ready-to-compile C headers for `KIT_PSE84_EVAL` (`mtb-example-psoc-edge-ml-aihub-deploy-vision`, `lcd_task.c` / `ifx_gui_render.h`). v1.2 = the **seven door colours** of CONTRACTS §11.2 (green / yellow / red / purple + grey / amber / coral overlays), each with its own **border pattern, icon shape and word**, plus the Sound Key result banners and the sync-stale badge.

## Contents
- `door_card_spec.md`: the spec (layout grid, colour table with contrast ratios, sub-lines per case, border pattern rules, Sound Key banners, footer honesty badges, the C API). **Start with its "What changed from v1.0" box.**
- `generate_assets.py`: the single table of truth → every PNG, both C headers and all previews. It asserts WCAG AA contrast (≥ 4.5:1) for every fill/text pair and ASCII-only strings (≤ 33 chars) for `font_16x36`.
- `png_to_c.py`: PNG → C arrays (`--format rgb565` or `bgra8888`, `--stride-align`).
- `assets/`: `icon_c_<colour>.png` ×7 (new), `icon_<state>.png` ×11 (v1.0 names, v1.2 colours), 4 desk pictograms (coral + hatched zone), the QR code.
- `generated/handover_card_palette.h`: `CARD_COLOR_STYLES` (new), `card_color_from_name()`, `CARD_SUBLINES`, `CARD_KEY_BANNERS`, `CARD_STATE_STYLES` (v1.0 fields kept + `default_color`), border enum (v1.0 values 0..4 unchanged; `DOTTED`, `CORNERS` appended).
- `generated/handover_assets_rgb565.h`: `uint16_t` arrays, **16-bit 5-6-5 with red in the high bits**, which VGLite calls **`VG_LITE_BGR565`** (Vivante names channels from the LSB). Same bits as `ifx_pixel_RGB888_to_RGB565()`.
- `generated/handover_assets_bgra8888.h`: optional 32 bpp, 64-byte stride for a VGLite hardware blit.
- `previews/`: one 800×480 PNG per case + `all_colours.png` contact sheet.

## Run (Windows PowerShell, from the workspace root)
```powershell
.\.venv\Scripts\python -m pip install pillow qrcode        # once
.\.venv\Scripts\python design\generate_assets.py           # regenerate PNGs, headers, previews
.\.venv\Scripts\python design\png_to_c.py design\assets\qr_z211b.png -o design\generated\qr_custom.h --format rgb565
```

## Hand-off to firmware
The firmware keeps its own copy in `firmware/app/proj_cm55/source/handover/`. Copy both `generated/handover_card_palette.h` and `generated/handover_assets_rgb565.h` together (the palette header now includes `<string.h>` for `card_color_from_name()`). Old code that only uses `CARD_STATE_STYLES` + the `asset_icon_<state>` names still compiles and now shows the v1.2 default colour per state; drawing from the board's live `color` needs the small renderer change sketched in `door_card_spec.md` §8 (and the DESK_CHECK hint row must say BTN2).
