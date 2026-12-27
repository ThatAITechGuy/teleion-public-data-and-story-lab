#!/usr/bin/env python3
"""Teleion Open Media Lab: Download, Telemetry & Multi-Variation Render Harness.

Downloads license-verified US Federal Government (17 U.S.C. § 105) and open
public-domain/CC benchmark clips under strict per-clip and total disk caps,
computes FFprobe + frame-level visual metrics (mean luminance, Sobel edge
energy, inter-frame optical motion proxy, RGB/HSV Shannon color entropy),
and renders 5 side-by-side look/shader variations into:
  - outputs/gov_media_variations_contact_sheet.png
  - outputs/Gov-Open-Media-Variations-Showcase.mp4  (<= 8 MB, 0 black seconds)
  - outputs/telemetry_report.json

Zero external Python dependencies (Python 3 stdlib + ffmpeg / ffprobe).
All temporary frames and intermediate segments are cleaned up automatically
via tempfile.TemporaryDirectory.
"""

from __future__ import annotations

import argparse
import colorsys
import datetime as dt
import json
import math
import re
import struct
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zlib
from pathlib import Path
from typing import Any

USER_AGENT = "TeleionOpenMediaLab/1.0 (https://teleionlabs.com; open-research-lab)"
REPO_ROOT = Path(__file__).resolve().parent.parent

ALLOWED_LICENSES = frozenset({
    "US Federal Government Public Domain (17 U.S.C. § 105)",
    "CC0 1.0 Universal",
    "CC-BY 4.0",
    "CC-BY 3.0",
    "Public Domain (Prelinger / Internet Archive)",
    "Xiph.org Open Research Test Media (BSD-like / Academic)",
})

# 5-column visual variation definitions (Original Reference + 4 shader/look passes)
VARIATIONS: list[dict[str, Any]] = [
    {
        "key": "original",
        "label": "ORIGINAL REFERENCE",
        "short_label": "ORIGINAL",
        "accent_rgb": (125, 211, 252),
        "description": "Calibrated unmodified public-domain source clip.",
    },
    {
        "key": "biolum_caustics",
        "label": "BIOLUMINESCENT CAUSTICS",
        "short_label": "BIOLUM CAUSTICS",
        "accent_rgb": (34, 211, 238),
        "description": "Abyssal cyan-emerald shadow lift, caustic specular bloom, and micro-sharpening for Fernwater/underwater shaders.",
    },
    {
        "key": "kodak_35mm",
        "label": "35MM KODAK CINEMA",
        "short_label": "35MM KODAK",
        "accent_rgb": (251, 191, 36),
        "description": "Warm amber highlights, teal shadow roll-off, S-curve film contrast, photochemical grain, and optical vignette.",
    },
    {
        "key": "thermal_emissive",
        "label": "THERMAL + SOBEL EDGE",
        "short_label": "THERMAL EDGE",
        "accent_rgb": (249, 115, 22),
        "description": "Ironbow blackbody false-color luminance LUT blended with Sobel structural edge telemetry.",
    },
    {
        "key": "stereo_anaglyph",
        "label": "STEREO ANAGLYPH PARALLAX",
        "short_label": "STEREO ANAGLYPH",
        "accent_rgb": (244, 63, 94),
        "description": "Red-cyan horizontal stereo disparity split (+7px R / -7px GB) with local micro-contrast for DIBR VR depth proxy.",
    },
]

