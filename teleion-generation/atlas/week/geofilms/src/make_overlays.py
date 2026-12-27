#!/usr/bin/python3
"""Generate anti-aliased RGBA 1920x1080 broadcast dated lower-third overlay PNGs via PIL."""

import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = Path(sys.argv[1])
OUT_DIR.mkdir(parents=True, exist_ok=True)


def load_font(candidates, size):
    for p in candidates:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


FONT_SERIF = load_font([
    "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
    "/System/Library/Fonts/Supplemental/Georgia.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
], 36)
FONT_SANS = load_font([
    "/System/Library/Fonts/Helvetica.ttc",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
], 23)
FONT_MONO = load_font([
    "/System/Library/Fonts/Menlo.ttc",
    "/System/Library/Fonts/Supplemental/Courier New.ttf",
], 18)
FONT_HUD = load_font([
    "/System/Library/Fonts/Menlo.ttc",
    "/System/Library/Fonts/Supplemental/Courier New.ttf",
], 20)


def make_plate(filename, top_badge, title, subtitle, credit, date_chip):
    im = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    # Top-left live telemetry badge
    if top_badge:
        bx0, by0, bx1, by1 = 64, 44, 64 + max(380, len(top_badge) * 13 + 48), 90
        d.rounded_rectangle([bx0, by0, bx1, by1], radius=8, fill=(10, 15, 24, 205), outline=(124, 232, 213, 180), width=2)
        d.ellipse([bx0 + 16, by0 + 16, bx0 + 30, by0 + 30], fill=(255, 190, 115, 255))
        d.text((bx0 + 42, by0 + 11), top_badge, font=FONT_HUD, fill=(246, 241, 230, 255))

    # Top-right capture/source date chip
    if date_chip:
        cw = max(240, len(date_chip) * 12 + 44)
        cx0, cy0, cx1, cy1 = 1856 - cw, 44, 1856, 90
        d.rounded_rectangle([cx0, cy0, cx1, cy1], radius=8, fill=(10, 15, 24, 210), outline=(255, 190, 115, 200), width=2)
        d.text((cx0 + 20, cy0 + 11), date_chip, font=FONT_HUD, fill=(255, 190, 115, 255))

    # Bottom broadcast lower-third bar
    x0, y0, x1, y1 = 64, 886, 1480, 1024
    d.rounded_rectangle([x0, y0, x1, y1], radius=10, fill=(10, 14, 22, 224), outline=(48, 62, 82, 220), width=2)
    d.rectangle([x0, y0 + 2, x0 + 9, y1 - 2], fill=(255, 190, 115, 255))
    d.text((x0 + 30, y0 + 16), title, font=FONT_SERIF, fill=(250, 245, 232, 255))
    d.text((x0 + 30, y0 + 64), subtitle, font=FONT_SANS, fill=(214, 224, 236, 255))
    d.text((x0 + 30, y0 + 100), credit, font=FONT_MONO, fill=(124, 232, 213, 255))

    im.save(OUT_DIR / filename)


make_plate(
    "lt_1a.png",
    "USGS 3DEP 10m DEM · 36.069°N, 114.735°W",
    "Lake Mead · Colorado River Basin",
    "5-Level 3D Elevation Fly-In: 1,980 km to 140 km · Registered NAIP Imagery",
    "SOURCE: USGS 3DEP F32 Elevation Grid & USGS NAIP Service (Refresh != Capture Date)",
    "SCALE: 1,980 to 140 KM",
)
make_plate(
    "lt_1b.png",
    "BOULDER BASIN RELIEF · 329.5m – 890.1m ASL",
    "Black Canyon & Hoover Dam Ground Detail",
    "Zooming 38 km to 6.2 km into exposed mineral shoreline benches",
    "SOURCE: USGS 3DEP Elevation + NAIP Tile · Vertical Relief 560.5 m",
    "SCALE: 38 to 6.2 KM",
)
make_plate(
    "lt_2.png",
    "NASA EARTH OBSERVATORY · STORY 150111",
    "Twenty-Two Years of Drawdown (2000 to 2022)",
    "Landsat 7 ETM+ (July 6, 2000) wiped to Landsat 9 OLI-2 (July 3, 2022 · 27% Capacity)",
    "CREDIT: NASA Earth Observatory / Joshua Stevens · Public Domain",
    "JUL 2000 to JUL 2022",
)
make_plate(
    "lt_3.png",
    "NASA SVS 15010 · ANNUAL LANDSAT TIMELAPSE",
    "Overton Arm & Virgin Basin Retreat",
    "Annual summer satellite record showing shrinking inlets and emerging sediment deltas",
    "CREDIT: NASA Scientific Visualization Studio 15010 (mead.mp4) · Public Domain",
    "2000 – 2022 TIMELAPSE",
)
make_plate(
    "lt_4.png",
    "TELEION GEOFILMS · VERIFIED PROVENANCE",
    "Lake Mead · Map-to-Ground 3D Geography",
    "Real USGS 3DEP Elevation · NASA Landsat Archive · Dated Broadcast Lower-Thirds",
    "SOURCES: USGS 3DEP · USGS NAIP · NASA Earth Observatory 150111 · NASA SVS 15010",
    "36.069°N, 114.735°W",
)
print("Generated 5 crisp 1920x1080 RGBA lower-third overlay PNGs in", OUT_DIR)
