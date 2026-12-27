#!/usr/bin/env python3
"""map_to_ground_renderer.py — Reusable Mixed-Style Map-to-Ground 1080p Geofilm Renderer.

Renders compact, broadcast-QA-compliant 1080p H.264/AAC MP4 films directly from
schema-validated storyboard specs (board/<slug>-story.json), transitioning cleanly through:
  Question Hook -> 3D US Locator Map -> 5-Scale USGS NAIP/3DEP Zoom & 3D Terrain
  -> Dated Satellite Sequence -> Ground Photo / Public-Domain DVIDS B-Roll -> Source Ledger

Low RAM & disk footprint: streams RGB frames directly to ffmpeg stdin, uses O(N)
cumsum DSP audio envelopes, and outputs ~15-20 MB per ~44s 1080p master compliant
with atlas/week/publish/src/check.py.
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFont

ROOT = Path(__file__).resolve().parents[1]
WEEK = ROOT.parent
SOURCE = ROOT / "source"
BOARD = ROOT / "board"
FILMS = ROOT / "films"
WORK = ROOT / "work" / "m2g_render"

FFMPEG = "/opt/homebrew/bin/ffmpeg"
FFPROBE = "/opt/homebrew/bin/ffprobe"

W, H = 1920, 1080
FPS = 30
SR = 48000

FONT_SERIF = "/System/Library/Fonts/Supplemental/Georgia.ttf"
FONT_SANS = "/System/Library/Fonts/SFNS.ttf"
FONT_MONO = "/System/Library/Fonts/SFNSMono.ttf"

SITE_CFG = {
    "lake": {
        "mp4": "Lake-Mead.mp4",
        "title": "Lake Mead",
        "coords": "36.069°N, 114.735°W",
        "fips": {"32003", "04015"},
        "map_pt": (-327576, 29995),
        "state_label": "LAKE MEAD · NV / AZ",
        "hook_img": "lake_mead.png",
        "accent": (244, 178, 98),
        "chord_hz": [146.83, 174.61, 220.00, 261.63, 329.63],  # D minor 9
        "voice": "Samantha",
    },
    "port": {
        "mp4": "Long-Beach-Port.mp4",
        "title": "Port of Long Beach",
        "coords": "33.750°N, 118.201°W",
        "fips": {"06037"},
        "map_pt": (-398111, 51500),
        "state_label": "SAN PEDRO BAY · CA",
        "hook_img": "longbeach_oli_2021283_lrg.jpg",
        "accent": (106, 200, 232),
        "chord_hz": [130.81, 155.56, 196.00, 233.08, 293.66],  # C minor 9
        "voice": "Samantha",
    },
    "lock": {
        "mp4": "Chicago-Harbor-Lock-M2G.mp4",
        "title": "Chicago Harbor Lock",
        "coords": "41.8884°N, 87.6064°W",
        "fips": {"17031"},
        "map_pt": (152000, -81127),
        "state_label": "CHICAGO HARBOR LOCK · IL",
        "hook_img": "iss041e103791_lrg.jpg",
        "accent": (120, 214, 175),
        "chord_hz": [164.81, 196.00, 246.94, 293.66, 369.99],  # E minor 9
        "voice": "Samantha",
    },
}


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


F_HOOK = font(FONT_SERIF, 62)
F_SUB = font(FONT_SANS, 28)
F_TITLE_LG = font(FONT_SERIF, 54)
F_HUD = font(FONT_MONO, 21)
F_HUD_SM = font(FONT_MONO, 17)
F_HUD_BOLD = font(FONT_MONO, 23)
F_LABEL = font(FONT_SANS, 24)


def ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def ease_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def fast_boxcar(x: np.ndarray, win: int) -> np.ndarray:
    """O(N) moving average via cumsum — 4,000x faster than direct np.convolve on large windows."""
    w = max(1, int(win))
    if w == 1:
        return x.copy()
    pad_l = w // 2
    pad_r = w - 1 - pad_l
    xp = np.pad(x, (pad_l, pad_r), mode="edge")
    cs = np.concatenate(([0.0], np.cumsum(xp, dtype=np.float64)))
    return (cs[w:] - cs[:-w]) / float(w)


def wrap_text(text: str, fnt: ImageFont.FreeTypeFont, max_w: int) -> List[str]:
    words = text.split()
    lines, cur = [], []
    dummy = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    for w in words:
        cand = " ".join(cur + [w])
        if dummy.textlength(cand, font=fnt) <= max_w or not cur:
            cur.append(w)
        else:
            lines.append(" ".join(cur))
            cur = [w]
    if cur:
        lines.append(" ".join(cur))
    return lines


def cover_crop(img: Image.Image, target_w: int, target_h: int, cx: float = 0.5, cy: float = 0.5, zoom: float = 1.0) -> Image.Image:
    iw, ih = img.size
    target_ar = target_w / target_h
    src_ar = iw / ih
    if src_ar > target_ar:
        crop_h = ih / zoom
        crop_w = crop_h * target_ar
    else:
        crop_w = iw / zoom
        crop_h = crop_w / target_ar
    x0 = max(0.0, min(iw - crop_w, cx * iw - crop_w / 2.0))
    y0 = max(0.0, min(ih - crop_h, cy * ih - crop_h / 2.0))
    return img.crop((x0, y0, x0 + crop_w, y0 + crop_h)).resize((target_w, target_h), Image.Resampling.BILINEAR)


def load_dem_clean(path: Path) -> np.ndarray:
    arr = np.array(Image.open(path), dtype=np.float32)
    valid = np.isfinite(arr) & (np.abs(arr) < 12000.0) & (arr > -500.0)
    if np.any(valid):
        med = float(np.median(arr[valid]))
        return np.where(valid, arr, med)
    return np.zeros_like(arr, dtype=np.float32)


def hillshade_rgb(photo: Image.Image, dem: np.ndarray, strength: float = 0.42) -> Image.Image:
    p_arr = np.array(photo.convert("RGB"), dtype=np.float32)
    gy, gx = np.gradient(dem)
    scale = max(float(np.percentile(np.hypot(gx, gy), 92)), 0.8)
    nx, ny = -gx / scale, -gy / scale
    nz = np.ones_like(nx) * 1.45
    norm = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    shade = np.clip((nx * -0.58 + ny * -0.58 + nz * 0.57) / norm, 0.15, 1.0)
    shade_img = Image.fromarray((shade * 255).astype(np.uint8)).resize(photo.size, Image.Resampling.BILINEAR)
    s_arr = np.array(shade_img, dtype=np.float32)[..., None] / 255.0
    factor = (1.0 - strength) + strength * (s_arr * 1.38)
    return Image.fromarray(np.clip(p_arr * factor, 0, 255).astype(np.uint8))


def render_3d_terrain_frame(
    photo_shaded: Image.Image,
    dem: np.ndarray,
    t: float,
    exaggeration: float = 1.0,
) -> Image.Image:
    """Fast vectorized 3D perspective heightfield view displaced by real USGS 3DEP DEM."""
    N = 400
    tex = np.array(photo_shaded.resize((N, N), Image.Resampling.BILINEAR), dtype=np.uint8)
    hmap = np.array(Image.fromarray(dem).resize((N, N), Image.Resampling.BILINEAR), dtype=np.float32)
    lo, hi = float(np.percentile(hmap, 3)), float(np.percentile(hmap, 98))
    h_norm = np.clip((hmap - lo) / max(hi - lo, 6.0), 0.0, 1.0)

    yaw = math.radians(-14.0 + 24.0 * ease_in_out(t))
    pitch = math.radians(34.0 - 8.0 * ease_in_out(t))
    zoom = 1.08 + 0.34 * ease_in_out(t)

    ys, xs = np.mgrid[0:N, 0:N].astype(np.float32)
    ux = (xs / (N - 1) - 0.5) * 2.0
    uy = (ys / (N - 1) - 0.5) * 2.0
    uz = (h_norm - 0.35) * 0.24 * exaggeration

    cy, sy = math.cos(yaw), math.sin(yaw)
    cp, sp = math.cos(pitch), math.sin(pitch)
    rx = ux * cy - uy * sy
    ry = ux * sy + uy * cy

    cam_dist = 2.65 / zoom
    px = rx
    py = ry * sp - uz * cp
    pz = ry * cp + uz * sp + cam_dist

    cw, ch = 960, 540
    focal = 780.0
    sx = (px / np.maximum(pz, 0.4)) * focal + cw * 0.5
    sy_scr = (py / np.maximum(pz, 0.4)) * focal + ch * 0.53

    order = np.argsort(pz.ravel())[::-1]
    ix = np.rint(sx.ravel()[order]).astype(np.int32)
    iy = np.rint(sy_scr.ravel()[order]).astype(np.int32)
    cols = tex.reshape(-1, 3)[order]
    depths = pz.ravel()[order]

    fog = np.clip((depths - cam_dist * 0.85) / 2.2, 0.0, 0.48)[:, None]
    haze = np.array([15, 24, 34], dtype=np.float32)
    cols_f = np.clip(cols * (1.0 - fog) + haze * fog, 0, 255).astype(np.uint8)

    bg = np.zeros((ch, cw, 3), dtype=np.uint8)
    grad = np.linspace(0, 1, ch)[:, None]
    bg[:, :, 0] = (9 + grad * 9).astype(np.uint8)
    bg[:, :, 1] = (15 + grad * 13).astype(np.uint8)
    bg[:, :, 2] = (23 + grad * 16).astype(np.uint8)

    mask = (ix >= 0) & (ix < cw - 2) & (iy >= 0) & (iy < ch - 2)
    ix_m, iy_m, c_m = ix[mask], iy[mask], cols_f[mask]
    for dy in (0, 1, 2):
        for dx in (0, 1, 2):
            bg[iy_m + dy, ix_m + dx] = c_m

    return Image.fromarray(bg).resize((W, H), Image.Resampling.BILINEAR)


def _find_perspective_coeffs(dst_pts: List[Tuple[float, float]], src_pts: List[Tuple[float, float]]) -> List[float]:
    matrix = []
    for (x, y), (u, v) in zip(dst_pts, src_pts):
        matrix.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        matrix.append([0, 0, 0, x, y, 1, -v * x, -v * y])
    A = np.array(matrix, dtype=np.float64)
    B = np.array([c for pt in src_pts for c in pt], dtype=np.float64)
    return np.linalg.solve(A, B).tolist()


class US3DMapAsset:
    """Pre-renders a crisp 3D extruded United States county relief plate from Census 2023 geometry."""

    def __init__(self, counties_json: Path):
        self.counties = json.loads(counties_json.read_text(encoding="utf-8"))
        self.mw, self.mh = 2600, 1580
        self._cache: Dict[str, Tuple[Image.Image, Tuple[float, float]]] = {}

    def _to_px(self, x: float, y: float) -> Tuple[float, float]:
        return (x + 505000.0) / 1010000.0 * self.mw, (y + 320000.0) / 620000.0 * self.mh

    def get_plate(self, slug: str, target_fips: set, map_pt: Tuple[float, float], accent: Tuple[int, int, int]) -> Tuple[Image.Image, Tuple[float, float]]:
        if slug in self._cache:
            return self._cache[slug]
        img = Image.new("RGB", (self.mw, self.mh), (9, 15, 22))
        draw = ImageDraw.Draw(img)
        for gx in range(0, self.mw, 130):
            draw.line([(gx, 0), (gx, self.mh)], fill=(18, 28, 39), width=1)
        for gy in range(0, self.mh, 130):
            draw.line([(0, gy), (self.mw, gy)], fill=(18, 28, 39), width=1)

        rows = [r for r in self.counties if r[1] not in ("AK", "HI")]
        rows.sort(key=lambda r: r[3][1])
        for fips, st, name, center, nums, polys in rows:
            emp = (nums[1] or nums[0] or 80) if nums else 80
            extrude = int(min(34, 3 + math.log1p(max(emp, 1)) * 2.4))
            if fips in target_fips:
                extrude = max(extrude, 28)
                top_col = accent
                side_col = (int(accent[0] * 0.55), int(accent[1] * 0.55), int(accent[2] * 0.55))
                outline_col = (255, 245, 220)
            else:
                v = min(1.0, math.log1p(max(emp, 1)) / 12.5)
                top_col = (int(28 + v * 36), int(44 + v * 46), int(56 + v * 48))
                side_col = (int(top_col[0] * 0.58), int(top_col[1] * 0.58), int(top_col[2] * 0.62))
                outline_col = (44, 64, 78)

            for poly in polys:
                ring = poly[0]
                if len(ring) < 6:
                    continue
                pts = [self._to_px(ring[i], ring[i + 1]) for i in range(0, len(ring), 2)]
                for step in (extrude, max(1, extrude // 2)):
                    draw.polygon([(x, y + step) for x, y in pts], fill=side_col)
                draw.polygon([(x, y - extrude // 3) for x, y in pts], fill=top_col, outline=outline_col)

        tx, ty = self._to_px(map_pt[0], map_pt[1])
        self._cache[slug] = (img, (tx, ty))
        return img, (tx, ty)

    def render_frame(self, slug: str, cfg: dict, t: float) -> Image.Image:
        plate, (tx, ty) = self.get_plate(slug, cfg["fips"], cfg["map_pt"], cfg["accent"])
        u = ease_in_out(t)
        zoom = 1.08 + 2.65 * (u ** 1.45)
        cx = self.mw * 0.5 + (tx - self.mw * 0.5) * (u ** 1.15)
        cy = self.mh * 0.5 + (ty - self.mh * 0.5) * (u ** 1.15)

        view_w = self.mw / zoom
        view_h = view_w * (H / W)
        x0, y0 = cx - view_w * 0.5, cy - view_h * 0.5
        crop = plate.crop((x0, y0, x0 + view_w, y0 + view_h)).resize((W, H), Image.Resampling.BILINEAR)

        tilt = 0.14 * (1.0 - 0.55 * u)
        src_quad = [
            (W * tilt, H * 0.04 * (1 - u)),
            (W * (1.0 - tilt), H * 0.04 * (1 - u)),
            (W * (1.0 + tilt * 0.35), H),
            (-W * tilt * 0.35, H),
        ]
        coeffs = _find_perspective_coeffs([(0, 0), (W, 0), (W, H), (0, H)], src_quad)
        frame = crop.transform((W, H), Image.Transform.PERSPECTIVE, coeffs, Image.Resampling.BILINEAR)

        bx = (tx - x0) / view_w * W
        by = (ty - y0) / view_h * H
        frac_y = max(0.0, min(1.0, by / H))
        half_span = (1.0 - tilt * 2.0) * (1.0 - frac_y) + (1.0 + tilt * 0.7) * frac_y
        px = W * 0.5 + (bx - W * 0.5) / max(half_span, 0.3)
        py = by

        draw = ImageDraw.Draw(frame, "RGBA")
        acc = cfg["accent"]
        for k in range(3):
            phase = (t * 2.2 + k * 0.33) % 1.0
            rad = int(14 + phase * (76 + 30 * u))
            draw.ellipse([px - rad, py - rad, px + rad, py + rad], outline=(*acc, int(210 * (1.0 - phase))), width=3)
        draw.ellipse([px - 10, py - 10, px + 10, py + 10], fill=(*acc, 255), outline=(255, 255, 255, 255), width=3)

        lx, ly = min(W - 440, max(60, px + 44)), max(120, py - 95)
        draw.line([(px + 10, py - 8), (lx, ly + 36)], fill=(*acc, 230), width=2)
        draw.rounded_rectangle([lx, ly, lx + 390, ly + 74], radius=8, fill=(10, 16, 23, 215), outline=(*acc, 210), width=2)
        draw.text((lx + 16, ly + 12), cfg["state_label"], font=F_HUD_BOLD, fill=(255, 248, 232, 255))
        draw.text((lx + 16, ly + 42), cfg["coords"], font=F_HUD_SM, fill=(*acc, 255))
        return frame


def render_usgs_multiscale_frame(
    layers: List[Tuple[float, Image.Image]],
    t: float,
    start_span: float,
    end_span: float,
    accent: Tuple[int, int, int],
) -> Image.Image:
    u = ease_in_out(t)
    cur_span = start_span * ((end_span / start_span) ** u)
    base_idx = 0
    for i, (sp, _) in enumerate(layers):
        if sp >= cur_span * 0.99:
            base_idx = i
    fine_idx = min(base_idx + 1, len(layers) - 1)

    def crop_at_span(sp_layer: float, img: Image.Image, target_span: float) -> Image.Image:
        frac_w = min(1.0, target_span / sp_layer)
        frac_h = frac_w * (H / W)
        iw, ih = img.size
        cw, ch = iw * frac_w, ih * frac_h
        x0, y0 = (iw - cw) * 0.5, (ih - ch) * 0.5
        return img.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.Resampling.BILINEAR)

    sp0, im0 = layers[base_idx]
    frame = crop_at_span(sp0, im0, cur_span)

    if fine_idx != base_idx:
        sp1, im1 = layers[fine_idx]
        if cur_span <= sp1:
            frame = crop_at_span(sp1, im1, cur_span)
        elif cur_span < sp1 * 1.45:
            alpha = ease_in_out((sp1 * 1.45 - cur_span) / (sp1 * 0.45))
            fw = max(8, int(round(W * (sp1 / cur_span))))
            fine_sq = im1.resize((fw, fw), Image.Resampling.BILINEAR)
            canvas = frame.copy()
            mask = Image.new("L", (fw, fw), int(255 * alpha))
            canvas.paste(fine_sq, ((W - fw) // 2, (H - fw) // 2), mask)
            frame = canvas

    draw = ImageDraw.Draw(frame, "RGBA")
    cx, cy = W // 2, H // 2
    draw.ellipse([cx - 26, cy - 26, cx + 26, cy + 26], outline=(*accent, 190), width=2)
    draw.line([(cx - 42, cy), (cx - 12, cy)], fill=(*accent, 190), width=2)
    draw.line([(cx + 12, cy), (cx + 42, cy)], fill=(*accent, 190), width=2)
    draw.line([(cx, cy - 42), (cx, cy - 12)], fill=(*accent, 190), width=2)
    draw.line([(cx, cy + 12), (cx, cy + 42)], fill=(*accent, 190), width=2)

    bar_px = 240
    bar_m = cur_span * (bar_px / W)
    bar_txt = f"{bar_m / 1000:.1f} km" if bar_m >= 1000 else f"{int(round(bar_m))} m"
    span_txt = f"FIELD WIDTH: {cur_span / 1000:.1f} km" if cur_span >= 10000 else f"FIELD WIDTH: {cur_span / 1000:.2f} km"
    draw.rounded_rectangle([W - 330, 34, W - 36, 114], radius=8, fill=(8, 13, 18, 200), outline=(*accent, 170), width=1)
    draw.text((W - 310, 44), span_txt, font=F_HUD_SM, fill=(245, 240, 225, 255))
    draw.line([(W - 310, 88), (W - 310 + bar_px, 88)], fill=(*accent, 255), width=4)
    draw.line([(W - 310, 80), (W - 310, 96)], fill=(*accent, 255), width=2)
    draw.line([(W - 310 + bar_px, 80), (W - 310 + bar_px, 96)], fill=(*accent, 255), width=2)
    draw.text((W - 310, 93), f"SCALE BAR · {bar_txt}", font=F_HUD_SM, fill=(*accent, 255))
    return frame


def decode_video_clip_frames(mp4_path: Path, count: int) -> List[Image.Image]:
    probe = json.loads(
        subprocess.check_output(
            [FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(mp4_path)],
            text=True,
        )
    )
    src_dur = max(1.0, float(probe["format"]["duration"]))
    target_fps = count / src_dur
    cmd = [
        FFMPEG, "-nostdin", "-v", "error",
        "-i", str(mp4_path),
        "-vf", f"fps={target_fps:.5f},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}",
        "-frames:v", str(count),
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    raw = subprocess.check_output(cmd)
    fb = W * H * 3
    frames = [Image.frombytes("RGB", (W, H), raw[i * fb : (i + 1) * fb]) for i in range(len(raw) // fb)]
    while len(frames) < count and frames:
        frames.append(frames[-1])
    return frames[:count]


def draw_hud(
    img: Image.Image,
    beat: dict,
    total_beats: int,
    progress_global: float,
    accent: Tuple[int, int, int],
    prominent_date_lock: bool = False,
) -> Image.Image:
    draw = ImageDraw.Draw(img, "RGBA")
    draw.rectangle([0, 0, W, 68], fill=(6, 10, 14, 118))
    draw.rectangle([0, H - 96, W, H], fill=(6, 10, 14, 160))

    draw.rectangle([0, 0, W, 5], fill=(25, 34, 42, 180))
    draw.rectangle([0, 0, int(W * progress_global), 5], fill=(*accent, 255))

    tag = f"{beat['index']:02d}/{total_beats:02d} · {beat['visual_style'].upper().replace('_', ' ')} · {beat['title'].upper()}"
    tw = int(draw.textlength(tag, font=F_HUD_SM)) + 28
    draw.rounded_rectangle([36, 22, 36 + tw, 56], radius=6, fill=(10, 16, 22, 205), outline=(*accent, 160), width=1)
    draw.text((50, 30), tag, font=F_HUD_SM, fill=(240, 236, 224, 255))

    label = beat["on_screen_label"]
    lw = min(W - 72, int(draw.textlength(label, font=F_HUD)) + 34)
    if prominent_date_lock:
        box_fill, box_out, txt_fill = (38, 26, 10, 238), (250, 197, 133, 255), (255, 238, 198, 255)
    else:
        box_fill, box_out, txt_fill = (10, 16, 22, 225), (*accent, 185), (248, 244, 232, 255)
    draw.rounded_rectangle([36, H - 76, 36 + lw, H - 28], radius=7, fill=box_fill, outline=box_out, width=2)
    draw.text((52, H - 64), label, font=F_HUD, fill=txt_fill)
    return img


def render_hook_frame(hero: Image.Image, story: dict, cfg: dict, t: float) -> Image.Image:
    frame = cover_crop(hero, W, H, 0.5, 0.48, 1.06 + 0.12 * ease_out(t))
    frame = ImageEnhance.Brightness(frame).enhance(0.56)
    frame = ImageEnhance.Contrast(frame).enhance(1.12)
    draw = ImageDraw.Draw(frame, "RGBA")
    acc = cfg["accent"]

    draw.rounded_rectangle([140, 265, W - 140, 745], radius=16, fill=(9, 14, 20, 188), outline=(*acc, 175), width=2)
    draw.text((195, 315), f"TELEION LABS · MAP-TO-GROUND · {cfg['coords']}", font=F_HUD, fill=(*acc, 255))

    lines = wrap_text(story["hook"]["question_or_claim"], F_HOOK, W - 400)
    y = 385
    alpha = int(255 * min(1.0, t / 0.25))
    for ln in lines[:3]:
        draw.text((195, y), ln, font=F_HOOK, fill=(255, 250, 240, alpha))
        y += 78
    draw.text((195, 655), story["title"], font=F_SUB, fill=(195, 208, 216, alpha))
    return frame


def render_synthesis_frame(story: dict, cfg: dict, t: float) -> Image.Image:
    img = Image.new("RGB", (W, H), (10, 15, 21))
    draw = ImageDraw.Draw(img, "RGBA")
    acc = cfg["accent"]
    alpha = int(255 * min(1.0, t / 0.25))

    draw.text((110, 115), "TELEION LABS · VERIFIED DATE-LOCKED SOURCE LEDGER", font=F_HUD_BOLD, fill=(*acc, alpha))
    draw.text((110, 160), story["title"], font=F_TITLE_LG, fill=(252, 247, 236, alpha))
    draw.line([(110, 242), (W - 110, 242)], fill=(*acc, 140), width=2)

    y = 280
    seen = set()
    for b in story["beats"]:
        key = (b["citation"]["captured_date"], b["citation"]["attribution"])
        if key in seen:
            continue
        seen.add(key)
        draw.rounded_rectangle([110, y, 470, y + 48], radius=6, fill=(22, 31, 40, 230), outline=(*acc, 170), width=1)
        draw.text((126, y + 12), b["citation"]["captured_date"][:28], font=F_HUD_SM, fill=(*acc, alpha))
        draw.text((500, y + 10), f"{b['title']} — {b['citation']['attribution'][:78]}", font=F_LABEL, fill=(235, 240, 244, alpha))
        y += 66
        if y > H - 220:
            break

    draw.text(
        (110, H - 150),
        "Public-domain NASA / USGS / U.S. Census / DVIDS sources. Credit describes source data with no agency endorsement.",
        font=F_HUD_SM,
        fill=(165, 178, 186, alpha),
    )
    return img


def synthesize_narration_and_score(slug: str, story: dict, cfg: dict, out_wav: Path) -> None:
    total_s = float(story["beats"][-1]["end_s"])
    total_samples = int(round(total_s * SR))
    voice_mix = np.zeros(total_samples, dtype=np.float64)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for b in story["beats"]:
            aiff = tmp_dir / f"{b['beat_id']}.aiff"
            wav = tmp_dir / f"{b['beat_id']}.wav"
            subprocess.run(["say", "-v", cfg["voice"], "-r", "174", "-o", str(aiff), b["narration"]], check=True)
            subprocess.run(
                [
                    FFMPEG, "-nostdin", "-v", "error", "-y",
                    "-i", str(aiff), "-ar", str(SR), "-ac", "1",
                    "-af", "highpass=f=85,equalizer=f=240:t=q:w=1.2:g=2.5,equalizer=f=3200:t=q:w=1.5:g=1.8,equalizer=f=6800:t=q:w=2.0:g=-2.5,acompressor=threshold=-18dB:ratio=3:attack=8:release=110",
                    "-c:a", "pcm_s16le", str(wav),
                ],
                check=True,
            )
            with wave.open(str(wav), "rb") as wf:
                raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float64) / 32768.0
            nz = np.where(np.abs(raw) > 0.008)[0]
            if len(nz) > 100:
                raw = raw[max(0, nz[0] - 800) : min(len(raw), nz[-1] + 1600)]

            beat_samples = int(round(b["duration_s"] * SR))
            max_allowed = max(1, beat_samples - int(0.30 * SR))
            if len(raw) > max_allowed:
                ratio = min(1.38, (len(raw) / max_allowed) * 1.03)
                wav_fast = tmp_dir / f"{b['beat_id']}_fast.wav"
                subprocess.run(
                    [
                        FFMPEG, "-nostdin", "-v", "error", "-y",
                        "-i", str(wav), "-af", f"atempo={ratio:.4f}",
                        "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", str(wav_fast),
                    ],
                    check=True,
                )
                with wave.open(str(wav_fast), "rb") as wf:
                    raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float64) / 32768.0
                raw = raw[:max_allowed]

            rms = float(np.sqrt(np.mean(raw * raw)) + 1e-6)
            raw = np.tanh((raw * (0.19 / rms)) * 1.15) * 0.85

            start_idx = int(round((b["start_s"] + 0.16) * SR))
            end_idx = min(total_samples, start_idx + len(raw))
            voice_mix[start_idx:end_idx] += raw[: end_idx - start_idx]

    t = np.arange(total_samples, dtype=np.float64) / SR
    freqs = cfg["chord_hz"]
    left = np.zeros(total_samples, dtype=np.float64)
    right = np.zeros(total_samples, dtype=np.float64)

    for idx, f in enumerate(freqs):
        lfo = 0.65 + 0.35 * np.sin(2 * math.pi * (0.07 + 0.025 * idx) * t + idx * 1.1)
        detune = 0.0022 * (idx - 2)
        amp = 0.055 if idx < 2 else 0.032
        left += amp * lfo * (np.sin(2 * math.pi * f * (1.0 - detune) * t) + 0.22 * np.sin(2 * math.pi * f * 2.0 * t))
        right += amp * lfo * (np.sin(2 * math.pi * f * (1.0 + detune) * t) + 0.22 * np.sin(2 * math.pi * f * 2.0 * t + 0.4))

    sub = 0.095 * (0.55 + 0.45 * np.sin(2 * math.pi * 0.5 * t) ** 2) * np.sin(2 * math.pi * (freqs[0] * 0.5) * t)
    left += sub
    right += sub

    rng = np.random.default_rng(abs(hash(slug)) % 100000)
    airy = fast_boxcar(rng.normal(0.0, 1.0, total_samples), 45)

    for b in story["beats"][1:]:
        tc = int(round(b["start_s"] * SR))
        wlen = int(0.65 * SR)
        a, c = max(0, tc - wlen // 2), min(total_samples, tc + wlen // 2)
        if c > a:
            env = np.hanning(c - a) ** 1.8
            left[a:c] += airy[a:c] * env * 0.22
            right[a:c] += airy[a:c] * env * 0.22
        p1 = min(total_samples, tc + int(0.85 * SR))
        if p1 > tc:
            pt = np.arange(p1 - tc, dtype=np.float64) / SR
            ping = 0.045 * np.exp(-pt * 5.2) * np.sin(2 * math.pi * freqs[-1] * 2.0 * pt)
            left[tc:p1] += ping * 0.9
            right[tc:p1] += ping * 1.1

    fin, fout = int(0.8 * SR), int(1.6 * SR)
    left[:fin] *= np.linspace(0, 1, fin)
    right[:fin] *= np.linspace(0, 1, fin)
    left[-fout:] *= np.linspace(1, 0, fout)
    right[-fout:] *= np.linspace(1, 0, fout)

    # O(N) smooth sidechain ducking
    v_env = fast_boxcar(np.abs(voice_mix), int(0.18 * SR))
    duck_gain = np.clip(1.0 - v_env * 6.5, 0.34, 1.0)

    stereo = np.stack([voice_mix + left * duck_gain, voice_mix + right * duck_gain], axis=1)
    peak = float(np.max(np.abs(stereo)) + 1e-6)
    if peak > 0.85:
        stereo *= 0.85 / peak

    raw_wav = out_wav.with_suffix(".raw.wav")
    raw_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(raw_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes((np.clip(stereo, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes())

    subprocess.run(
        [
            FFMPEG, "-nostdin", "-v", "error", "-y",
            "-i", str(raw_wav), "-af", "loudnorm=I=-16.5:TP=-1.5:LRA=8",
            "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(out_wav),
        ],
        check=True,
    )
    raw_wav.unlink(missing_ok=True)


def render_geofilm(slug: str, us_map: US3DMapAsset) -> Path:
    cfg = SITE_CFG[slug]
    story = json.loads((BOARD / f"{slug}-story.json").read_text(encoding="utf-8"))
    beats = story["beats"]
    total_s = float(beats[-1]["end_s"])
    total_frames = int(round(total_s * FPS))
    acc = cfg["accent"]

    print(f"\n=== RENDERING [{slug}] {story['title']} ({total_s:.1f}s, {total_frames} frames) ===", flush=True)
    WORK.mkdir(parents=True, exist_ok=True)
    audio_wav = WORK / f"{slug}-master.wav"
    synthesize_narration_and_score(slug, story, cfg, audio_wav)
    print(f"  Audio mastered: {audio_wav.name} ({audio_wav.stat().st_size / 1e6:.2f} MB)", flush=True)

    hero_img = Image.open(SOURCE / cfg["hook_img"]).convert("RGB")
    usgs_layers: List[Tuple[float, Image.Image]] = []
    dems: List[np.ndarray] = []
    for j in range(5):
        meta = json.loads((SOURCE / f"photo-{slug}-{j}.json").read_text(encoding="utf-8"))
        ph = Image.open(SOURCE / f"photo-{slug}-{j}.jpg").convert("RGB")
        dm = load_dem_clean(SOURCE / f"dem-{slug}-{j}.tif")
        usgs_layers.append((float(meta["span_m"]), hillshade_rgb(ph, dm, strength=0.44 if slug == "lake" else 0.30)))
        dems.append(dm)

    site_assets: Dict[str, Any] = {}
    if slug == "lake":
        site_assets["sat2000"] = Image.open(SOURCE / "lakemead_etm_2000188_lrg.jpg").convert("RGB")
        site_assets["sat2022"] = Image.open(SOURCE / "lakemead_oli2_2022184_lrg.jpg").convert("RGB")
        site_assets["ground"] = Image.open(SOURCE / "lake_mead.png").convert("RGB")
        site_assets["svs_frames"] = decode_video_clip_frames(SOURCE / "mead.mp4", int(round(beats[5]["duration_s"] * FPS)) + 15)
    elif slug == "port":
        # Downscale huge 9365px Landsat once to crisp 3200px working copy for ultra-fast crops!
        lb = Image.open(SOURCE / "longbeach_oli_2021283_lrg.jpg").convert("RGB")
        lb.thumbnail((3200, 3200), Image.Resampling.BILINEAR)
        site_assets["landsat"] = lb
        site_assets["aster"] = Image.open(SOURCE / "PIA24902.jpg").convert("RGB")
        broll = SOURCE / "broll-port.mp4"
        site_assets["broll_frames"] = decode_video_clip_frames(broll, int(round(beats[6]["duration_s"] * FPS)) + 15) if broll.is_file() else []
    elif slug == "lock":
        iss = Image.open(SOURCE / "iss041e103791_lrg.jpg").convert("RGB")
        iss.thumbnail((3200, 3200), Image.Resampling.BILINEAR)
        site_assets["iss"] = iss
        broll = SOURCE / "broll-lock.mp4"
        site_assets["broll_frames"] = decode_video_clip_frames(broll, int(round(beats[6]["duration_s"] * FPS)) + 15) if broll.is_file() else []

    def render_beat_frame(b_idx: int, u: float, lf: int) -> Image.Image:
        if b_idx == 0:
            return render_hook_frame(hero_img, story, cfg, u)
        if b_idx == 1:
            return us_map.render_frame(slug, cfg, u)
        if b_idx == 2:
            return render_usgs_multiscale_frame(usgs_layers, u, usgs_layers[0][0], usgs_layers[2][0], acc)
        if b_idx == 3:
            if u < 0.35:
                return render_usgs_multiscale_frame(usgs_layers, u / 0.35, usgs_layers[2][0], usgs_layers[4][0], acc)
            v = (u - 0.35) / 0.65
            exag = 1.45 if slug == "lake" else (0.95 if slug == "port" else 0.75)
            f3d = render_3d_terrain_frame(usgs_layers[4][1], dems[4], v, exaggeration=exag)
            if v < 0.18:
                flat = render_usgs_multiscale_frame(usgs_layers, 1.0, usgs_layers[2][0], usgs_layers[4][0], acc)
                f3d = Image.blend(flat, f3d, ease_in_out(v / 0.18))
            return f3d

        if slug == "lake":
            if b_idx == 4:
                im_a = cover_crop(site_assets["sat2000"], W, H, 0.50, 0.50, 1.08 + 0.08 * u)
                im_b = cover_crop(site_assets["sat2022"], W, H, 0.50, 0.50, 1.08 + 0.08 * u)
                wipe_x = int(W * (0.12 + 0.78 * ease_in_out(u)))
                comp = im_a.copy()
                comp.paste(im_b.crop((0, 0, wipe_x, H)), (0, 0))
                d = ImageDraw.Draw(comp, "RGBA")
                d.line([(wipe_x, 0), (wipe_x, H)], fill=(250, 197, 133, 255), width=5)
                d.rounded_rectangle([42, 86, 360, 140], radius=7, fill=(12, 18, 25, 225), outline=(250, 197, 133, 220), width=2)
                d.text((58, 100), "JUL 3, 2022 · 27% FULL", font=F_HUD, fill=(255, 224, 166, 255))
                d.rounded_rectangle([W - 360, 86, W - 42, 140], radius=7, fill=(12, 18, 25, 225), outline=(120, 210, 235, 220), width=2)
                d.text((W - 344, 100), "JUL 6, 2000 · BASELINE", font=F_HUD, fill=(176, 234, 248, 255))
                return comp
            if b_idx == 5:
                frames = site_assets["svs_frames"]
                return frames[min(len(frames) - 1, lf)].copy()
            if b_idx == 6:
                im = cover_crop(site_assets["ground"], W, H, 0.50 + 0.03 * u, 0.50, 1.04 + 0.14 * ease_in_out(u))
                d = ImageDraw.Draw(im, "RGBA")
                gx0, gy0, gx1, gy1 = W - 290, 135, W - 44, 610
                d.rounded_rectangle([gx0, gy0, gx1, gy1], radius=10, fill=(10, 15, 21, 218), outline=(*acc, 200), width=2)
                d.text((gx0 + 18, gy0 + 16), "HOOVER DAM", font=F_HUD_BOLD, fill=(255, 245, 225, 255))
                d.text((gx0 + 18, gy0 + 46), "WATER ELEVATION", font=F_HUD_SM, fill=(175, 190, 200, 255))
                bar_top, bar_bot = gy0 + 95, gy1 - 85
                drop_y = int(bar_top + (bar_bot - bar_top) * 0.73 * ease_in_out(u))
                d.rectangle([gx0 + 26, bar_top, gx0 + 70, bar_bot], fill=(30, 42, 54, 230), outline=(95, 115, 130, 200))
                d.rectangle([gx0 + 26, drop_y, gx0 + 70, bar_bot], fill=(66, 158, 214, 240))
                d.line([(gx0 + 20, bar_top), (gx1 - 18, bar_top)], fill=(190, 210, 225, 210), width=2)
                d.text((gx0 + 84, bar_top - 4), "1,220 ft Full", font=F_HUD_SM, fill=(215, 225, 235, 255))
                d.line([(gx0 + 20, drop_y), (gx1 - 18, drop_y)], fill=(250, 197, 133, 255), width=3)
                d.text((gx0 + 84, drop_y - 6), "1,041.3 ft", font=F_HUD_BOLD, fill=(250, 197, 133, 255))
                d.text((gx0 + 84, drop_y + 24), "Jul 18, 2022", font=F_HUD_SM, fill=(235, 220, 190, 255))
                d.text((gx0 + 18, gy1 - 54), "27% CAPACITY (USBR)", font=F_HUD_SM, fill=(250, 197, 133, 255))
                return im

        elif slug == "port":
            if b_idx == 4:
                im = cover_crop(site_assets["landsat"], W, H, 0.44 + 0.04 * u, 0.58 - 0.04 * u, 1.35 + 1.05 * ease_in_out(u))
                d = ImageDraw.Draw(im, "RGBA")
                d.rounded_rectangle([W - 430, 86, W - 40, 156], radius=8, fill=(10, 16, 22, 220), outline=(*acc, 220), width=2)
                d.text((W - 410, 98), "LANDSAT 8 OLI · OCT 10, 2021", font=F_HUD_SM, fill=(*acc, 255))
                d.text((W - 410, 124), "ANCHORED CONTAINER QUEUE", font=F_HUD_SM, fill=(248, 244, 234, 255))
                return im
            if b_idx == 5:
                im_a = cover_crop(site_assets["landsat"], W, H, 0.48, 0.54, 2.1)
                im_b = cover_crop(site_assets["aster"], W, H, 0.50, 0.52, 1.06 + 0.22 * ease_in_out(u))
                wipe_x = int(W * ease_in_out(min(1.0, u * 1.45)))
                comp = im_a.copy()
                comp.paste(im_b.crop((0, 0, wipe_x, H)), (0, 0))
                d = ImageDraw.Draw(comp, "RGBA")
                if wipe_x < W - 4:
                    d.line([(wipe_x, 0), (wipe_x, H)], fill=(*acc, 255), width=5)
                d.rounded_rectangle([42, 86, 460, 152], radius=8, fill=(12, 18, 25, 225), outline=(250, 197, 133, 220), width=2)
                d.text((58, 98), "NASA TERRA ASTER · OCT 10, 2021", font=F_HUD_SM, fill=(250, 197, 133, 255))
                d.text((58, 122), "70+ VESSELS WAITING TO UNLOAD", font=F_HUD_SM, fill=(255, 248, 236, 255))
                return comp
            if b_idx == 6:
                frames = site_assets["broll_frames"]
                return frames[min(len(frames) - 1, lf)].copy() if frames else cover_crop(usgs_layers[4][1], W, H, 0.5, 0.5, 1.1 + 0.2 * u)

        elif slug == "lock":
            if b_idx == 4:
                return cover_crop(site_assets["iss"], W, H, 0.48 + 0.04 * u, 0.49, 1.05 + 0.28 * ease_in_out(u))
            if b_idx == 5:
                im = cover_crop(site_assets["iss"], W, H, 0.52, 0.48, 1.45 + 0.55 * ease_in_out(u))
                d = ImageDraw.Draw(im, "RGBA")
                d.rounded_rectangle([W - 470, 88, W - 40, 178], radius=8, fill=(10, 16, 22, 220), outline=(*acc, 220), width=2)
                d.text((W - 450, 100), "ISS EXPEDITION 41 · OCT 28, 2014", font=F_HUD_SM, fill=(*acc, 255))
                d.text((W - 450, 126), "26 KM SHORELINE · NAVY PIER (1916)", font=F_HUD_SM, fill=(248, 244, 234, 255))
                d.text((W - 450, 150), "CHICAGO LOOP & RIVER MOUTH", font=F_HUD_SM, fill=(198, 212, 220, 255))
                return im
            if b_idx == 6:
                frames = site_assets["broll_frames"]
                return frames[min(len(frames) - 1, lf)].copy() if frames else cover_crop(usgs_layers[4][1], W, H, 0.5, 0.5, 1.1 + 0.2 * u)

        return render_synthesis_frame(story, cfg, u)

    FILMS.mkdir(parents=True, exist_ok=True)
    out_mp4 = FILMS / cfg["mp4"]
    exact_audio_samples = int(round((total_frames / FPS) * SR)) - 1024

    ff_cmd = [
        "nice", "-n", "12",
        FFMPEG, "-nostdin", "-v", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "pipe:0",
        "-i", str(audio_wav),
        "-map", "0:v:0", "-map", "1:a:0",
        "-map_chapters", "-1", "-map_metadata", "-1",
        "-c:v", "libx264", "-preset", "fast", "-crf", "22",
        "-maxrate", "3800k", "-bufsize", "7600k",
        "-pix_fmt", "yuv420p",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1:video_full_range_flag=0",
        "-c:a", "aac", "-profile:a", "aac_low", "-ar", str(SR), "-ac", "2", "-b:a", "192k",
        "-af", f"atrim=end_sample={exact_audio_samples},asetpts=PTS-STARTPTS",
        "-movflags", "+faststart+negative_cts_offsets",
        "-use_editlist", "0",
        "-metadata", f"title={story['title']}",
        "-metadata", "artist=Teleion Labs",
        "-metadata", "comment=Map-to-Ground mixed-style geofilm. Public-domain NASA/USGS/Census/DVIDS visual sources with synthetic narration and procedural ambient audio.",
        "-threads", "2",
        str(out_mp4),
    ]

    proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    xfade_frames = 10

    beat_ranges = []
    cur_f = 0
    for i, b in enumerate(beats):
        end_f = total_frames if i == len(beats) - 1 else int(round(b["end_s"] * FPS))
        beat_ranges.append((cur_f, end_f))
        cur_f = end_f

    prev_tail: Image.Image | None = None
    for b_idx, (f0, f1) in enumerate(beat_ranges):
        b = beats[b_idx]
        span_f = max(1, f1 - f0)
        prominent = b["visual_style"] == "b_roll" or (b_idx > 0 and bool(b["citation"].get("date_lock_note")))
        for lf in range(span_f):
            gf = f0 + lf
            u = lf / max(1, span_f - 1)
            frame = render_beat_frame(b_idx, u, lf)
            if prev_tail is not None and lf < xfade_frames:
                frame = Image.blend(prev_tail, frame, ease_in_out((lf + 1) / (xfade_frames + 1)))
            if lf == span_f - 1:
                prev_tail = frame.copy()
            if gf < 8:
                frame = ImageEnhance.Brightness(frame).enhance((gf + 1) / 8.0)
            elif gf >= total_frames - 12:
                frame = ImageEnhance.Brightness(frame).enhance(max(0.0, (total_frames - 1 - gf) / 12.0))
            frame = draw_hud(frame, b, len(beats), gf / max(1, total_frames - 1), acc, prominent_date_lock=prominent)
            proc.stdin.write(frame.tobytes())
        print(f"  [{slug}] Beat {b_idx + 1}/{len(beats)} ({b['title']}) done ({span_f} frames)", flush=True)

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed with exit code {rc} for {slug}")
    audio_wav.unlink(missing_ok=True)
    print(f"OK rendered {out_mp4} ({out_mp4.stat().st_size / 1e6:.2f} MB)", flush=True)
    return out_mp4


def main() -> int:
    ap = argparse.ArgumentParser(description="Render 1080p Map-to-Ground Geofilms.")
    ap.add_argument("slugs", nargs="*", default=["lake", "port", "lock"], choices=["lake", "port", "lock"])
    args = ap.parse_args()

    free_gb = shutil.disk_usage(ROOT).free / (1024 ** 3)
    if free_gb < 1.5:
        raise SystemExit(f"Aborting render: only {free_gb:.2f} GiB free on disk.")
    print(f"Disk headroom OK: {free_gb:.2f} GiB free", flush=True)

    us_map = US3DMapAsset(WEEK / "visuals/map/counties.json")
    rendered = [render_geofilm(slug, us_map) for slug in args.slugs]
    total_mb = sum(p.stat().st_size for p in rendered) / (1024 * 1024)
    print(f"\nALL DONE: {len(rendered)} film(s), total rendered size = {total_mb:.2f} MB", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