# Compact 5x7 crisp HUD bitmap glyph table (pure stdlib, zero font-file dependencies)
_FONT_5X7: dict[str, list[str]] = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "D": ["11100", "10010", "10001", "10001", "10001", "10010", "11100"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "J": ["00111", "00010", "00010", "00010", "10010", "10010", "01100"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "0": ["01110", "10011", "10101", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    "+": ["00000", "00100", "00100", "11111", "00100", "00100", "00000"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    ",": ["00000", "00000", "00000", "00000", "00100", "00100", "01000"],
    ":": ["00000", "01100", "01100", "00000", "01100", "01100", "00000"],
    "/": ["00001", "00010", "00010", "00100", "01000", "01000", "10000"],
    "|": ["00100", "00100", "00100", "00100", "00100", "00100", "00100"],
    "(": ["00010", "00100", "01000", "01000", "01000", "00100", "00010"],
    ")": ["01000", "00100", "00010", "00010", "00010", "00100", "01000"],
    "%": ["11001", "11010", "00010", "00100", "01000", "01011", "10011"],
    "_": ["00000", "00000", "00000", "00000", "00000", "00000", "11111"],
    "=": ["00000", "00000", "11111", "00000", "11111", "00000", "00000"],
    "&": ["01100", "10010", "10100", "01000", "10101", "10010", "01101"],
}


def encode_rgba_png(width: int, height: int, rgba: bytes | bytearray) -> bytes:
    """Encode an RGBA pixel buffer (width * height * 4 bytes) to PNG via stdlib zlib."""
    if len(rgba) != width * height * 4:
        raise ValueError(f"Expected {width * height * 4} RGBA bytes, got {len(rgba)}")

    def _chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    raw_rows = bytearray()
    stride = width * 4
    for y in range(height):
        raw_rows.append(0)  # Filter type 0 (None)
        start = y * stride
        raw_rows.extend(rgba[start : start + stride])

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)  # 8-bit RGBA
    idat = zlib.compress(bytes(raw_rows), level=6)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")


def _fill_rect(buf: bytearray, w: int, h: int, x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int, int]) -> None:
    r, g, b, a = color
    x0 = max(0, x0)
    y0 = max(0, y0)
    x1 = min(w, x1)
    y1 = min(h, y1)
    for y in range(y0, y1):
        row = y * w * 4
        for x in range(x0, x1):
            idx = row + x * 4
            buf[idx] = r
            buf[idx + 1] = g
            buf[idx + 2] = b
            buf[idx + 3] = a


def _draw_text(
    buf: bytearray,
    w: int,
    h: int,
    x: int,
    y: int,
    text: str,
    color: tuple[int, int, int, int],
    scale: int = 2,
    shadow: bool = True,
) -> None:
    """Render crisp ASCII HUD typography onto an RGBA bytearray."""
    clean = (
        text.upper()
        .replace("§", "S")
        .replace("Ī", "I")
        .replace("Ō", "O")
        .replace("ʻ", "")
        .replace("—", "-")
        .replace("–", "-")
        .replace("×", "X")
    )
    cursor_x = x
    advance = 6 * scale
    for ch in clean:
        glyph = _FONT_5X7.get(ch, _FONT_5X7[" "])
        for gy, row_bits in enumerate(glyph):
            for gx, bit in enumerate(row_bits):
                if bit == "1":
                    px = cursor_x + gx * scale
                    py = y + gy * scale
                    if shadow:
                        _fill_rect(buf, w, h, px + 1, py + 1, px + scale + 1, py + scale + 1, (5, 8, 16, 220))
                    _fill_rect(buf, w, h, px, py, px + scale, py + scale, color)
        cursor_x += advance
        if cursor_x + 5 * scale >= w - 4:
            break


def write_banner_png(
    path: Path,
    width: int,
    height: int,
    title: str,
    subtitle: str = "",
    accent_rgb: tuple[int, int, int] = (56, 189, 248),
    bg_rgba: tuple[int, int, int, int] = (11, 17, 32, 245),
    title_scale: int = 2,
) -> Path:
    """Create a crisp dark-studio banner or tile-label PNG."""
    buf = bytearray(width * height * 4)
    _fill_rect(buf, width, height, 0, 0, width, height, bg_rgba)
    # Left accent bar + bottom hairline
    _fill_rect(buf, width, height, 0, 0, 5, height, (*accent_rgb, 255))
    _fill_rect(buf, width, height, 0, height - 1, width, height, (38, 55, 85, 255))

    if subtitle:
        _draw_text(buf, width, height, 14, 7, title, (241, 245, 249, 255), scale=title_scale)
        _draw_text(buf, width, height, 14, 7 + 7 * title_scale + 6, subtitle, (148, 163, 184, 255), scale=1)
    else:
        ty = max(3, (height - 7 * title_scale) // 2)
        _draw_text(buf, width, height, 12, ty, title, (241, 245, 249, 255), scale=title_scale)

    path.write_bytes(encode_rgba_png(width, height, buf))
    return path


def _truncate_words(text: str, max_len: int) -> str:
    """Truncate text cleanly on a word boundary so HUD banners never clip mid-word."""
    if len(text) <= max_len:
        return text
    cut = text[:max_len].rsplit(" ", 1)[0].rstrip(" ,:-(")
    return cut if len(cut) >= max_len // 2 else text[:max_len].rstrip()


def write_telemetry_card_png(
    path: Path,
    width: int,
    height: int,
    entry: dict[str, Any],
    metrics: dict[str, Any],
    probe: dict[str, Any],
) -> Path:
    """Create the 6th-panel live Telemetry & License Card PNG for the 2x3 showcase video."""
    buf = bytearray(width * height * 4)
    _fill_rect(buf, width, height, 0, 0, width, height, (10, 15, 28, 255))
    # Outer technical border + header strip
    _fill_rect(buf, width, height, 0, 0, width, 42, (17, 26, 46, 255))
    _fill_rect(buf, width, height, 0, 0, width, 4, (56, 189, 248, 255))
    _fill_rect(buf, width, height, 0, 42, width, 43, (45, 65, 98, 255))

    _draw_text(buf, width, height, 14, 13, "SOURCE TELEMETRY & LICENSE", (56, 189, 248, 255), scale=2)

    agency = _truncate_words(entry["source_agency"], 28)
    title_short = _truncate_words(entry["title"], 32)
    lic_short = "US GOV PD (17 USC 105)" if "17 U.S.C." in entry["license"] else _truncate_words(entry["license"], 32)

    lines = [
        (f"AGENCY: {agency}", (226, 232, 240, 255)),
        (f"CLIP:   {title_short}", (248, 250, 252, 255)),
        (f"LIC:    {lic_short}", (74, 222, 128, 255)),
        (f"SPEC:   {probe['width']}X{probe['height']} {probe['fps']:.1f}FPS {probe['codec'].upper()} {probe['file_size_mb']:.2f}MB", (148, 163, 184, 255)),
        (f"LUM:    {metrics['mean_luminance']:.1f} (STD {metrics['luminance_std']:.1f})", (251, 191, 36, 255)),
        (f"SOBEL:  {metrics['sobel_edge_energy']:.2f} EDGE ENERGY", (249, 115, 22, 255)),
        (f"MOTION: {metrics['optical_motion_proxy']:.2f} OPTICAL DELTA", (34, 211, 238, 255)),
        (f"ENTROP: RGB {metrics['rgb_color_entropy_bits']:.2f} | HSV {metrics['hsv_color_entropy_bits']:.2f} BITS", (192, 132, 252, 255)),
        (f"LABS:   {', '.join(entry['recommended_labs'][:3])}", (148, 163, 184, 255)),
    ]

    y = 56
    for text, color in lines:
        _draw_text(buf, width, height, 14, y, text, color, scale=1)
        y += 20

    # Mini metric bar visualization at bottom
    bar_y = height - 48
    _fill_rect(buf, width, height, 14, bar_y - 6, width - 14, bar_y - 5, (38, 55, 85, 255))
    bars = [
        ("LUM", min(1.0, metrics["mean_luminance"] / 220.0), (251, 191, 36, 255)),
        ("EDG", min(1.0, metrics["sobel_edge_energy"] / 80.0), (249, 115, 22, 255)),
        ("MOT", min(1.0, metrics["optical_motion_proxy"] / 25.0), (34, 211, 238, 255)),
        ("ENT", min(1.0, metrics["hsv_color_entropy_bits"] / 4.5), (192, 132, 252, 255)),
    ]
    col_w = (width - 28) // len(bars)
    for i, (lbl, frac, col) in enumerate(bars):
        bx = 14 + i * col_w
        bw = col_w - 10
        _draw_text(buf, width, height, bx, bar_y + 2, lbl, (148, 163, 184, 255), scale=1)
        _fill_rect(buf, width, height, bx, bar_y + 14, bx + bw, bar_y + 24, (24, 34, 56, 255))
        _fill_rect(buf, width, height, bx, bar_y + 14, bx + max(4, int(bw * frac)), bar_y + 24, col)

    path.write_bytes(encode_rgba_png(width, height, buf))
    return path


def verify_license_allowed(license_name: str) -> None:
    """Enforce strict public-domain / CC / open-benchmark license guardrail."""
    if license_name not in ALLOWED_LICENSES:
        raise ValueError(f"License '{license_name}' is not on the approved open/public-domain allowlist.")


def download_clip(
    entry: dict[str, Any],
    dest_dir: Path,
    *,
    max_clip_mb: float = 12.0,
    remaining_budget_mb: float = 25.0,
) -> Path:
    """Download a verified direct media asset while strictly enforcing MB caps."""
    verify_license_allowed(entry["license"])
    asset_url = entry.get("direct_asset_url")
    if not asset_url:
        raise ValueError(f"Catalog entry '{entry['id']}' has no direct_asset_url.")

    cap_mb = min(max_clip_mb, remaining_budget_mb)
    cap_bytes = int(cap_mb * 1024 * 1024)
    if cap_bytes <= 0:
        raise ValueError("Remaining download disk budget exhausted.")

    url_path = asset_url.split("?", 1)[0]
    ext = Path(url_path).suffix.lower()
    if ext not in (".mp4", ".webm", ".ogv", ".y4m", ".mov", ".mkv"):
        ext = ".mp4"
    dest_dir.mkdir(parents=True, exist_ok=True)
    out_path = dest_dir / f"{entry['id']}{ext}"

    if out_path.exists() and out_path.stat().st_size > 10_000:
        if out_path.stat().st_size <= int(max_clip_mb * 1024 * 1024):
            return out_path
        out_path.unlink()

    req = urllib.request.Request(asset_url, headers={"User-Agent": USER_AGENT})
    tmp_path = out_path.with_suffix(out_path.suffix + ".part")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            cl = resp.headers.get("Content-Length")
            if cl and cl.isdigit() and int(cl) > cap_bytes:
                raise ValueError(
                    f"Asset {entry['id']} size ({int(cl) / (1024 * 1024):.2f} MB) exceeds cap ({cap_mb:.2f} MB)."
                )
            written = 0
            with tmp_path.open("wb") as fh:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > cap_bytes:
                        raise ValueError(
                            f"Download aborted: {entry['id']} exceeded cap ({cap_mb:.2f} MB)."
                        )
                    fh.write(chunk)
        tmp_path.replace(out_path)
        return out_path
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def probe_video(path: Path) -> dict[str, Any]:
    """Extract media metadata via ffprobe."""
    cmd = [
        "ffprobe",
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(proc.stdout)
    vstreams = [s for s in data.get("streams", []) if s.get("codec_type") == "video"]
    if not vstreams:
        raise RuntimeError(f"No video stream found in {path}")
    vs = vstreams[0]
    fmt = data.get("format", {})

    fps_raw = vs.get("avg_frame_rate") or vs.get("r_frame_rate") or "24/1"
    if "/" in str(fps_raw):
        num, den = str(fps_raw).split("/", 1)
        fps = float(num) / float(den) if float(den) > 0 else 24.0
    else:
        fps = float(fps_raw)

    duration_s = float(fmt.get("duration") or vs.get("duration") or 0.0)
    if duration_s <= 0 and vs.get("nb_frames") and fps > 0:
        duration_s = float(vs["nb_frames"]) / fps
    if duration_s <= 0:
        # Fallback for raw Y4M streams where container duration is omitted
        cnt = subprocess.run(
            ["ffprobe", "-v", "quiet", "-count_frames", "-select_streams", "v:0",
             "-show_entries", "stream=nb_read_frames", "-of", "default=nw=1:nk=1", str(path)],
            capture_output=True, text=True, check=False,
        )
        if cnt.stdout.strip().isdigit() and fps > 0:
            duration_s = int(cnt.stdout.strip()) / fps

    size_bytes = path.stat().st_size
    bitrate_bps = float(fmt.get("bit_rate") or vs.get("bit_rate") or 0.0)
    if bitrate_bps <= 0 and duration_s > 0:
        bitrate_bps = (size_bytes * 8.0) / duration_s

    return {
        "codec": str(vs.get("codec_name", "unknown")),
        "pix_fmt": str(vs.get("pix_fmt", "unknown")),
        "width": int(vs.get("width", 0)),
        "height": int(vs.get("height", 0)),
        "fps": round(fps, 3),
        "duration_s": round(duration_s, 3),
        "bitrate_kbps": round(bitrate_bps / 1000.0, 1),
        "file_size_bytes": size_bytes,
        "file_size_mb": round(size_bytes / (1024 * 1024), 3),
    }


def _shannon_entropy(counts: list[int], total: int) -> float:
    if total <= 0:
        return 0.0
    ent = 0.0
    inv = 1.0 / total
    for c in counts:
        if c > 0:
            p = c * inv
            ent -= p * math.log2(p)
    return ent


def compute_frame_metrics(rgb_bytes: bytes, width: int, height: int) -> tuple[dict[str, float], list[float]]:
    """Compute Rec.709 luminance, Sobel edge energy, and RGB/HSV Shannon color entropy."""
    n_pixels = width * height
    if len(rgb_bytes) != n_pixels * 3:
        raise ValueError(f"Expected {n_pixels * 3} RGB bytes, got {len(rgb_bytes)}")

    luma = [0.0] * n_pixels
    r_hist = [0] * 32
    g_hist = [0] * 32
    b_hist = [0] * 32
    h_hist = [0] * 24
    s_hist = [0] * 16
    v_hist = [0] * 16

    sum_y = 0.0
    sum_y2 = 0.0
    mv = memoryview(rgb_bytes)
    for i in range(n_pixels):
        off = i * 3
        r = mv[off]
        g = mv[off + 1]
        b = mv[off + 2]
        y = 0.2126 * r + 0.7152 * g + 0.0722 * b
        luma[i] = y
        sum_y += y
        sum_y2 += y * y
        r_hist[r >> 3] += 1
        g_hist[g >> 3] += 1
        b_hist[b >> 3] += 1

        # Subsample every 2nd pixel for fast exact HSV color entropy
        if (i & 1) == 0:
            hh, ss, vv = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
            h_hist[min(23, int(hh * 24))] += 1
            s_hist[min(15, int(ss * 16))] += 1
            v_hist[min(15, int(vv * 16))] += 1

    mean_y = sum_y / n_pixels
    var_y = max(0.0, (sum_y2 / n_pixels) - mean_y * mean_y)
    std_y = math.sqrt(var_y)

    # 3x3 Sobel gradient magnitude energy across interior pixels
    sobel_sum = 0.0
    sobel_cnt = 0
    for row in range(1, height - 1):
        r_prev = (row - 1) * width
        r_curr = row * width
        r_next = (row + 1) * width
        for col in range(1, width - 1):
            tl = luma[r_prev + col - 1]
            tc = luma[r_prev + col]
            tr = luma[r_prev + col + 1]
            ml = luma[r_curr + col - 1]
            mr = luma[r_curr + col + 1]
            bl = luma[r_next + col - 1]
            bc = luma[r_next + col]
            br = luma[r_next + col + 1]
            gx = -tl + tr - 2.0 * ml + 2.0 * mr - bl + br
            gy = -tl - 2.0 * tc - tr + bl + 2.0 * bc + br
            sobel_sum += math.hypot(gx, gy)
            sobel_cnt += 1

    sobel_energy = sobel_sum / sobel_cnt if sobel_cnt > 0 else 0.0

    rgb_ent = (
        _shannon_entropy(r_hist, n_pixels)
        + _shannon_entropy(g_hist, n_pixels)
        + _shannon_entropy(b_hist, n_pixels)
    ) / 3.0
    hsv_n = (n_pixels + 1) // 2
    hsv_ent = (
        _shannon_entropy(h_hist, hsv_n)
        + _shannon_entropy(s_hist, hsv_n)
        + _shannon_entropy(v_hist, hsv_n)
    ) / 3.0

    metrics = {
        "mean_luminance": round(mean_y, 3),
        "luminance_std": round(std_y, 3),
        "sobel_edge_energy": round(sobel_energy, 3),
        "rgb_color_entropy_bits": round(rgb_ent, 3),
        "hsv_color_entropy_bits": round(hsv_ent, 3),
    }
    return metrics, luma


def compute_optical_motion_proxy(luma_prev: list[float], luma_curr: list[float], width: int, height: int) -> float:
    """Compute inter-frame optical motion proxy (mean |I_t| luminance displacement)."""
    if len(luma_prev) != len(luma_curr) or not luma_prev:
        return 0.0
    diff_sum = 0.0
    n = len(luma_prev)
    for a, b in zip(luma_prev, luma_curr):
        diff_sum += abs(b - a)
    return round(diff_sum / n, 3)


def analyze_video_metrics(
    path: Path,
    probe: dict[str, Any],
    *,
    max_samples: int = 18,
    analysis_width: int = 160,
) -> dict[str, Any]:
    """Decode sampled RGB24 frames in-memory and compute video-level visual telemetry."""
    dur = max(0.5, float(probe.get("duration_s") or 5.0))
    # Sample evenly across the clip (avoiding very start/end fade edges on longer clips)
    sample_fps = min(3.0, max(0.25, max_samples / dur))
    aspect = (probe["height"] / probe["width"]) if probe["width"] > 0 else (9.0 / 16.0)
    aw = analysis_width
    ah = max(32, int(round(aw * aspect / 2.0) * 2))

    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        str(path),
        "-vf",
        f"fps={sample_fps:.4f},scale={aw}:{ah}",
        "-frames:v",
        str(max_samples),
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "pipe:1",
    ]
    proc = subprocess.run(cmd, capture_output=True, check=True)
    frame_bytes = aw * ah * 3
    raw = proc.stdout
    n_frames = len(raw) // frame_bytes
    if n_frames == 0:
        raise RuntimeError(f"FFmpeg decoded 0 frames from {path}")

    per_frame: list[dict[str, float]] = []
    lumas: list[list[float]] = []
    motions: list[float] = []

    for idx in range(n_frames):
        chunk = raw[idx * frame_bytes : (idx + 1) * frame_bytes]
        fm, luma = compute_frame_metrics(chunk, aw, ah)
        fm["timestamp_s"] = round(idx / sample_fps, 2)
        if lumas:
            mot = compute_optical_motion_proxy(lumas[-1], luma, aw, ah)
            motions.append(mot)
            fm["optical_motion_proxy"] = mot
        else:
            fm["optical_motion_proxy"] = 0.0
        per_frame.append(fm)
        lumas.append(luma)

    # Pick optimal well-lit, high-detail non-black representative frame (preferring middle segment)
    best_idx = 0
    best_score = -1.0
    for idx, fm in enumerate(per_frame):
        lum = fm["mean_luminance"]
        if lum < 18.0:
            exposure_factor = 0.05
        elif lum > 235.0:
            exposure_factor = 0.5
        else:
            exposure_factor = 1.0 - abs(lum - 115.0) / 180.0
        # Slight preference for timestamps that still have >= 4.5s remaining for the showcase loop
        ts = fm["timestamp_s"]
        margin_bonus = 1.15 if (dur > 6.0 and 0.5 <= ts <= max(1.0, dur - 4.6)) else 1.0
        score = (
            exposure_factor
            * (fm["sobel_edge_energy"] + 5.0)
            * (fm["luminance_std"] + 5.0)
            * (fm["hsv_color_entropy_bits"] + 0.5)
            * margin_bonus
        )
        if score > best_score:
            best_score = score
            best_idx = idx

    best_ts = per_frame[best_idx]["timestamp_s"]
    dark_frames = sum(1 for f in per_frame if f["mean_luminance"] < 14.0)

    return {
        "sampled_frames": n_frames,
        "analysis_resolution": f"{aw}x{ah}",
        "mean_luminance": round(sum(f["mean_luminance"] for f in per_frame) / n_frames, 2),
        "luminance_std": round(sum(f["luminance_std"] for f in per_frame) / n_frames, 2),
        "sobel_edge_energy": round(sum(f["sobel_edge_energy"] for f in per_frame) / n_frames, 2),
        "optical_motion_proxy": round(sum(motions) / len(motions), 2) if motions else 0.0,
        "rgb_color_entropy_bits": round(sum(f["rgb_color_entropy_bits"] for f in per_frame) / n_frames, 3),
        "hsv_color_entropy_bits": round(sum(f["hsv_color_entropy_bits"] for f in per_frame) / n_frames, 3),
        "dark_frame_ratio": round(dark_frames / n_frames, 3),
        "best_timestamp_s": best_ts,
        "best_frame_metrics": per_frame[best_idx],
    }


def detect_black_seconds(path: Path) -> float:
    """Verify black-frame intervals in seconds using FFmpeg blackdetect."""
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-i",
        str(path),
        "-vf",
        "blackdetect=d=0.1:pix_th=0.10",
        "-an",
        "-f",
        "null",
        "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    durations = [float(m) for m in re.findall(r"black_duration:([0-9.]+)", proc.stderr)]
    return round(sum(durations), 3)


def build_variation_filter_expr(var_key: str, width: int, height: int) -> str:
    """Return deterministic FFmpeg filtergraph chain for a named visual variation."""
    base = f"scale={width}:{height}:flags=lanczos:force_original_aspect_ratio=increase,crop={width}:{height},setsar=1"
    if var_key == "original":
        return f"{base},format=rgb24"
    if var_key == "biolum_caustics":
        return (
            f"{base},"
            "eq=contrast=1.24:brightness=-0.05:saturation=1.48:gamma=0.92,"
            "colorbalance=rs=-0.24:gs=0.08:bs=0.30:rm=-0.30:gm=0.20:bm=0.28:rh=-0.10:gh=0.24:bh=0.20,"
            "unsharp=5:5:1.25:5:5:0.0,"
            "vignette=PI/4.5,format=rgb24"
        )
    if var_key == "kodak_35mm":
        return (
            f"{base},"
            "curves=r='0/0.02 0.25/0.22 0.55/0.59 0.85/0.92 1/0.98'"
            ":g='0/0.01 0.25/0.23 0.5/0.51 0.85/0.87 1/0.96'"
            ":b='0/0.06 0.25/0.24 0.5/0.46 0.85/0.77 1/0.88',"
            "eq=contrast=1.10:saturation=1.16,"
            "noise=alls=7:allf=t+u,"
            "vignette=PI/5,format=rgb24"
        )
    if var_key == "stereo_anaglyph":
        return (
            f"{base},"
            "unsharp=5:5:0.85:5:5:0.0,"
            "format=rgba,"
            "rgbashift=rh=7:gh=-7:bh=-7:edge=smear,"
            "eq=contrast=1.14:saturation=1.20,format=rgb24"
        )
    if var_key == "thermal_emissive":
        # Ironbow blackbody luminance LUT + Sobel structural edge telemetry overlay
        return (
            f"{base},format=gray,split=2[th_a][th_b];"
            "[th_a]format=rgb24,lutrgb="
            "r='clip(val*2.15-38,0,255)':"
            "g='clip(val*1.85-130,0,255)':"
            "b='clip(215-abs(val-68)*2.9,0,255)'[th_lut];"
            "[th_b]sobel,eq=contrast=1.7:brightness=0.04,format=rgb24,lutrgb="
            "r='val':g='clip(val*0.82,0,255)':b='clip(val*0.25,0,255)'[th_edge];"
            "[th_lut][th_edge]blend=all_mode=screen:all_opacity=0.45,format=rgb24"
        )
    raise ValueError(f"Unknown variation key: {var_key}")


def _render_single_variation_still(
    src_video: Path,
    timestamp_s: float,
    var_key: str,
    width: int,
    height: int,
    out_png: Path,
) -> dict[str, float]:
    """Render one variation frame at timestamp_s and return its measured visual metrics."""
    expr = build_variation_filter_expr(var_key, width, height)
    if "[" in expr:
        fc = f"[0:v]{expr}[vout]"
    else:
        fc = f"[0:v]{expr}[vout]"

    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-ss",
        f"{timestamp_s:.2f}",
        "-i",
        str(src_video),
        "-filter_complex",
        fc,
        "-map",
        "[vout]",
        "-frames:v",
        "1",
        str(out_png),
    ]
    subprocess.run(cmd, check=True)

    # Measure rendered frame metrics (downsampled to 160px wide for speed)
    raw_proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(out_png), "-vf", "scale=160:90", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
        capture_output=True,
        check=True,
    )
    fm, _ = compute_frame_metrics(raw_proc.stdout, 160, 90)
    return fm


