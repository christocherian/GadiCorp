#!/usr/bin/env python3
"""
Generate OBS framing guide overlay (PNG) and synthetic staged desk backup video (MP4)
for HANDOVER optical testing and fallback rehearsals.

Outputs:
  - demo/obs/desk_zones_overlay.png   (1280x720 transparent framing guide)
  - demo/staged_desk_backup.mp4       (1280x720, 24fps, 26s, H.264 — synthetic test sequence)

IMPORTANT (Honesty policy — PLAN.md §9):
  staged_desk_backup.mp4 is a clearly labelled synthetic test reel for immediate
  Slot-1 optical testing on Display 2. Before the live presentation, Christo + teammate
  should record a real webcam backup clip of their physical desk + bright umbrella
  using OBS (see demo/OBS_SETUP.md) and replace or select it in the OBS backup scene.

Usage (PowerShell from workspace root):
  python demo\\make_demo_media.py
"""

from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

DEMO_DIR = Path(__file__).resolve().parent
OBS_DIR = DEMO_DIR / "obs"
W, H = 1280, 720
FPS = 24
DURATION_S = 26


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        ("C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf"),
        ("C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf"),
    ]
    for p in candidates:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def build_obs_overlay() -> Path:
    OBS_DIR.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Desk ROI band (lower-middle 60% of frame, matching 3 horizontal zones)
    roi_x0, roi_y0, roi_x1, roi_y1 = 100, 220, 1180, 640
    zone_w = (roi_x1 - roi_x0) // 3
    zones = [
        ("ZONE 1: WINDOW DESK", "TAPE UMBRELLA MARK HERE", (249, 115, 22, 230), (249, 115, 22, 34)),
        ("ZONE 2: CENTER DESK", "Keep clear during baseline", (56, 189, 248, 200), (56, 189, 248, 22)),
        ("ZONE 3: DOOR DESK",   "Keep clear during baseline", (148, 163, 184, 190), (148, 163, 184, 18)),
    ]

    f_hdr = load_font(24, bold=True)
    f_sub = load_font(18, bold=False)
    f_warn = load_font(22, bold=True)

    # Top framing banner
    d.rounded_rectangle([24, 18, W - 24, 72], radius=10, fill=(15, 23, 42, 205), outline=(245, 158, 11, 240), width=3)
    d.text((44, 32), "HANDOVER FRAMING GUIDE — Align desk inside boxes, tape Window mark, then HIDE this layer!", fill=(254, 243, 199, 255), font=f_warn)

    for i, (title, sub, stroke, fill) in enumerate(zones):
        x0 = roi_x0 + i * zone_w + 8
        x1 = roi_x0 + (i + 1) * zone_w - 8
        d.rounded_rectangle([x0, roi_y0, x1, roi_y1], radius=12, fill=fill, outline=stroke, width=4)
        # Dark pill behind zone header/subtitle so overlay stays readable on bright desks
        d.rounded_rectangle([x0 + 10, roi_y0 + 10, x1 - 10, roi_y0 + 82], radius=8, fill=(15, 23, 42, 205))
        d.text((x0 + 20, roi_y0 + 16), title, fill=stroke, font=f_hdr)
        d.text((x0 + 20, roi_y0 + 48), sub, fill=(248, 250, 252, 245), font=f_sub)

        if i == 0:
            # Target crosshair for bright umbrella placement
            cx, cy = (x0 + x1) // 2, (roi_y0 + roi_y1) // 2 + 24
            d.ellipse([cx - 56, cy - 56, cx + 56, cy + 56], outline=(249, 115, 22, 240), width=4)
            d.line([cx - 72, cy, cx + 72, cy], fill=(249, 115, 22, 240), width=3)
            d.line([cx, cy - 72, cx, cy + 72], fill=(249, 115, 22, 240), width=3)
            d.rounded_rectangle([cx - 98, cy + 62, cx + 98, cy + 94], radius=6, fill=(15, 23, 42, 215))
            d.text((cx - 86, cy + 68), "UMBRELLA SPOT", fill=(255, 237, 213, 255), font=f_sub)

    # Exposure lock reminder
    d.rounded_rectangle([24, H - 58, W - 24, H - 16], radius=8, fill=(15, 23, 42, 195))
    d.text((44, H - 48), "OBS Checklist: Exposure=MANUAL | White Balance=MANUAL | Auto-Focus=OFF | High-contrast bright umbrella", fill=(186, 230, 253, 255), font=f_sub)

    out_path = OBS_DIR / "desk_zones_overlay.png"
    img.save(out_path)
    print(f"Wrote {out_path} ({W}x{H} RGBA)")
    return out_path


