#!/usr/bin/env python3
"""
HANDOVER door card assets, v1.2 (CONTRACTS §11.2 colours, §12 wording).

Generates, from one table of truth:
  assets/      PNGs: 7 colour icons (icon_c_<colour>), 10 state icons (legacy names, v1.2 colours),
               4 desk pictograms (coral zone highlight), the QR code
  generated/   handover_card_palette.h  (colour styles, state defaults, sub-lines, key banners, LED map)
               handover_assets_rgb565.h (16-bit 5-6-5, red in the high bits = VG_LITE_BGR565)
               handover_assets_bgra8888.h (optional, 64-byte stride for a VGLite blit)
  previews/    800x480 mock-ups of every colour + key variants, and all_colours.png (contact sheet)

Run from the workspace root:
  .venv\\Scripts\\python design\\generate_assets.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Dict, Tuple

import qrcode
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
ASSETS_DIR = ROOT / "assets"
GEN_DIR = ROOT / "generated"
PREVIEWS_DIR = ROOT / "previews"

DARK = "#0F172A"
FOOTER = "#1E293B"
W, H, BORDER = 800, 480, 12


def hex_to_rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def rgb565(h: str) -> int:
    """16-bit 5-6-5 with red in bits 15..11 (VGLite enum VG_LITE_BGR565)."""
    r, g, b = hex_to_rgb(h)
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def bgra8888(h: str, a: int = 0xFF) -> int:
    r, g, b = hex_to_rgb(h)
    return (a << 24) | (r << 16) | (g << 8) | b


def contrast(a: str, b: str) -> float:
    def lum(h: str) -> float:
        out = []
        for c in hex_to_rgb(h):
            c = c / 255
            out.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
        return 0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2]
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# ------------------------------------------------------------------------------------------------
# The table of truth: CONTRACTS §11.2 colours. Never colour alone: each has a border pattern, an
# icon shape and a word (DE big / EN small). Words are ASCII-safe for the stock font_16x36.
#  name     bg         fg       border     border_alt  pattern    DE word           EN word          LED
COLOURS = [
    ("green",  "#15803D", "#FFFFFF", "#4ADE80", DARK,      "SOLID",   "FREI",           "FREE",           "green solid"),
    ("yellow", "#FACC15", "#0F172A", "#FEF08A", DARK,      "DASHED",  "BALD BELEGT",    "STARTING SOON",  "yellow solid"),
    ("red",    "#B91C1C", "#FFFFFF", "#FCA5A5", DARK,      "DOUBLE",  "BELEGT",         "OCCUPIED",       "red solid"),
    ("purple", "#7E22CE", "#FFFFFF", "#D8B4FE", DARK,      "CORNERS", "NICHT ABGEHOLT", "UNCLAIMED",      "magenta solid"),
    ("grey",   "#475569", "#FFFFFF", "#CBD5E1", DARK,      "DOTTED",  "PRUEFE",         "CHECKING",       "dim white"),
    ("amber",  "#F59E0B", "#0F172A", "#F59E0B", DARK,      "STRIPED", "KLAEREN",        "PLEASE RESOLVE", "amber slow blink 1 Hz"),
    ("coral",  "#FB7185", "#0F172A", "#FB7185", "#FFFFFF", "PULSING", "TISCH PRUEFEN",  "CHECK DESK",     "red/white fast flash 2 Hz"),
]
COLOUR = {c[0]: c for c in COLOURS}

# Legacy per-state table (the firmware renderer indexes it by state name). v1.2 default colour per
# state; the board's live `color` (derived per §11.2) overrides it via CARD_COLOR_STYLES.
#  state            colour    icon                 sub-line key
STATE_DEFAULTS = [
    ("CHECKING",       "grey",   "icon_checking",    "grey_checking"),
    ("FREE",           "green",  "icon_free",        "green_free"),
    ("IN_USE",         "red",    "icon_in_use",      "red_in_use"),
    ("BOOKED_HELD",    "yellow", "icon_booked",      "yellow_grace"),
    ("OFFERED",        "purple", "icon_offered",     "purple_offered"),
    ("LENT",           "red",    "icon_lent",        "red_lent"),
    ("RETURN_NOTICE",  "red",    "icon_return",      "red_return"),
    ("HANDOVER_CHECK", "amber",  "icon_handover",    "amber_handover"),
    ("DESK_CHECK",     "coral",  "icon_desk_alert",  "coral_desk_window"),
    ("OWNER_READY",    "red",    "icon_owner_ready", "red_owner_ready"),
    ("ECO",            "green",  "icon_eco",         "green_eco"),
]

# Sub-lines (zone 2, line 1 DE / line 2 EN). <= 33 chars (font_16x36 at 16 px in 544 px). %s = HH:MM.
SUBLINES = [
    ("green_free",        "Frei - jetzt buchbar",            "Free - bookable now"),
    ("green_eco",         "Frei - Energiesparmodus",         "Free - eco standby"),
    ("yellow_soon",       "Buchung beginnt um %s",           "Booking starts at %s"),
    ("yellow_grace",      "Gebucht - warte auf Bucher",      "Booked - waiting for booker"),
    ("red_claimed",       "Gebucht - eingecheckt",           "Booked - checked in"),
    ("red_person",        "Bucher noch nicht eingecheckt",   "Booker not checked in yet"),
    ("red_hold",          "Jemand drueckte 'Noch hier'",     "Someone pressed 'still here'"),
    ("red_in_use",        "Belegt - keine Buchung",          "Occupied - no booking"),
    ("red_lent",          "Verliehen bis %s",                "Lent until %s"),
    ("red_return",        "Bucher da - bitte abschliessen",  "Booker here - please wrap up"),
    ("red_owner_ready",   "Uebergeben - geschuetzt",         "Handed back - booking held"),
    ("purple_offered",    "Nicht abgeholt - leihbar",        "Unclaimed - can be borrowed"),
    ("grey_checking",     "Status wird geprueft",            "Checking - never shown free"),
    ("amber_handover",    "Uebergabe unklar",                "Unclear hand-back"),
    ("coral_desk_window", "Fensterplatz: bitte pruefen",     "Window desk: please check"),
    ("coral_desk_center", "Mitteltisch: bitte pruefen",      "Centre desk: please check"),
    ("coral_desk_door",   "Tisch an der Tuer pruefen",       "Door desk: please check"),
    ("coral_no_baseline", "Bitte Sachen mitnehmen",          "Please take your belongings"),
]

# Sound Key result banner (zone 2, shown ~5 s after a decode; §12.2 wording).
KEY_BANNERS = [
    ("ok",          "green", "WILLKOMMEN",          "WELCOME - checked in"),
    ("ok_handback", "red",   "BUCHER IST DA",       "Please wrap up within 5 min"),
    ("replay",      "amber", "SCHON BENUTZT",       "ALREADY USED"),
    ("expired",     "amber", "CODE ABGELAUFEN",     "CODE EXPIRED"),
    ("invalid",     "amber", "CODE UNGUELTIG",      "INVALID - use the app"),
    ("crc",         "amber", "NICHT LESBAR",        "NOT READABLE - try again"),
    ("cooldown",    "amber", "BITTE 1 MIN WARTEN",  "PLEASE WAIT 1 MIN - use the app"),
    ("clock_stale", "grey",  "APP NUTZEN",          "SOUND KEY OFF - use the app"),
]

for _k, de, en in SUBLINES:
    assert len(de) <= 33 and len(en) <= 33, (_k, de, en)
for _k, _c, de, en in KEY_BANNERS:
    assert len(de) <= 20 and len(en) <= 33, (_k, de, en)


def load_font(size: int, bold: bool = False):
    candidates = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/consolab.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/consola.ttf"]
    )
    for c in candidates:
        if Path(c).exists():
            return ImageFont.truetype(c, size)
    return ImageFont.load_default()


# ------------------------------------------------------------------------------------------------
# Assets
def generate_qr(url: str = "http://127.0.0.1:8000/?room=Z.2.11b&view=corridor") -> None:
    qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=5, border=2)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    img.resize((160, 160), Image.Resampling.NEAREST).save(ASSETS_DIR / "qr_z211b.png")


def draw_glyph(d: ImageDraw.ImageDraw, shape: str, ink: Tuple[int, int, int]) -> None:
    """64x64 icon shapes: each colour has its own SHAPE too (never colour alone)."""
    if shape == "check":            # green: tick in a circle
        d.ellipse((6, 6, 58, 58), outline=ink, width=5)
        d.line([(19, 33), (28, 43), (46, 22)], fill=ink, width=6)
    elif shape == "clock":          # yellow: clock face
        d.ellipse((6, 6, 58, 58), outline=ink, width=5)
        d.line([(32, 16), (32, 33), (44, 40)], fill=ink, width=6)
    elif shape == "person":         # red: person in a closed door frame
        d.rounded_rectangle((8, 6, 56, 58), radius=6, outline=ink, width=4)
        d.ellipse((24, 14, 40, 30), fill=ink)
        d.pieslice((15, 33, 49, 66), 180, 360, fill=ink)
    elif shape == "open":           # purple: open door (unclaimed, can be borrowed)
        d.rectangle((10, 6, 46, 58), outline=ink, width=4)
        d.polygon([(10, 6), (34, 14), (34, 62), (10, 58)], fill=ink)
        d.ellipse((27, 33, 31, 37), fill=hex_to_rgb(COLOUR["purple"][1]))
    elif shape == "dots":           # grey: three dots in a ring
        d.ellipse((6, 6, 58, 58), outline=ink, width=5)
        for cx in (21, 32, 43):
            d.ellipse((cx - 4, 28, cx + 4, 36), fill=ink)
    elif shape == "diamond":        # amber: diamond with "!"
        d.polygon([(32, 4), (60, 32), (32, 60), (4, 32)], outline=ink, width=5)
        d.line([(32, 18), (32, 36)], fill=ink, width=6)
        d.ellipse((28, 42, 36, 50), fill=ink)
    elif shape == "triangle":       # coral: triangle with "!"
        d.polygon([(32, 5), (59, 56), (5, 56)], outline=ink, width=5)
        d.line([(32, 22), (32, 39)], fill=ink, width=6)
        d.ellipse((28, 44, 36, 52), fill=ink)
    elif shape == "relay":          # lent: two arrows
        d.rounded_rectangle((6, 6, 58, 58), radius=10, outline=ink, width=4)
        d.line([(16, 24), (44, 24)], fill=ink, width=5)
        d.polygon([(40, 16), (50, 24), (40, 32)], fill=ink)
        d.line([(48, 40), (20, 40)], fill=ink, width=5)
        d.polygon([(24, 32), (14, 40), (24, 48)], fill=ink)
    elif shape == "return":         # return notice: arrow back + timer
        d.arc((8, 8, 56, 56), 30, 330, fill=ink, width=6)
        d.polygon([(38, 6), (56, 13), (44, 28)], fill=ink)
        d.line([(32, 22), (32, 34), (40, 40)], fill=ink, width=5)
    elif shape == "shield":         # owner ready: shield + tick
        d.polygon([(32, 6), (54, 16), (50, 42), (32, 58), (14, 42), (10, 16)], outline=ink, width=5)
        d.line([(21, 33), (29, 41), (44, 24)], fill=ink, width=5)
    elif shape == "moon":           # eco
        d.ellipse((10, 10, 54, 54), fill=ink)
        d.ellipse((24, 4, 60, 42), fill=hex_to_rgb("#166534"))


COLOUR_SHAPE = {"green": "check", "yellow": "clock", "red": "person", "purple": "open",
                "grey": "dots", "amber": "diamond", "coral": "triangle"}
STATE_SHAPE = {"icon_checking": "dots", "icon_free": "check", "icon_in_use": "person", "icon_booked": "clock",
               "icon_offered": "open", "icon_lent": "relay", "icon_return": "return", "icon_handover": "diamond",
               "icon_desk_alert": "triangle", "icon_owner_ready": "shield", "icon_eco": "moon"}


def generate_icons() -> None:
    for name, bg, fg, *_ in COLOURS:
        im = Image.new("RGB", (64, 64), hex_to_rgb(bg))
        draw_glyph(ImageDraw.Draw(im), COLOUR_SHAPE[name], hex_to_rgb(fg))
        im.save(ASSETS_DIR / f"icon_c_{name}.png")
    for state, colour, icon, _sub in STATE_DEFAULTS:
        bg = "#166534" if state == "ECO" else COLOUR[colour][1]
        fg = COLOUR[colour][2]
        im = Image.new("RGB", (64, 64), hex_to_rgb(bg))
        draw_glyph(ImageDraw.Draw(im), STATE_SHAPE[icon], hex_to_rgb(fg))
        im.save(ASSETS_DIR / f"{icon}.png")


def generate_desk_pictograms() -> None:
    """320x180 abstract 3-zone top-down schematic (no photo). The changed zone is coral + hatched."""
    f_small = load_font(15, bold=True)
    f_tiny = load_font(12)
    coral = hex_to_rgb(COLOUR["coral"][1])
    zones = [("window", (18, 28, 110, 146), "FENSTER", "WINDOW"),
             ("center", (118, 28, 206, 146), "MITTE", "CENTRE"),
             ("door", (214, 28, 302, 146), "TUER", "DOOR")]
    for active in ("clear", "window", "center", "door"):
        im = Image.new("RGB", (320, 180), hex_to_rgb(DARK))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((6, 10, 314, 170), radius=8, outline=hex_to_rgb("#64748B"), width=3)
        d.rectangle((4, 34, 10, 142), fill=hex_to_rgb("#38BDF8"))
        d.rectangle((240, 166, 294, 174), fill=hex_to_rgb("#94A3B8"))
        d.text((14, 152), "FENSTER / WINDOW", fill=hex_to_rgb("#38BDF8"), font=f_tiny)
        d.text((236, 152), "TUER/DOOR", fill=hex_to_rgb("#94A3B8"), font=f_tiny)
        for zname, rect, de_lbl, en_lbl in zones:
            hit = active == zname
            d.rounded_rectangle(rect, radius=6, fill=coral if hit else hex_to_rgb(FOOTER),
                                outline=(255, 255, 255) if hit else hex_to_rgb("#475569"), width=4 if hit else 2)
            ink = hex_to_rgb(DARK) if hit else hex_to_rgb("#CBD5E1")
            if hit:  # hatching = the pattern cue for "changed" (not colour alone), clipped to the zone
                zw, zh = rect[2] - rect[0] - 7, rect[3] - rect[1] - 7
                hatch = Image.new("RGB", (zw, zh), coral)
                hd = ImageDraw.Draw(hatch)
                for x in range(-zh, zw, 14):
                    hd.line([(x, zh), (x + zh, 0)], fill=hex_to_rgb("#FDA4AF"), width=3)
                im.paste(hatch, (rect[0] + 4, rect[1] + 4))
                d.rectangle((rect[0] + 4, rect[1] + 10, rect[2] - 4, rect[1] + 58), fill=coral)
                cx, cy = (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2
                d.ellipse((cx - 16, cy + 10, cx + 16, cy + 42), fill=(255, 255, 255))
                d.rectangle((cx - 3, cy + 16, cx + 3, cy + 30), fill=hex_to_rgb(DARK))
                d.ellipse((cx - 3, cy + 33, cx + 3, cy + 39), fill=hex_to_rgb(DARK))
            d.text((rect[0] + 10, rect[1] + 16), de_lbl, fill=ink, font=f_small)
            d.text((rect[0] + 10, rect[1] + 36), en_lbl, fill=ink, font=f_tiny)
        im.save(ASSETS_DIR / f"desk_pictogram_{active}.png")


# ------------------------------------------------------------------------------------------------
# C header
def c_str(s: str) -> str:
    assert all(32 <= ord(ch) < 127 for ch in s), f"non-ASCII in {s!r} (font_16x36 is ASCII)"
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def write_palette_header() -> None:
    enum_names = [f"CARD_COLOR_{c[0].upper()}" for c in COLOURS]
    L = [
        "/* Auto-generated by design/generate_assets.py (v1.2). Source of truth: design/door_card_spec.md,",
        " * CONTRACTS.md §11.2 (colour derivation) and §12 (wording). Do not edit by hand.",
        " *",
        " * PIXEL FORMAT: every *_565 value is 16-bit 5-6-5 with RED IN THE HIGH BITS (R 15..11, G 10..5,",
        " * B 4..0), i.e. ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3), the same as",
        " * ifx_pixel_RGB888_to_RGB565(). VGLite names this format VG_LITE_BGR565 (Vivante lists channels",
        " * from the LSB), so our files are called *_rgb565.h while the buffer enum is VG_LITE_BGR565.",
        " * Strings are ASCII only (umlauts spelled ue/ae/oe) for the stock font_16x36.",
        " * Backward compatible with v1.0: CARD_STATE_STYLES keeps its fields; v1.2 adds the colour table. */",
        "#ifndef HANDOVER_CARD_PALETTE_H_",
        "#define HANDOVER_CARD_PALETTE_H_",
        "",
        "#include <stdint.h>",
        "#include <string.h>",
        "",
        "#define CARD_SPEC_VERSION    \"1.2\"",
        "#define CARD_VISIBLE_WIDTH   (800U)",
        "#define CARD_VISIBLE_HEIGHT  (480U)",
        "#define CARD_FB_STRIDE       (832U)  /* DISPLAY_WIDTH in ifx_gui_render.h */",
        "#define CARD_BORDER_PX       (12U)",
        "",
        "/* Common UI colours */",
        f"#define CARD_COL_BG_DARK     (0x{rgb565(DARK):04X}U)  /* {DARK} */",
        f"#define CARD_COL_FOOTER_BG   (0x{rgb565(FOOTER):04X}U)  /* {FOOTER} */",
        f"#define CARD_COL_DIVIDER     (0x{rgb565('#334155'):04X}U)  /* #334155 */",
        f"#define CARD_COL_TEXT_MAIN   (0x{rgb565('#F8FAFC'):04X}U)  /* #F8FAFC */",
        f"#define CARD_COL_TEXT_MUTED  (0x{rgb565('#94A3B8'):04X}U)  /* #94A3B8 */",
        "#define CARD_COL_WHITE       (0xFFFFU)",
        f"#define CARD_COL_LIVE_BADGE  (0x{rgb565('#065F46'):04X}U)  /* #065F46 live camera path */",
        f"#define CARD_COL_SIM_BADGE   (0x{rgb565('#9A3412'):04X}U)  /* #9A3412 injected / simulator */",
        f"#define CARD_COL_REC_BADGE   (0x{rgb565('#1E40AF'):04X}U)  /* #1E40AF recorded scene */",
        f"#define CARD_COL_STALE_BADGE (0x{rgb565('#422006'):04X}U)  /* #422006 'SYNC VERALTET' badge bg */",
        f"#define CARD_COL_STALE_TEXT  (0x{rgb565('#FDE68A'):04X}U)  /* #FDE68A */",
        f"#define CARD_COL_ECO_BG      (0x{rgb565('#166534'):04X}U)  /* #166534 dimmed green for ECO */",
        "",
        "/* Border patterns (12 px frame, pure filled rects; see door_card_spec.md §4). Values 0..4 are v1.0. */",
        "typedef enum {",
        "    BORDER_SOLID = 0,   /* green: full frame */",
        "    BORDER_DASHED,      /* yellow: 28 px on / 16 px off (dark) along the perimeter */",
        "    BORDER_STRIPED,     /* amber: diagonal hazard stripes, on when ((x + y) % 40) < 20 */",
        "    BORDER_DOUBLE,      /* red: 5 px outer + 3 px dark gap + 4 px inner */",
        "    BORDER_PULSING,     /* coral: full frame toggling coral / white every 500 ms */",
        "    BORDER_DOTTED,      /* grey: 12 px squares, 12 px gaps */",
        "    BORDER_CORNERS,     /* purple: 2 px full line + 72 px x 12 px corner brackets */",
        "} card_border_pattern_t;",
        "",
        "/* The door colour, as derived by the board per CONTRACTS §11.2 (state frame field \"color\"). */",
        "typedef enum {",
    ]
    for i, n in enumerate(enum_names):
        L.append(f"    {n} = {i},")
    L += [
        "    CARD_COLOR_COUNT",
        "} card_color_t;",
        "",
        "typedef struct {",
        "    const char *name;            /* \"green\" ... as in the state frame's \"color\" */",
        "    uint16_t bg_565;             /* zone-1 header fill */",
        "    uint16_t fg_565;             /* header text */",
        "    uint16_t border_565;         /* frame colour */",
        "    uint16_t border_alt_565;     /* the off/alt colour of dashed/striped/dotted/pulsing */",
        "    uint32_t bg_bgra;",
        "    card_border_pattern_t pattern;",
        "    const char *de_word;         /* 5 m word, big */",
        "    const char *en_word;         /* 5 m word, small */",
        "    const char *led;             /* RGB LED behaviour (informative) */",
        "} card_color_style_t;",
        "",
        "static const card_color_style_t CARD_COLOR_STYLES[CARD_COLOR_COUNT] = {",
    ]
    for name, bg, fg, bd, alt, pat, de, en, led in COLOURS:
        L.append(f"    {{{c_str(name)}, 0x{rgb565(bg):04X}U, 0x{rgb565(fg):04X}U, 0x{rgb565(bd):04X}U, 0x{rgb565(alt):04X}U, "
                 f"0x{bgra8888(bg):08X}U, BORDER_{pat}, {c_str(de)}, {c_str(en)}, {c_str(led)}}},")
    L += [
        "};",
        "",
        "/* \"green\" -> CARD_COLOR_GREEN; unknown/NULL -> CARD_COLOR_GREY (never shows a free colour by accident). */",
        "static inline card_color_t card_color_from_name(const char *name) {",
        "    if (name != NULL) {",
        "        for (unsigned i = 0; i < (unsigned)CARD_COLOR_COUNT; ++i) {",
        "            if (strcmp(CARD_COLOR_STYLES[i].name, name) == 0) return (card_color_t)i;",
        "        }",
        "    }",
        "    return CARD_COLOR_GREY;",
        "}",
        "",
        "/* Sub-lines for zone 2 (line 1 DE, line 2 EN, <= 33 chars). %s takes an HH:MM time. */",
        "typedef struct { const char *key; const char *de; const char *en; } card_text_t;",
        "static const card_text_t CARD_SUBLINES[] = {",
    ]
    for k, de, en in SUBLINES:
        L.append(f"    {{{c_str(k)}, {c_str(de)}, {c_str(en)}}},")
    L += [
        "};",
        "",
        "/* Sound Key result banner (zone 2 for ~5 s after a decode). CONTRACTS §12.2 wording. */",
        "typedef struct { const char *result; card_color_t color; const char *de; const char *en; } card_key_banner_t;",
        "static const card_key_banner_t CARD_KEY_BANNERS[] = {",
    ]
    for k, col, de, en in KEY_BANNERS:
        L.append(f"    {{{c_str(k)}, CARD_COLOR_{col.upper()}, {c_str(de)}, {c_str(en)}}},")
    L += [
        "};",
        "",
        "/* v1.0-compatible per-state table with the v1.2 DEFAULT colour of each state. When the board knows",
        " * the live colour (e.g. FREE+soon = yellow, BOOKED_HELD claimed = red, desk alert = coral), draw",
        " * header/border/word from CARD_COLOR_STYLES[color] instead (door_card_spec.md §3). */",
        "typedef struct {",
        "    const char *state_name;",
        "    uint16_t header_bg_565;",
        "    uint16_t header_fg_565;",
        "    uint16_t border_565;",
        "    uint32_t header_bg_bgra;",
        "    card_border_pattern_t border_pattern;",
        "    const char *de_title;",
        "    const char *en_title;",
        "    const char *de_sub;",
        "    const char *en_sub;",
        "    card_color_t default_color;  /* v1.2 */",
        "} card_state_style_t;",
        "",
        "static const card_state_style_t CARD_STATE_STYLES[] = {",
    ]
    sub = {k: (de, en) for k, de, en in SUBLINES}
    for state, colour, _icon, sk in STATE_DEFAULTS:
        name, bg, fg, bd, _alt, pat, de_w, en_w, _led = COLOUR[colour]
        if state == "ECO":
            bg = "#166534"
        de_s, en_s = sub[sk]
        de_s, en_s = de_s.replace(" %s", "").replace("%s", ""), en_s.replace(" %s", "").replace("%s", "")
        L.append(f"    {{{c_str(state)}, 0x{rgb565(bg):04X}U, 0x{rgb565(fg):04X}U, 0x{rgb565(bd):04X}U, 0x{bgra8888(bg):08X}U, "
                 f"BORDER_{pat}, {c_str(de_w)}, {c_str(en_w)}, {c_str(de_s)}, {c_str(en_s)}, CARD_COLOR_{name.upper()}}},")
    L += ["};", "", "#endif /* HANDOVER_CARD_PALETTE_H_ */", ""]
    (GEN_DIR / "handover_card_palette.h").write_text("\n".join(L), encoding="utf-8")


# ------------------------------------------------------------------------------------------------
# Previews (PIL mirror of the C renderer described in door_card_spec.md)
def border_on(pattern: str, x: int, y: int, i: int, tick: int = 0) -> bool:
    if pattern == "DASHED":
        return i % 44 < 28
    if pattern == "DOTTED":
        return i % 24 < 12
    if pattern == "STRIPED":
        return (x + y) % 40 < 20
    return True


def draw_border(im: Image.Image, colour: str, tick: int = 0) -> None:
    _n, _bg, _fg, bd, alt, pat, *_ = COLOUR[colour]
    px = im.load()
    c_on, c_off = hex_to_rgb(bd), hex_to_rgb(alt)
    if pat == "PULSING" and tick:
        c_on = (255, 255, 255)
    for y in range(H):
        for x in range(W):
            inside = BORDER <= x < W - BORDER and BORDER <= y < H - BORDER
            if inside:
                continue
            # perimeter coordinate for dashes/dots
            i = x if (y < BORDER or y >= H - BORDER) else y
            if pat == "DOUBLE":
                d = min(x, y, W - 1 - x, H - 1 - y)
                px[x, y] = c_on if d < 5 or d >= 8 else c_off
            elif pat == "CORNERS":
                d = min(x, y, W - 1 - x, H - 1 - y)
                near_corner = (min(x, W - 1 - x) < 72 and (y < BORDER or y >= H - BORDER)) or \
                              (min(y, H - 1 - y) < 72 and (x < BORDER or x >= W - BORDER))
                px[x, y] = c_on if near_corner or d >= BORDER - 2 else c_off
            else:
                px[x, y] = c_on if border_on(pat, x, y, i) else c_off


def render_card(fname: str, colour: str, state: str, sub_key: str, *, sub_arg: str = "", mode: str = "time",
                value=None, big: str = "", key_banner: str | None = None, hold: bool = False, sync_stale: bool = False,
                desk_zone: str = "window", eco: bool = False) -> Image.Image:
    f_h1 = load_font(46, bold=True)
    f_h2 = load_font(26, bold=True)
    f_room = load_font(28, bold=True)
    f_body = load_font(23, bold=True)
    f_sub = load_font(20)
    f_big = load_font(36, bold=True)
    f_foot = load_font(17, bold=True)
    name, bg, fg, bd, _alt, _pat, de_w, en_w, _led = COLOUR[colour]
    if eco:
        bg = "#166534"
    im = Image.new("RGB", (W, H), hex_to_rgb(DARK))
    d = ImageDraw.Draw(im)
    sub = {k: (de, en) for k, de, en in SUBLINES}

    # Zone 1 (5 m): colour + icon shape + word
    d.rectangle((12, 12, 787, 131), fill=hex_to_rgb(bg))
    im.paste(Image.open(ASSETS_DIR / f"icon_c_{colour}.png"), (28, 40))
    d.text((108, 18), de_w, fill=hex_to_rgb(fg), font=f_h1)
    d.text((108, 80), en_w, fill=hex_to_rgb(fg), font=f_h2)
    d.rounded_rectangle((624, 36, 772, 106), radius=10, fill=hex_to_rgb(DARK), outline=(255, 255, 255), width=2)
    d.text((644, 54), "Z.2.11b", fill=(255, 255, 255), font=f_room)

    # Zone 2 (1 m)
    if mode == "desk":
        im.paste(Image.open(ASSETS_DIR / f"desk_pictogram_{desk_zone}.png"), (28, 154))
        de_s, en_s = sub[f"coral_desk_{desk_zone}"]
        # 3 short lines per language: the text column is x = 364..572 (208 px)
        d.text((364, 156), "MOMENT!", fill=hex_to_rgb(COLOUR["coral"][1]), font=f_body)
        d.text((364, 190), de_s.split(":")[0], fill=(255, 255, 255), font=f_body)
        d.text((364, 220), "bitte pruefen", fill=(255, 255, 255), font=f_body)
        d.text((364, 262), en_s.split(":")[0], fill=hex_to_rgb("#CBD5E1"), font=f_sub)
        d.text((364, 288), "please check", fill=hex_to_rgb("#CBD5E1"), font=f_sub)
    else:
        de_s, en_s = sub["red_hold"] if hold else sub[sub_key]
        d.text((28, 148), de_s.replace("%s", sub_arg), fill=hex_to_rgb("#F8FAFC"), font=f_body)
        d.text((28, 184), en_s.replace("%s", sub_arg), fill=hex_to_rgb("#94A3B8"), font=f_sub)
        accent = hex_to_rgb(bd if colour not in ("yellow", "amber") else bg)
        if mode == "dial":
            d.text((28, 222), "Dauer / Duration (Drehregler):", fill=hex_to_rgb("#CBD5E1"), font=f_sub)
            for idx, m in enumerate((10, 20, 30)):
                rx = 28 + idx * 180
                sel = m == value
                d.rounded_rectangle((rx, 256, rx + 164, 314), radius=8, fill=accent if sel else hex_to_rgb(FOOTER),
                                    outline=accent, width=3 if sel else 1)
                d.text((rx + 44, 268), f"{m} min", fill=hex_to_rgb(DARK) if sel else hex_to_rgb("#F8FAFC"), font=f_h2)
        elif mode == "bar":
            d.text((28, 226), big, fill=accent, font=f_big)
            d.rounded_rectangle((28, 284, 568, 312), radius=6, fill=hex_to_rgb(FOOTER))
            d.rounded_rectangle((28, 284, 28 + int(540 * float(value)), 312), radius=6, fill=accent)
        else:
            d.text((28, 232), big, fill=accent, font=f_big)
    if key_banner:
        kb = {k: (c, de, en) for k, c, de, en in KEY_BANNERS}[key_banner]
        kc = COLOUR[kb[0]]
        d.rounded_rectangle((28, 224, 572, 322), radius=10, fill=hex_to_rgb(kc[1]), outline=(255, 255, 255), width=3)
        d.text((44, 232), "SOUND KEY: " + kb[1], fill=hex_to_rgb(kc[2]), font=f_body)
        d.text((44, 270), kb[2], fill=hex_to_rgb(kc[2]), font=f_body)
    btn = "BTN2: Tisch geprueft / desk checked" if mode == "desk" else "BTN1: Noch hier / still here  |  BTN2: Info"
    d.text((28, 356), btn, fill=hex_to_rgb("#CBD5E1"), font=f_foot)

    # QR card
    d.rounded_rectangle((588, 144, 772, 390), radius=10, fill=(255, 255, 255), outline=hex_to_rgb(bd), width=3)
    im.paste(Image.open(ASSETS_DIR / "qr_z211b.png"), (600, 154))
    d.text((614, 322), "Z.2.11b · Web", fill=hex_to_rgb(DARK), font=f_foot)
    d.text((610, 348), "Scan · keine App", fill=hex_to_rgb("#475569"), font=f_foot)

    # Zone 3 footer: signpost (hidden when availability stale) + provenance + clock/rev
    d.rectangle((12, 404, 787, 467), fill=hex_to_rgb(FOOTER))
    d.line([(12, 404), (787, 404)], fill=hex_to_rgb("#334155"), width=2)
    if sync_stale:
        d.rounded_rectangle((24, 414, 300, 458), radius=6, fill=hex_to_rgb("#422006"), outline=hex_to_rgb("#F59E0B"))
        d.text((36, 424), "SYNC VERALTET / STALE", fill=hex_to_rgb("#FDE68A"), font=f_foot)
    else:
        d.text((28, 424), "Frei: Smart Box 1 · barrierefrei", fill=hex_to_rgb("#E2E8F0"), font=f_foot)
    d.rounded_rectangle((492, 416, 654, 456), radius=6, fill=hex_to_rgb("#065F46"))
    d.text((506, 426), "LIVE CAM+U55", fill=(255, 255, 255), font=f_foot)
    d.rounded_rectangle((664, 416, 776, 456), radius=6, fill=hex_to_rgb("#334155"))
    d.text((678, 426), "x20  r18", fill=(255, 255, 255), font=f_foot)

    draw_border(im, colour)
    im.save(PREVIEWS_DIR / fname)
    return im


PREVIEWS = [
    ("preview_green_free.png",        "green",  "FREE",           "green_free",     {"big": "14:52"}),
    ("preview_yellow_soon.png",       "yellow", "FREE",           "yellow_soon",    {"sub_arg": "14:00", "big": "in 08 min"}),
    ("preview_yellow_grace.png",      "yellow", "BOOKED_HELD",    "yellow_grace",   {"mode": "bar", "value": 0.6, "big": "14:00-15:00  |  06:00"}),
    ("preview_red_claimed.png",       "red",    "BOOKED_HELD",    "red_claimed",    {"big": "14:00-15:00", "key_banner": "ok"}),
    ("preview_red_lent.png",          "red",    "LENT",           "red_lent",       {"sub_arg": "14:45", "mode": "bar", "value": 0.72, "big": "noch 19:00"}),
    ("preview_red_return_notice.png", "red",    "RETURN_NOTICE",  "red_return",     {"mode": "bar", "value": 0.8, "big": "04:00", "key_banner": "ok_handback"}),
    ("preview_red_hold.png",          "red",    "BOOKED_HELD",    "red_hold",       {"hold": True, "big": "BTN1: BELEGT"}),
    ("preview_purple_offered.png",    "purple", "OFFERED",        "purple_offered", {"mode": "dial", "value": 20}),
    ("preview_grey_checking.png",     "grey",   "CHECKING",       "grey_checking",  {"big": "..."}),
    ("preview_amber_handover.png",    "amber",  "HANDOVER_CHECK", "amber_handover", {"big": "Staff / Bucher klaert"}),
    ("preview_coral_desk_check.png",  "coral",  "DESK_CHECK",     "coral_desk_window", {"mode": "desk", "desk_zone": "window"}),
    ("preview_red_key_replay.png",    "red",    "LENT",           "red_lent",       {"sub_arg": "14:45", "key_banner": "replay"}),
    ("preview_red_sync_stale.png",    "red",    "IN_USE",         "red_in_use",     {"big": "14:20", "sync_stale": True}),
]


def render_previews() -> None:
    for old in PREVIEWS_DIR.glob("preview_*.png"):
        old.unlink()  # v1.0 previews (blue LENT, amber OFFERED ...) would now be misleading
    thumbs = []
    for fname, colour, state, sub_key, kw in PREVIEWS:
        thumbs.append(render_card(fname, colour, state, sub_key, **kw))
    cols, scale = 4, 0.4
    tw, th = int(W * scale), int(H * scale)
    rows = (len(thumbs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * 10, rows * (th + 30) + 10), hex_to_rgb("#0B1120"))
    sd = ImageDraw.Draw(sheet)
    f = load_font(14, bold=True)
    for i, (im, p) in enumerate(zip(thumbs, PREVIEWS)):
        x = 10 + (i % cols) * (tw + 10)
        y = 10 + (i // cols) * (th + 30)
        sheet.paste(im.resize((tw, th), Image.Resampling.LANCZOS), (x, y))
        sd.text((x, y + th + 4), p[0].replace("preview_", "").replace(".png", ""), fill=(226, 232, 240), font=f)
    sheet.save(PREVIEWS_DIR / "all_colours.png")


def check_contrast() -> None:
    for name, bg, fg, *_ in COLOURS:
        r = contrast(bg, fg)
        assert r >= 4.5, f"{name}: {r:.2f}:1 < 4.5"
    assert contrast("#166534", "#FFFFFF") >= 4.5


def main() -> None:
    for p in (ASSETS_DIR, GEN_DIR, PREVIEWS_DIR):
        p.mkdir(parents=True, exist_ok=True)
    check_contrast()
    generate_qr()
    generate_icons()
    generate_desk_pictograms()
    write_palette_header()
    render_previews()
    png_to_c = ROOT / "png_to_c.py"
    subprocess.run([sys.executable, str(png_to_c), str(ASSETS_DIR), "-o", str(GEN_DIR / "handover_assets_rgb565.h"),
                    "--format", "rgb565"], check=True)
    subprocess.run([sys.executable, str(png_to_c), str(ASSETS_DIR), "-o", str(GEN_DIR / "handover_assets_bgra8888.h"),
                    "--format", "bgra8888", "--stride-align", "64"], check=True)
    for name, bg, fg, *_ in COLOURS:
        print(f"  {name:<7} bg {bg} fg {fg} contrast {contrast(bg, fg):.1f}:1  565=0x{rgb565(bg):04X}")
    print("v1.2 door-card assets, C headers and previews generated.")


if __name__ == "__main__":
    main()