def build_contact_sheet(
    clip_records: list[dict[str, Any]],
    out_png: Path,
    tmpdir: Path,
    *,
    tile_w: int = 400,
    tile_h: int = 224,
) -> dict[str, dict[str, dict[str, float]]]:
    """Render a crisp 3-row x 5-column dark-studio multi-variation contact sheet PNG."""
    n_cols = len(VARIATIONS)
    pad = 10
    header_h = 68
    col_hdr_h = 34
    row_hdr_h = 34

    total_w = pad + n_cols * (tile_w + pad)
    top_banner = write_banner_png(
        tmpdir / "sheet_top.png",
        total_w,
        header_h,
        "TELEION OPEN MEDIA LAB - PUBLIC-DOMAIN MULTI-VARIATION MATRIX",
        "US FEDERAL GOV (17 USC 105) & OPEN BENCHMARK CLIPS | ORIGINAL VS 4 REAL SHADER/LOOK PASSES",
        accent_rgb=(56, 189, 248),
        bg_rgba=(9, 14, 26, 255),
        title_scale=2,
    )

    # Column header strip
    col_tiles: list[Path] = []
    for var in VARIATIONS:
        cp = write_banner_png(
            tmpdir / f"col_{var['key']}.png",
            tile_w,
            col_hdr_h,
            var["label"],
            accent_rgb=var["accent_rgb"],
            bg_rgba=(15, 23, 42, 255),
            title_scale=2,
        )
        col_tiles.append(cp)

    col_strip = tmpdir / "col_strip.png"
    _hstack_with_padding(col_tiles, col_strip, pad=pad, bg_hex="090e1a")

    row_strips: list[Path] = [top_banner, col_strip]
    variation_metrics_by_clip: dict[str, dict[str, dict[str, float]]] = {}

    for rec in clip_records:
        cid = rec["entry"]["id"]
        src_path = Path(rec["local_path"])
        ts = float(rec["metrics"]["best_timestamp_s"])
        m = rec["metrics"]
        p = rec["probe"]
        lic_tag = "17 USC 105 PD" if "17 U.S.C." in rec["entry"]["license"] else rec["entry"]["license"][:22]
        row_title = f"{rec['entry']['source_agency']} | {_truncate_words(rec['entry']['title'], 46)} | {lic_tag}"
        row_sub = (
            f"{p['width']}X{p['height']} {p['fps']:.1f}FPS {p['file_size_mb']:.2f}MB | "
            f"T={ts:.1f}S | LUM {m['mean_luminance']:.1f} | SOBEL {m['sobel_edge_energy']:.1f} | "
            f"MOTION {m['optical_motion_proxy']:.2f} | RGB/HSV ENTROPY {m['rgb_color_entropy_bits']:.2f}/{m['hsv_color_entropy_bits']:.2f} BITS"
        )
        row_hdr = write_banner_png(
            tmpdir / f"row_hdr_{cid}.png",
            total_w,
            row_hdr_h + 12,
            row_title,
            row_sub,
            accent_rgb=(74, 222, 128),
            bg_rgba=(13, 21, 38, 255),
            title_scale=1,
        )
        row_strips.append(row_hdr)

        tile_paths: list[Path] = []
        variation_metrics_by_clip[cid] = {}
        for var in VARIATIONS:
            tp = tmpdir / f"tile_{cid}_{var['key']}.png"
            vmetrics = _render_single_variation_still(src_path, ts, var["key"], tile_w, tile_h, tp)
            variation_metrics_by_clip[cid][var["key"]] = vmetrics
            tile_paths.append(tp)

        row_img = tmpdir / f"row_tiles_{cid}.png"
        _hstack_with_padding(tile_paths, row_img, pad=pad, bg_hex="090e1a")
        row_strips.append(row_img)

    # Vertical stack all rows with subtle vertical breathing pad
    inputs: list[str] = []
    f_parts: list[str] = []
    v_labels: list[str] = []
    for i, rp in enumerate(row_strips):
        inputs.extend(["-i", str(rp)])
        extra_bottom = 8 if i >= 2 else 4
        f_parts.append(f"[{i}:v]pad=iw:ih+{extra_bottom}:0:0:color=0x090e1a[r{i}]")
        v_labels.append(f"[r{i}]")
    f_parts.append(f"{''.join(v_labels)}vstack=inputs={len(row_strips)}[sheet]")

    out_png.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(f_parts), "-map", "[sheet]", str(out_png)],
        check=True,
    )
    return variation_metrics_by_clip