def render_desk_frame(t: float, f_title, f_small) -> Image.Image:
    """Render one frame of the synthetic 26s desk sequence for offline/Slot-1 optical testing."""
    img = Image.new("RGB", (W, H), (226, 232, 240))
    d = ImageDraw.Draw(img)

    # Room backdrop: subtle bright classroom wall + left window light panel
    d.rectangle([0, 0, W, 310], fill=(235, 240, 246))
    d.rectangle([28, 36, 210, 285], fill=(248, 252, 255), outline=(148, 163, 184), width=5)
    d.line([119, 36, 119, 285], fill=(148, 163, 184), width=4)
    d.line([28, 160, 210, 160], fill=(148, 163, 184), width=4)

    # Door on far right
    d.rectangle([1070, 40, 1245, 310], fill=(203, 213, 225), outline=(100, 116, 139), width=4)
    d.ellipse([1092, 185, 1108, 201], fill=(71, 85, 105))

    # Study desk surface (clean light birch wood — high contrast for bright coral-red umbrella)
    d.polygon([(70, 310), (1210, 310), (1260, 720), (20, 720)], fill=(232, 213, 183))
    d.line([(70, 310), (1210, 310)], fill=(180, 152, 114), width=6)

    # Subtle desk seam markers (Window | Center | Door)
    for x in (455, 825):
        d.line([(x, 320), (x + (x - 640) * 0.08, 700)], fill=(214, 193, 160), width=2)

    # Chair backrest behind center desk
    d.rounded_rectangle([540, 215, 740, 340], radius=22, fill=(51, 65, 85), outline=(30, 41, 59), width=4)

    # Timeline logic (26s total):
    #   0.0 -  6.0 : Empty clean desk (baseline & OFFERED)
    #   6.0 -  8.0 : Person walks in from right carrying umbrella
    #   8.0 - 12.5 : Person seated studying, umbrella placed on Window Zone (left desk)
    #  12.5 - 14.5 : Person stands & leaves to right, LEAVING umbrella on Window Zone
    #  14.5 - 20.5 : Empty room + bright umbrella on Window Zone (DESK_CHECK climax!)
    #  20.5 - 23.0 : Person returns from right, picks up umbrella, exits
    #  23.0 - 26.0 : Clean empty desk again (OWNER_READY)
    person_x = None
    umbrella_on_desk = False
    umbrella_held = False
    phase_label = "CLEAN EMPTY DESK (BASELINE / OFFERED)"

    if t < 6.0:
        phase_label = "00-06s: EMPTY DESK (BASELINE / OFFERED)"
    elif t < 8.0:
        p = (t - 6.0) / 2.0
        person_x = int(1180 + (640 - 1180) * p)
        umbrella_held = True
        phase_label = "06-08s: BORROWER ENTERS WITH UMBRELLA"
    elif t < 12.5:
        person_x = 640 + int(6 * math.sin(t * 2.5))
        umbrella_on_desk = True
        phase_label = "08-12.5s: STUDYING (PERSON PRESENT, UMBRELLA ON WINDOW DESK)"
    elif t < 14.5:
        p = (t - 12.5) / 2.0
        person_x = int(640 + (1320 - 640) * p)
        umbrella_on_desk = True
        phase_label = "12.5-14.5s: BORROWER LEAVES, FORGETS UMBRELLA"
    elif t < 20.5:
        umbrella_on_desk = True
        phase_label = "14.5-20.5s: DESK_CHECK CLIMAX (WINDOW ZONE CHANGED)"
    elif t < 21.8:
        p = (t - 20.5) / 1.3
        person_x = int(1260 + (420 - 1260) * p)
        umbrella_on_desk = True
        phase_label = "20.5-21.8s: BORROWER RETURNS FOR UMBRELLA"
    elif t < 23.2:
        p = (t - 21.8) / 1.4
        person_x = int(420 + (1340 - 420) * p)
        umbrella_held = True
        phase_label = "21.8-23.2s: UMBRELLA RETRIEVED, EXITS FRAME"
    else:
        phase_label = "23.2-26s: CLEAN EMPTY DESK (NO CHANGE DETECTED -> OWNER_READY)"

    # Draw bright coral-red umbrella on Window Zone (left desk) when present
    if umbrella_on_desk:
        # High-contrast shadow + vivid coral-red folded umbrella + curved dark handle
        d.polygon([(195, 458), (402, 412), (412, 466), (202, 505)], fill=(180, 155, 125))
        d.polygon([(188, 448), (398, 400), (410, 450), (198, 492)], fill=(220, 38, 38), outline=(127, 29, 29), width=4)
        # Bright yellow visibility stripe on umbrella
        d.line([(235, 444), (370, 414)], fill=(250, 204, 21), width=7)
        # Hook handle
        d.arc([385, 388, 442, 434], start=210, end=70, fill=(30, 41, 59), width=9)
        d.line([(162, 478), (195, 470)], fill=(71, 85, 105), width=6)

    # Draw person silhouette (high-contrast navy jacket + skin tone head + shoulders)
    if person_x is not None and -120 < person_x < W + 120:
        cx = person_x
        # Torso / shoulders
        d.rounded_rectangle([cx - 95, 225, cx + 95, 480], radius=48, fill=(30, 58, 138), outline=(15, 23, 42), width=4)
        # Neck & head
        d.rectangle([cx - 22, 185, cx + 22, 232], fill=(224, 178, 146))
        d.ellipse([cx - 50, 95, cx + 50, 202], fill=(232, 188, 156), outline=(120, 82, 58), width=3)
        # Hair cap
        d.pieslice([cx - 52, 90, cx + 52, 185], start=185, end=355, fill=(45, 35, 30))
        if umbrella_held:
            d.line([(cx - 115, 390), (cx - 10, 345)], fill=(220, 38, 38), width=18)

    # Honest label strip at very top (small, outside desk ROI so it does not skew desk diff)
    d.rectangle([0, 0, W, 34], fill=(15, 23, 42))
    d.text((16, 7), f"SYNTHETIC TEST REEL (recorded_scene) | {phase_label}", fill=(248, 250, 252), font=f_small)
    d.text((W - 140, 7), f"t = {t:04.1f}s", fill=(251, 191, 36), font=f_small)

    return img


def build_backup_mp4() -> Path:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found on PATH")

    f_title = load_font(22, bold=True)
    f_small = load_font(17, bold=True)
    out_mp4 = DEMO_DIR / "staged_desk_backup.mp4"

    total_frames = FPS * DURATION_S
    with tempfile.TemporaryDirectory() as tmp_str:
        tmp = Path(tmp_str)
        for idx in range(total_frames):
            t = idx / float(FPS)
            frame = render_desk_frame(t, f_title, f_small)
            frame.save(tmp / f"frame_{idx:04d}.png")

        subprocess.run([
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-framerate", str(FPS),
            "-i", str(tmp / "frame_%04d.png"),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart",
            str(out_mp4),
        ], check=True)

    print(f"Wrote {out_mp4} ({DURATION_S}s @ {FPS}fps, {out_mp4.stat().st_size / 1024.0:.1f} KB)")
    return out_mp4


if __name__ == "__main__":
    build_obs_overlay()
    build_backup_mp4()