def _hstack_with_padding(tile_paths: list[Path], out_path: Path, *, pad: int = 10, bg_hex: str = "090e1a") -> None:
    inputs: list[str] = []
    parts: list[str] = []
    labels: list[str] = []
    for i, tp in enumerate(tile_paths):
        inputs.extend(["-i", str(tp)])
        left_pad = pad if i == 0 else 0
        parts.append(f"[{i}:v]pad=iw+{left_pad + pad}:ih:{left_pad}:0:color=0x{bg_hex}[t{i}]")
        labels.append(f"[t{i}]")
    parts.append(f"{''.join(labels)}hstack=inputs={len(tile_paths)}[row]")
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(parts), "-map", "[row]", str(out_path)],
        check=True,
    )


def build_showcase_video(
    clip_records: list[dict[str, Any]],
    out_mp4: Path,
    tmpdir: Path,
    *,
    segment_seconds: float = 4.5,
    fps: int = 24,
) -> dict[str, Any]:
    """Render compact 1280x720 2x3 animated multi-variation showcase H.264 MP4 (<= 8 MB, 0 black seconds)."""
    tile_w = 420
    tile_h = 310
    top_h = 56
    canvas_w = 1280
    canvas_h = 720
    # 3 tiles * 420 = 1260 + 4*5px gaps = 1280; 2 tiles * 310 = 620 + top_h(56) + 3*14px gaps ~ 720
    gx = 5
    gy = 12
    x_pos = [gx, gx * 2 + tile_w, gx * 3 + tile_w * 2]
    y_pos = [top_h + gy, top_h + gy * 2 + tile_h]

    # Pre-render variation pill overlays once
    pill_paths: dict[str, Path] = {}
    for var in VARIATIONS:
        pp = tmpdir / f"pill_{var['key']}.png"
        write_banner_png(
            pp,
            236,
            28,
            var["short_label"],
            accent_rgb=var["accent_rgb"],
            bg_rgba=(9, 14, 26, 215),
            title_scale=2,
        )
        pill_paths[var["key"]] = pp

    seg_files: list[Path] = []
    for idx, rec in enumerate(clip_records):
        src = Path(rec["local_path"])
        entry = rec["entry"]
        probe = rec["probe"]
        metrics = rec["metrics"]

        dur = max(1.0, float(probe["duration_s"] or 5.0))
        start_s = float(metrics["best_timestamp_s"])
        if dur > segment_seconds + 0.5:
            start_s = min(start_s, max(0.0, dur - segment_seconds - 0.2))
            loop_args: list[str] = ["-ss", f"{start_s:.2f}", "-t", f"{segment_seconds:.2f}"]
        else:
            # Short benchmark clip (e.g. 15fps Y4M): loop seamlessly so every segment has full motion
            loop_args = ["-stream_loop", "-1", "-t", f"{segment_seconds:.2f}"]

        banner_png = write_banner_png(
            tmpdir / f"vid_hdr_{idx}.png",
            canvas_w,
            top_h,
            f"TELEION OPEN MEDIA LAB | {entry['source_agency']} - {_truncate_words(entry['title'], 38)}",
            f"LICENSE: {entry['license']} | 2X3 LIVE MULTI-VARIATION + TELEMETRY BENCHMARK",
            accent_rgb=(56, 189, 248),
            bg_rgba=(10, 16, 30, 255),
            title_scale=2,
        )
        card_png = write_telemetry_card_png(
            tmpdir / f"vid_card_{idx}.png",
            tile_w,
            tile_h,
            entry,
            metrics,
            probe,
        )

        # Build FFmpeg filtergraph combining 5 live animated variation tiles + telemetry card + header
        cmd_inputs = [
            *loop_args, "-i", str(src),              # 0: source clip
            "-loop", "1", "-i", str(banner_png),     # 1: top header banner
            "-loop", "1", "-i", str(card_png),       # 2: 6th tile telemetry card
            "-loop", "1", "-i", str(pill_paths["original"]),         # 3
            "-loop", "1", "-i", str(pill_paths["biolum_caustics"]),  # 4
            "-loop", "1", "-i", str(pill_paths["kodak_35mm"]),       # 5
            "-loop", "1", "-i", str(pill_paths["thermal_emissive"]), # 6
            "-loop", "1", "-i", str(pill_paths["stereo_anaglyph"]),  # 7
        ]

        fc_lines: list[str] = [
            f"color=c=0x090e1a:s={canvas_w}x{canvas_h}:r={fps}:d={segment_seconds:.2f}[bg]",
            f"[0:v]fps={fps},setpts=PTS-STARTPTS,split=5[s0][s1][s2][s3][s4]",
        ]

        for v_i, var in enumerate(VARIATIONS):
            expr = build_variation_filter_expr(var["key"], tile_w, tile_h)
            if "[" in expr:
                # Replace internal split tags with unique prefix per tile
                expr_u = expr.replace("th_a", f"th_a{v_i}").replace("th_b", f"th_b{v_i}").replace("th_lut", f"th_lut{v_i}").replace("th_edge", f"th_edge{v_i}")
                fc_lines.append(f"[s{v_i}]{expr_u}[raw{v_i}]")
            else:
                fc_lines.append(f"[s{v_i}]{expr}[raw{v_i}]")
            fc_lines.append(f"[raw{v_i}][{3 + v_i}:v]overlay=8:8:shortest=1[tile{v_i}]")

        # Composite onto 1280x720 canvas (2x3 layout: 5 animated variations + 6th telemetry card)
        fc_lines.extend([
            "[bg][1:v]overlay=0:0:shortest=1[c0]",
            f"[c0][tile0]overlay={x_pos[0]}:{y_pos[0]}:shortest=1[c1]",
            f"[c1][tile1]overlay={x_pos[1]}:{y_pos[0]}:shortest=1[c2]",
            f"[c2][tile2]overlay={x_pos[2]}:{y_pos[0]}:shortest=1[c3]",
            f"[c3][tile3]overlay={x_pos[0]}:{y_pos[1]}:shortest=1[c4]",
            f"[c4][tile4]overlay={x_pos[1]}:{y_pos[1]}:shortest=1[c5]",
            f"[c5][2:v]overlay={x_pos[2]}:{y_pos[1]}:shortest=1,format=yuv420p[vout]",
        ])

        seg_mp4 = tmpdir / f"seg_{idx}.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                *cmd_inputs,
                "-filter_complex", ";".join(fc_lines),
                "-map", "[vout]",
                "-t", f"{segment_seconds:.2f}",
                "-c:v", "libx264",
                "-preset", "medium",
                "-crf", "23",
                "-pix_fmt", "yuv420p",
                "-an",
                str(seg_mp4),
            ],
            check=True,
        )
        seg_files.append(seg_mp4)

    # Concatenate segments into final compact H.264 showcase MP4
    concat_txt = tmpdir / "concat.txt"
    concat_txt.write_text("".join(f"file '{sf.as_posix()}'\n" for sf in seg_files), encoding="utf-8")
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-c:v", "libx264", "-preset", "medium", "-crf", "23",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an",
            str(out_mp4),
        ],
        check=True,
    )

    # Re-encode at higher CRF if somehow above 8 MB guardrail
    if out_mp4.stat().st_size > 8 * 1024 * 1024:
        reenc = tmpdir / "reenc.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-i", str(out_mp4),
                "-c:v", "libx264", "-preset", "slow", "-crf", "27",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an",
                str(reenc),
            ],
            check=True,
        )
        reenc.replace(out_mp4)

    show_probe = probe_video(out_mp4)
    black_s = detect_black_seconds(out_mp4)
    return {
        "path": out_mp4.name,
        "probe": show_probe,
        "black_seconds": black_s,
        "within_8mb_cap": show_probe["file_size_mb"] <= 8.0,
    }


def run_pipeline(
    catalog_path: Path,
    selected_ids: list[str],
    download_dir: Path,
    out_dir: Path,
    *,
    max_clip_mb: float = 12.0,
    max_total_download_mb: float = 25.0,
    showcase_seconds: float = 4.5,
) -> dict[str, Any]:
    """Execute end-to-end download -> telemetry -> contact sheet -> showcase video pipeline."""
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    by_id = {e["id"]: e for e in catalog["entries"]}

    clip_records: list[dict[str, Any]] = []
    downloaded_mb = 0.0

    for cid in selected_ids:
        if cid not in by_id:
            raise KeyError(f"Catalog ID '{cid}' not found in {catalog_path}")
        entry = by_id[cid]
        remaining = max(0.0, max_total_download_mb - downloaded_mb)
        local_path = download_clip(
            entry,
            download_dir,
            max_clip_mb=max_clip_mb,
            remaining_budget_mb=remaining,
        )
        probe = probe_video(local_path)
        downloaded_mb += probe["file_size_mb"]
        if downloaded_mb > max_total_download_mb + 0.05:
            raise RuntimeError(f"Total download size {downloaded_mb:.2f} MB exceeded cap {max_total_download_mb:.2f} MB")

        metrics = analyze_video_metrics(local_path, probe)
        black_s = detect_black_seconds(local_path)
        metrics["source_black_seconds"] = black_s

        clip_records.append({
            "entry": entry,
            "local_path": str(local_path),
            "local_filename": local_path.name,
            "probe": probe,
            "metrics": metrics,
        })

    contact_sheet_path = out_dir / "gov_media_variations_contact_sheet.png"
    showcase_mp4_path = out_dir / "Gov-Open-Media-Variations-Showcase.mp4"

    with tempfile.TemporaryDirectory(prefix="teleion_open_media_") as td:
        tmpdir = Path(td)
        var_metrics = build_contact_sheet(clip_records, contact_sheet_path, tmpdir)
        showcase_info = build_showcase_video(
            clip_records,
            showcase_mp4_path,
            tmpdir,
            segment_seconds=showcase_seconds,
        )

    contact_mb = round(contact_sheet_path.stat().st_size / (1024 * 1024), 3)
    rendered_mb = round(contact_mb + showcase_info["probe"]["file_size_mb"], 3)

    report = {
        "schema_version": "1.0.0",
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "guardrails": {
            "max_clip_mb": max_clip_mb,
            "max_total_download_mb": max_total_download_mb,
            "actual_total_download_mb": round(downloaded_mb, 3),
            "actual_rendered_outputs_mb": rendered_mb,
            "combined_media_mb": round(downloaded_mb + rendered_mb, 3),
            "within_65mb_total_budget": (downloaded_mb + rendered_mb) < 65.0,
        },
        "variations": [
            {"key": v["key"], "label": v["label"], "description": v["description"]}
            for v in VARIATIONS
        ],
        "clips": [
            {
                "id": rec["entry"]["id"],
                "title": rec["entry"]["title"],
                "category": rec["entry"]["category"],
                "source_agency": rec["entry"]["source_agency"],
                "license": rec["entry"]["license"],
                "url": rec["entry"]["url"],
                "direct_asset_url": rec["entry"]["direct_asset_url"],
                "local_filename": rec["local_filename"],
                "recommended_labs": rec["entry"]["recommended_labs"],
                "learning_objectives": rec["entry"]["learning_objectives"],
                "probe": rec["probe"],
                "metrics": rec["metrics"],
                "variation_frame_metrics": var_metrics.get(rec["entry"]["id"], {}),
            }
            for rec in clip_records
        ],
        "outputs": {
            "contact_sheet": {
                "filename": contact_sheet_path.name,
                "file_size_mb": contact_mb,
            },
            "showcase_video": showcase_info,
        },
    }

    report_path = out_dir / "telemetry_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Download public-domain clips under strict MB caps, compute visual telemetry, and render multi-variation comparisons."
    )
    parser.add_argument("--catalog", type=Path, default=REPO_ROOT / "catalog" / "open_video_catalog.json")
    parser.add_argument(
        "--ids",
        default="nasa-iss-earth-views-2019,usgs-kilauea-lava-churning,xiph-derf-bus-qcif-15fps",
        help="Comma-separated catalog IDs to download and process",
    )
    parser.add_argument("--max-clip-mb", type=float, default=12.0, help="Hard per-clip download cap in MB")
    parser.add_argument("--max-total-download-mb", type=float, default=25.0, help="Hard total download cap in MB")
    parser.add_argument("--download-dir", type=Path, default=REPO_ROOT / "fetched_sources")
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "outputs")
    parser.add_argument("--showcase-seconds", type=float, default=4.5, help="Seconds per clip in showcase MP4")
    args = parser.parse_args(argv)

    selected_ids = [x.strip() for x in args.ids.split(",") if x.strip()]
    report = run_pipeline(
        args.catalog,
        selected_ids,
        args.download_dir,
        args.out_dir,
        max_clip_mb=args.max_clip_mb,
        max_total_download_mb=args.max_total_download_mb,
        showcase_seconds=args.showcase_seconds,
    )
    g = report["guardrails"]
    sh = report["outputs"]["showcase_video"]
    print(
        f"DONE | clips={len(report['clips'])} | downloaded={g['actual_total_download_mb']} MB | "
        f"rendered={g['actual_rendered_outputs_mb']} MB | combined={g['combined_media_mb']} MB | "
        f"showcase_black_s={sh['black_seconds']} | showcase_mb={sh['probe']['file_size_mb']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
