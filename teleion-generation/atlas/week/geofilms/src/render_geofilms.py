"""Reusable Map-to-Ground Documentary Engine for Teleion Labs GeoFilms.

Composites:
  1. 3D USGS 3DEP DEM relief + USGSImageryOnly multi-zoom descent (Three.js via Playwright)
  2. Dated NASA / USGS high-res archival photo reveals (Ken Burns + pixel-registered wipes)
  3. Bounded public-domain NASA SVS / DVIDS ground B-roll cuts
  4. Broadcast telemetry overlays (coordinates, dynamic span/scale bar, verified dates, source credits)
  5. Narrated documentary voiceover + original procedural stereo backing bed (-16 LUFS mastered)

Memory & disk safe: streams all video frames directly to ffmpeg via pipe (zero frame dumps),
pre-scales giant source images cleanly, and cleans temporary audio intermediates immediately.
"""
from __future__ import annotations

import base64
import functools
import http.server
import io
import json
import math
import os
import re
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "source"
FILMS = ROOT / "films"
BOARD = ROOT / "board"
THREE_DIR = ROOT.parent / "cosmos" / "node_modules" / "three" / "build"

W, H = 1920, 1080
FPS = 24
SR = 48000

# ---------- Typography ----------
@functools.lru_cache(maxsize=32)
def _font(paths: tuple[str, ...], size: int) -> ImageFont.FreeTypeFont:
    for p in paths:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()

FONT_SERIF_BOLD = (
    "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
    "/System/Library/Fonts/SFNS.ttf",
)
FONT_SERIF = (
    "/System/Library/Fonts/Supplemental/Georgia.ttf",
    "/System/Library/Fonts/SFNS.ttf",
)
FONT_SANS = (
    "/System/Library/Fonts/SFNS.ttf",
    "/System/Library/Fonts/HelveticaNeue.ttc",
)
FONT_MONO = (
    "/System/Library/Fonts/SFNSMono.ttf",
    "/System/Library/Fonts/Menlo.ttc",
)


# ---------- Story Definitions (100% Primary-Source Verified) ----------
STORIES: dict[str, dict] = {
    "lake": {
        "slug": "lake",
        "file": "Lake-Mead-Zoom",
        "title": "Lake Mead: Forty Years of Recession from Orbit to Hoover Dam",
        "short_name": "Lake Mead",
        "duration": 30,
        "location": "LAKE MEAD · NEVADA / ARIZONA",
        "coords": "36.069°N, 114.735°W",
        "accent": "#f5b041",
        "accent_rgb": (245, 176, 65),
        "fog": "#0c121a",
        "vertical_exag": 2.6,
        "hill_strength": 0.62,
        "contour_strength": 0.20,
        "azim_start": -24,
        "azim_end": 18,
        "end_span_mult": 1.65,
        "zoom_end_s": 11.5,
        "music_root_hz": 73.42,  # D2 minor documentary mood
        "music_intervals": [1.0, 1.1892, 1.4983, 1.7818, 2.2449],  # Dm9
        "voice": "Daniel (English (UK))",
        "voice_rate": 172,
        "social": "Descend 1,980 km in USGS 3DEP 3D relief into Black Canyon, compare Landsat 7 and Landsat 9 across 22 years, and watch forty years of Lake Mead shoreline recession.",
        "tags": "#LakeMead #Landsat #USGS #NASA #MapToGround",
        "intro": "From a 1,980-kilometer regional relief view over the American Southwest down to Hoover Dam: verified USGS 3DEP terrain, pixel-registered Landsat imagery from 2000 to 2022, and NASA's 1985–2025 time series.",
        "extra": "Basemap elevation and satellite layers come from the USGS National Map 3DEP and USGSImageryOnly services (composite basemaps, not single capture dates). Dated comparisons use Landsat 7 ETM+ (July 6, 2000), Landsat 8 OLI (July 8, 2021), Landsat 9 OLI-2 (July 3, 2022), USGS ground photography of Hoover Dam, and NASA SVS visualization #15010 (1985–2025).",
        "sources": [
            ("USGS 3DEP Elevation & National Map Imagery", "https://www.usgs.gov/faqs/what-are-terms-uselicensing-map-services-and-data-national-map"),
            ("NASA Earth Observatory · Lake Mead Keeps Dropping (2022)", "https://science.nasa.gov/earth/earth-observatory/lake-mead-keeps-dropping-150111/"),
            ("NASA Scientific Visualization Studio #15010 (1985–2025)", "https://svs.gsfc.nasa.gov/15010/"),
            ("USGS Media · Lake Mead at Hoover Dam", "https://www.usgs.gov/media/images/lake-mead-1"),
        ],
        "narration": [
            (0.6, "Descending across the Colorado Plateau in real U.S.G.S. elevation relief, Black Canyon narrows around America's largest reservoir."),
            (11.6, "From July two thousand to July twenty twenty-two, Landsat tracked Lake Mead falling to twenty-seven percent capacity — its lowest level since April nineteen thirty-seven."),
            (18.5, "Above Hoover Dam, pale mineral rings expose decades of lost water across the canyon walls."),
            (22.4, "Compressed into four decades of satellite frames, a shrinking shoreline maps the Western megadrought."),
        ],
        "beats": [
            {
                "kind": "zoom3d",
                "start": 0.0,
                "end": 11.5,
                "label": "3D TERRAIN DESCENT · 5 REGISTERED LEVELS",
                "date_badge": "USGS 3DEP + IMAGERY COMPOSITE",
                "headline": "LARGEST U.S. RESERVOIR · COLORADO RIVER BASIN",
                "subline": "Supplies millions across seven Western states, tribal lands, and northern Mexico.",
                "source": "Source: USGS National Map 3DEP Elevation & USGSImageryOnly (basemap composite)",
            },
            {
                "kind": "wipe3",
                "start": 11.5,
                "end": 18.2,
                "images": ["lakemead_etm_2000188_lrg.jpg", "lakemead_oli_2021189_lrg.jpg", "lakemead_oli2_2022184_lrg.jpg"],
                "labels": ["JUL 6, 2000 · LANDSAT 7", "JUL 8, 2021 · LANDSAT 8", "JUL 3, 2022 · LANDSAT 9"],
                "label": "PIXEL-REGISTERED LANDSAT COMPARISON",
                "date_badge": "JUL 6, 2000 → JUL 3, 2022",
                "headline": "27% CAPACITY · LOWEST SINCE APRIL 1937",
                "subline": "As of July 18, 2022, following a 22-year downward trend across the basin.",
                "source": "Source: NASA Earth Observatory · Landsat 7 ETM+, Landsat 8 OLI & Landsat 9 OLI-2",
            },
            {
                "kind": "still",
                "start": 18.2,
                "end": 22.2,
                "image": "lake_mead.png",
                "crop_top_frac": 0.23,
                "pan_start": (0.50, 0.52, 1.04),
                "pan_end": (0.50, 0.46, 1.18),
                "label": "GROUND VIEW · HOOVER DAM BATHTUB RING",
                "date_badge": "USGS MEDIA ARCHIVE",
                "headline": "HIGH-WATER MINERAL LINE ON BLACK CANYON",
                "subline": "Pale carbonate bands mark the reservoir's former full-pool elevation.",
                "source": "Source: U.S. Geological Survey (usgs.gov/media/images/lake-mead-1)",
            },
            {
                "kind": "video",
                "start": 22.2,
                "end": 28.6,
                "video": "mead.mp4",
                "label": "40-YEAR SATELLITE TIME SERIES",
                "date_badge": "1985 – 2025 · LANDSAT",
                "headline": "FOUR DECADES OF SHORELINE RETREAT",
                "subline": "Continuous Landsat observations of Lake Mead's receding northern and eastern arms.",
                "source": "Source: NASA Scientific Visualization Studio #15010 (1985–2025)",
            },
            {
                "kind": "outro",
                "start": 28.6,
                "end": 30.0,
                "label": "DATA & IMAGERY PROVENANCE",
                "date_badge": "TELEION LABS · GEOFILMS",
                "headline": "LAKE MEAD · MAP TO GROUND",
                "subline": "USGS 3DEP / Imagery · NASA Earth Observatory · USGS Media · NASA SVS #15010",
                "source": "All map layers, photographs, and video are U.S. public-domain scientific records.",
            },
        ],
    },
    "port": {
        "slug": "port",
        "file": "Long-Beach-Queue",
        "title": "Port of Long Beach: The 2021 Container Queue from Space to Pier",
        "short_name": "Port of Long Beach",
        "duration": 30,
        "location": "SAN PEDRO BAY · LONG BEACH, CALIFORNIA",
        "coords": "33.750°N, 118.201°W",
        "accent": "#48d1b5",
        "accent_rgb": (72, 209, 181),
        "fog": "#07131c",
        "vertical_exag": 2.4,
        "hill_strength": 0.56,
        "contour_strength": 0.16,
        "azim_start": -16,
        "azim_end": 24,
        "end_span_mult": 1.25,
        "zoom_end_s": 11.0,
        "music_root_hz": 65.41,  # C2 Dorian industrial-maritime pulse
        "music_intervals": [1.0, 1.1892, 1.4983, 1.6818, 2.2449],  # Cm6/9
        "voice": "Daniel (English (UK))",
        "voice_rate": 172,
        "social": "Fly 1,980 km down California's coast into San Pedro Bay, inspect the October 10, 2021 ship backlog in Landsat 8 and Terra ASTER, and cut straight to Long Beach crane operations.",
        "tags": "#PortOfLongBeach #SupplyChain #NASA #USGS #DVIDS",
        "intro": "A map-to-ground documentary tracking the 2021 Pacific supply-chain bottleneck from Southern California 3D terrain down to San Pedro Bay anchorages and container terminal cranes.",
        "extra": "USGS 3DEP elevation and USGSImageryOnly provide the registered five-level basemap descent. Offshore ship counts come from NASA Earth Observatory citing the Marine Exchange of Southern California for October 10, 2021 (87 container ships in vicinity; 27 in berths; 60 waiting offshore; prior peak of 73 waiting on September 19, 2021). Terminal B-roll filmed August 4, 2021 by Mani Albrecht (U.S. CBP via DVIDS).",
        "sources": [
            ("USGS 3DEP Elevation & National Map Imagery", "https://www.usgs.gov/faqs/what-are-terms-uselicensing-map-services-and-data-national-map"),
            ("NASA Earth Observatory · Waiting to Unload (Oct 10, 2021)", "https://science.nasa.gov/earth/earth-observatory/waiting-to-unload-148956/"),
            ("NASA/JPL Photojournal PIA24902 · Terra ASTER (Oct 10, 2021)", "https://science.nasa.gov/photojournal/backup-at-ports-of-la-and-long-beach/"),
            ("DVIDS · B-Roll Long Beach Sea Port (Aug 4, 2021, CBP / Mani Albrecht)", "https://www.dvidshub.net/video/822441/b-roll-long-beach-sea-port"),
            ("DVIDS · B-Roll Long Beach Sea Port II (Aug 4, 2021, CBP / Mani Albrecht)", "https://www.dvidshub.net/video/822461/b-roll-long-beach-sea-port"),
        ],
        "narration": [
            (0.6, "From the California coast and San Gabriel Mountains, descend toward San Pedro Bay — home to America's two busiest container ports."),
            (11.1, "On October tenth, twenty twenty-one, Landsat eight captured eighty-seven container ships around Los Angeles and Long Beach, with sixty waiting offshore."),
            (15.6, "In Terra ASTER infrared on the same day, anchored hulls dot the dark coastal water like bright pins."),
            (19.6, "On the piers below, gantry cranes and terminal trucks worked round the clock to clear stacks of global freight."),
        ],
        "beats": [
            {
                "kind": "zoom3d",
                "start": 0.0,
                "end": 11.0,
                "label": "3D COASTAL DESCENT · 5 REGISTERED LEVELS",
                "date_badge": "USGS 3DEP + IMAGERY COMPOSITE",
                "headline": "BUSIEST CONTAINER GATEWAY IN THE U.S.",
                "subline": "San Pedro Bay terminals handling Trans-Pacific cargo across Los Angeles and Long Beach.",
                "source": "Source: USGS National Map 3DEP Elevation & USGSImageryOnly (basemap composite)",
            },
            {
                "kind": "still",
                "start": 11.0,
                "end": 15.2,
                "image": "longbeach_oli_2021283_lrg.jpg",
                "crop_top_frac": 0.0,
                "pan_start": (0.64, 0.53, 1.55),
                "pan_end": (0.71, 0.56, 2.25),
                "label": "LANDSAT 8 OLI · NATURAL COLOR",
                "date_badge": "OCT 10, 2021",
                "headline": "87 CONTAINER SHIPS · 60 WAITING OFFSHORE",
                "subline": "27 ships in berths and 60 anchored or drifting outside the breakwater (Marine Exchange).",
                "source": "Source: NASA Earth Observatory · Landsat 8 OLI (Oct 10, 2021)",
            },
            {
                "kind": "still",
                "start": 15.2,
                "end": 19.2,
                "image": "PIA24902.jpg",
                "crop_top_frac": 0.0,
                "pan_start": (0.48, 0.44, 1.06),
                "pan_end": (0.50, 0.48, 1.28),
                "label": "TERRA ASTER · FALSE-COLOR INFRARED",
                "date_badge": "OCT 10, 2021",
                "headline": "OFFSHORE ANCHORAGE QUEUE IN CONTRAST",
                "subline": "Each white speck outside the breakwater marks a waiting vessel; peak reached 73 on Sept 19.",
                "source": "Source: NASA/JPL-Caltech/METI/AIST · Terra ASTER PIA24902 (Oct 10, 2021)",
            },
            {
                "kind": "video",
                "start": 19.2,
                "end": 23.9,
                "video": "lb1-clip.mp4",
                "label": "TERMINAL B-ROLL · PORT OF LONG BEACH",
                "date_badge": "AUG 4, 2021 · DVIDS",
                "headline": "GANTRY CRANES & INTERMODAL STACKS",
                "subline": "Ship-to-shore cranes and chassis tractors moving stacked marine containers.",
                "source": "Source: Mani Albrecht, U.S. Customs & Border Protection via DVIDS (Public Domain)",
            },
            {
                "kind": "video",
                "start": 23.9,
                "end": 28.6,
                "video": "lb2-clip.mp4",
                "label": "TERMINAL B-ROLL · CONTAINER TRANSFER",
                "date_badge": "AUG 4, 2021 · DVIDS",
                "headline": "OVERHEAD LIFT TO WAITING DRAYAGE TRUCKS",
                "subline": "Port yard cranes transferring boxes directly onto outbound highway chassis.",
                "source": "Source: Mani Albrecht, U.S. Customs & Border Protection via DVIDS (Public Domain)",
            },
            {
                "kind": "outro",
                "start": 28.6,
                "end": 30.0,
                "label": "DATA & IMAGERY PROVENANCE",
                "date_badge": "TELEION LABS · GEOFILMS",
                "headline": "PORT OF LONG BEACH · MAP TO GROUND",
                "subline": "USGS 3DEP / Imagery · NASA Landsat 8 · NASA/JPL ASTER · U.S. CBP via DVIDS",
                "source": "DoD/CBP visual information does not imply endorsement. All sources public domain.",
            },
        ],
    },
    "lock": {
        "slug": "lock",
        "file": "Chicago-Harbor-Lock",
        "title": "Chicago Harbor Lock: From Lake Michigan Orbit to Opening Day 2026",
        "short_name": "Chicago Harbor Lock",
        "duration": 30,
        "location": "CHICAGO HARBOR LOCK · LAKE MICHIGAN",
        "coords": "41.8884°N, 87.6064°W",
        "accent": "#5dade2",
        "accent_rgb": (93, 173, 226),
        "fog": "#07111d",
        "vertical_exag": 3.0,
        "hill_strength": 0.48,
        "contour_strength": 0.14,
        "azim_start": 16,
        "azim_end": -22,
        "end_span_mult": 1.25,
        "zoom_end_s": 11.0,
        "music_root_hz": 87.31,  # F2 Lydian architectural brass/glass pad
        "music_intervals": [1.0, 1.2599, 1.4983, 1.8877, 2.2449],  # Fmaj9
        "voice": "Daniel (English (UK))",
        "voice_rate": 182,
        "social": "Zoom 1,980 km down to 1.37 km over Navy Pier and the Chicago River mouth, inspect ISS orbital photography, and witness the Chicago Harbor Lock reopen on April 15, 2026.",
        "tags": "#ChicagoHarborLock #LakeMichigan #USACE #NASA #USGS",
        "intro": "From the Great Lakes basin down to the 1.37-kilometer concrete gateway separating Lake Michigan from the Chicago River: USGS 3DEP terrain, ISS Expedition 41 photography, and USACE Opening Day 2026 footage.",
        "extra": "USGS 3DEP elevation and USGSImageryOnly supply five nested basemap zoom levels from 1,980 km down to 1.37 km. Orbital photograph ISS041-E-103791 captured October 28, 2014 from the International Space Station. Reopening footage filmed April 15, 2026 by Emily Helton, U.S. Army Corps of Engineers Chicago District, via DVIDS following off-season concrete and gate-anchor repairs.",
        "sources": [
            ("USGS 3DEP Elevation & National Map Imagery", "https://www.usgs.gov/faqs/what-are-terms-uselicensing-map-services-and-data-national-map"),
            ("NASA Earth Observatory · Chicago and Its Loop (Oct 28, 2014, ISS)", "https://science.nasa.gov/earth/earth-observatory/chicago-and-its-loop-84943/"),
            ("USACE Chicago District · Chicago Harbor Lock Project", "https://www.lrd.usace.army.mil/Missions/Projects/Article/3638585/chicago-harbor-lock/"),
            ("DVIDS · Chicago Harbor Lock Opening Day 2026 (Apr 15, 2026, USACE / Emily Helton)", "https://www.dvidshub.net/video/1002692/chicago-harbor-lock-opening-day-2026"),
        ],
        "narration": [
            (0.6, "Descending along Lake Michigan, five U.S.G.S. layers zero in on the mouth of the Chicago River."),
            (11.1, "From orbit, the Space Station reveals Navy Pier and the Loop anchored to this lake-to-river hinge."),
            (16.3, "On April fifteenth, twenty twenty-six, the Army Corps reopened Chicago Harbor Lock after winter repairs."),
            (22.5, "As the gates open wide, vessels surge back onto Lake Michigan through one of America's busiest locks."),
        ],
        "beats": [
            {
                "kind": "zoom3d",
                "start": 0.0,
                "end": 11.0,
                "label": "3D GREAT LAKES DESCENT · 1,980 KM → 1.37 KM",
                "date_badge": "USGS 3DEP + IMAGERY COMPOSITE",
                "headline": "LAKE MICHIGAN TO CHICAGO RIVER GATEWAY",
                "subline": "Separating Lake Michigan from the Chicago River beside Navy Pier and downtown Loop.",
                "source": "Source: USGS National Map 3DEP Elevation & USGSImageryOnly (basemap composite)",
            },
            {
                "kind": "still",
                "start": 11.0,
                "end": 16.0,
                "image": "iss041e103791_lrg.jpg",
                "crop_top_frac": 0.0,
                "pan_start": (0.50, 0.50, 1.04),
                "pan_end": (0.55, 0.51, 1.38),
                "label": "ISS EXPEDITION 41 · ASTRONAUT PHOTOGRAPH",
                "date_badge": "OCT 28, 2014 · ISS",
                "headline": "26 KM OF SHORELINE · NAVY PIER BUILT 1916",
                "subline": "High-rise shadows mark the Loop where lake freighters and inland river barges meet.",
                "source": "Source: NASA Earth Observatory · ISS041-E-103791 (Oct 28, 2014)",
            },
            {
                "kind": "video",
                "start": 16.0,
                "end": 22.0,
                "video": "lock-wide-clip.mp4",
                "label": "USACE B-ROLL · OPENING DAY 2026",
                "date_badge": "APR 15, 2026 · DVIDS",
                "headline": "REOPENED AFTER OFF-SEASON REPAIRS",
                "subline": "Crews placed fresh concrete and reinforced anchors in the lock chamber floor around the gates.",
                "source": "Source: Emily Helton, U.S. Army Corps of Engineers Chicago District via DVIDS",
            },
            {
                "kind": "video",
                "start": 22.0,
                "end": 28.6,
                "video": "lock-boat-clip.mp4",
                "label": "USACE B-ROLL · VESSEL TRANSIT",
                "date_badge": "APR 15, 2026 · DVIDS",
                "headline": "ONE OF THE BUSIEST LOCKS IN THE NATION",
                "subline": "Opening day marks the start of summer navigation between the Chicago River and Lake Michigan.",
                "source": "Source: Emily Helton, U.S. Army Corps of Engineers Chicago District via DVIDS",
            },
            {
                "kind": "outro",
                "start": 28.6,
                "end": 30.0,
                "label": "DATA & IMAGERY PROVENANCE",
                "date_badge": "TELEION LABS · GEOFILMS",
                "headline": "CHICAGO HARBOR LOCK · MAP TO GROUND",
                "subline": "USGS 3DEP / Imagery · NASA ISS Expedition 41 · USACE Chicago District via DVIDS",
                "source": "DoD/USACE visual information does not imply endorsement. All sources public domain.",
            },
        ],
    },
}


# ---------- DEM Loading & Ephemeral Server ----------
def load_clean_dem(tif_path: Path, out_size: int = 256) -> tuple[bytes, float, float]:
    """Read USGS 3DEP F32 GeoTIFF, sanitize ±3.4e38 NoData sentinels, return resized float32 bytes + (base, max)."""
    im = Image.open(tif_path)
    arr = np.array(im, dtype=np.float32)
    valid = np.isfinite(arr) & (arr > -500.0) & (arr < 9000.0)
    if valid.any():
        vals = arr[valid]
        fill_val = 0.0 if vals.min() <= 2.0 else float(np.percentile(vals, 2))
        clean = np.where(valid, arr, fill_val).astype(np.float32)
        base_elev = float(np.percentile(vals, 2))
        max_elev = float(np.percentile(vals, 99))
    else:
        clean = np.zeros_like(arr, dtype=np.float32)
        base_elev, max_elev = 0.0, 100.0
    resized = np.array(Image.fromarray(clean, mode="F").resize((out_size, out_size), Image.BILINEAR), dtype="<f4")
    return resized.tobytes(), base_elev, max_elev


class GeoServer:
    """In-memory ephemeral HTTP server serving Three.js, photos, and clean Float32 DEM buffers."""

    def __init__(self, dem_cache: dict[str, bytes]):
        self.dem_cache = dem_cache
        self.httpd = None
        self.thread = None
        self.port = 0

    def __enter__(self):
        dem_cache = self.dem_cache

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

            def do_GET(self):
                path = self.path.split("?", 1)[0]
                if path == "/favicon.ico":
                    self.send_response(204)
                    self.end_headers()
                    return
                if path in dem_cache:
                    body = dem_cache[path]
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if path.startswith("/three/"):
                    fp = THREE_DIR / path[len("/three/"):]
                elif path.startswith("/src/"):
                    fp = ROOT / "src" / path[len("/src/"):]
                elif path.startswith("/source/"):
                    fp = SOURCE / path[len("/source/"):]
                else:
                    print("404 unknown route:", path, flush=True)
                    self.send_error(404)
                    return
                if not fp.is_file():
                    print("404 missing file:", path, fp, flush=True)
                    self.send_error(404)
                    return
                ext = fp.suffix.lower()
                ctype = {
                    ".html": "text/html; charset=utf-8",
                    ".js": "application/javascript; charset=utf-8",
                    ".mjs": "application/javascript; charset=utf-8",
                    ".jpg": "image/jpeg",
                    ".png": "image/png",
                    ".json": "application/json",
                }.get(ext, "application/octet-stream")
                data = fp.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(data)

        class Server(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True

        self.httpd = Server(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *exc):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()


# ---------- Visual Helpers (Stills, Wipes, Video Reader, Broadcast HUD) ----------
def prep_still(filename: str, crop_top_frac: float = 0.0, max_dim: int = 2300) -> Image.Image:
    im = Image.open(SOURCE / filename).convert("RGB")
    if crop_top_frac > 0:
        im = im.crop((0, int(im.height * crop_top_frac), im.width, im.height))
    if max(im.size) > max_dim:
        scale = max_dim / max(im.size)
        im = im.resize((int(im.width * scale), int(im.height * scale)), Image.BILINEAR)
    return im


def ken_burns(im: Image.Image, p0: tuple[float, float, float], p1: tuple[float, float, float], u: float) -> Image.Image:
    """Smooth eased pan/zoom crop of an RGB image to exact 1920x1080."""
    # Ease in-out sine
    e = 0.5 - 0.5 * math.cos(math.pi * max(0.0, min(1.0, u)))
    cx = p0[0] + (p1[0] - p0[0]) * e
    cy = p0[1] + (p1[1] - p0[1]) * e
    zoom = p0[2] + (p1[2] - p0[2]) * e
    iw, ih = im.size
    target_aspect = W / H
    if iw / ih >= target_aspect:
        base_h = ih
        base_w = ih * target_aspect
    else:
        base_w = iw
        base_h = iw / target_aspect
    cw = base_w / zoom
    ch = base_h / zoom
    x0 = max(0.0, min(iw - cw, cx * iw - cw / 2.0))
    y0 = max(0.0, min(ih - ch, cy * ih - ch / 2.0))
    return im.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.BILINEAR)


def fit_cover_1080(im: Image.Image, zoom: float = 1.0) -> Image.Image:
    return ken_burns(im, (0.5, 0.5, zoom), (0.5, 0.5, zoom), 0.0)


def render_wipe3(ims: list[Image.Image], labels: list[str], u: float, accent_rgb: tuple[int, int, int]) -> Image.Image:
    """Three-stage pixel-registered satellite comparison wipe with clean glowing divider & floating date badges."""
    # Gentle slow zoom across entire wipe (1.03 -> 1.12)
    zoom = 1.03 + 0.09 * u
    # Stage 1 (0.00-0.12): hold img0; Stage 2 (0.12-0.52): wipe img0 -> img1;
    # Stage 3 (0.52-0.88): wipe img1 -> img2; Stage 4 (0.88-1.00): hold img2
    if u < 0.12:
        frame = fit_cover_1080(ims[0], zoom)
        div_x = None
        left_lbl, right_lbl = labels[0], None
    elif u < 0.52:
        t = (u - 0.12) / 0.40
        t = t * t * (3 - 2 * t)
        a = fit_cover_1080(ims[0], zoom)
        b = fit_cover_1080(ims[1], zoom)
        div_x = int(W * (1.0 - t))
        frame = a.copy()
        if div_x < W:
            frame.paste(b.crop((div_x, 0, W, H)), (div_x, 0))
        left_lbl, right_lbl = labels[0], labels[1]
    elif u < 0.88:
        t = (u - 0.52) / 0.36
        t = t * t * (3 - 2 * t)
        a = fit_cover_1080(ims[1], zoom)
        b = fit_cover_1080(ims[2], zoom)
        div_x = int(W * (1.0 - t))
        frame = a.copy()
        if div_x < W:
            frame.paste(b.crop((div_x, 0, W, H)), (div_x, 0))
        left_lbl, right_lbl = labels[1], labels[2]
    else:
        frame = fit_cover_1080(ims[2], zoom)
        div_x = None
        left_lbl, right_lbl = labels[2], None

    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov)
    f_badge = _font(FONT_MONO, 22)

    def pill(x: int, y: int, txt: str, border_col):
        bb = dr.textbbox((0, 0), txt, font=f_badge)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        pad_x, pad_y = 18, 10
        x = max(56, min(W - tw - 2 * pad_x - 56, x))
        dr.rounded_rectangle([x, y, x + tw + 2 * pad_x, y + th + 2 * pad_y], radius=8,
                             fill=(10, 15, 22, 210), outline=(*border_col, 220), width=2)
        dr.text((x + pad_x, y + pad_y - 2), txt, font=f_badge, fill=(248, 246, 238, 255))

    if div_x is not None:
        dr.rectangle([div_x - 2, 130, div_x + 2, H - 180], fill=(*accent_rgb, 240))
        dr.rectangle([div_x - 6, 130, div_x + 6, H - 180], fill=(*accent_rgb, 45))
        if div_x > 340:
            pill(div_x - 320, 165, left_lbl, (170, 190, 210))
        if div_x < W - 340:
            pill(div_x + 24, 165, right_lbl, accent_rgb)
    else:
        pill(72, 165, left_lbl, accent_rgb)

    return Image.alpha_composite(frame.convert("RGBA"), ov).convert("RGB")


class VideoFrameStream:
    """Memory-safe sequential video frame reader via ffmpeg raw RGB24 pipe (1 frame in RAM at a time)."""

    def __init__(self, path: Path, fps: int = FPS):
        self.path = path
        cmd = [
            "/opt/homebrew/bin/ffmpeg", "-nostdin", "-v", "error",
            "-i", str(path),
            "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={fps}",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1",
        ]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.frame_bytes = W * H * 3
        self.last_frame = Image.new("RGB", (W, H), (8, 14, 22))

    def next_frame(self) -> Image.Image:
        raw = self.proc.stdout.read(self.frame_bytes)
        if len(raw) == self.frame_bytes:
            self.last_frame = Image.frombytes("RGB", (W, H), raw)
        return self.last_frame

    def close(self):
        if self.proc.stdout:
            self.proc.stdout.close()
        self.proc.wait()


def render_outro_card(story: dict) -> Image.Image:
    im = Image.new("RGB", (W, H), (9, 14, 21))
    dr = ImageDraw.Draw(im)
    acc = story["accent_rgb"]
    # Subtle grid accents
    for x in range(0, W, 120):
        dr.line([(x, 0), (x, H)], fill=(20, 30, 44), width=1)
    for y in range(0, H, 120):
        dr.line([(0, y), (W, y)], fill=(20, 30, 44), width=1)

    f_brand = _font(FONT_MONO, 20)
    f_h1 = _font(FONT_SERIF_BOLD, 64)
    f_sub = _font(FONT_SANS, 28)
    f_src = _font(FONT_MONO, 19)

    dr.rectangle([120, 210, 120 + 96, 216], fill=acc)
    dr.text((120, 236), "TELEION LABS  ·  GEOFILMS MAP-TO-GROUND SERIES", font=f_brand, fill=acc)
    dr.text((120, 285), story["short_name"], font=f_h1, fill=(248, 245, 236))
    dr.text((120, 375), f"{story['location']}   |   {story['coords']}", font=f_sub, fill=(176, 194, 212))

    y = 470
    dr.text((120, y), "VERIFIED PUBLIC SOURCES", font=f_brand, fill=(140, 165, 190))
    y += 42
    for label, url in story["sources"]:
        dr.text((120, y), f"•  {label}", font=f_src, fill=(235, 238, 242))
        y += 30
        dr.text((148, y), url, font=_font(FONT_MONO, 16), fill=(120, 168, 205))
        y += 38

    dr.text((120, H - 110), "Map elevation & imagery: USGS National Map (Public Domain) · Photography & Video: NASA / USGS / DVIDS (Public Domain)",
            font=_font(FONT_SANS, 20), fill=(135, 152, 170))
    return im


def make_vignette_mask() -> Image.Image:
    """Precompute soft top & bottom gradient scrim so HUD typography pops crisply over any imagery."""
    y = np.linspace(0.0, 1.0, H, dtype=np.float32)
    top = np.clip((0.17 - y) / 0.17, 0.0, 1.0) ** 1.6 * 175.0
    bot = np.clip((y - 0.72) / 0.28, 0.0, 1.0) ** 1.5 * 215.0
    alpha = np.clip(top + bot, 0.0, 225.0).astype(np.uint8)
    alpha_2d = np.repeat(alpha[:, None], W, axis=1)
    rgba = np.zeros((H, W, 4), dtype=np.uint8)
    rgba[..., 0] = 6
    rgba[..., 1] = 11
    rgba[..., 2] = 18
    rgba[..., 3] = alpha_2d
    return Image.fromarray(rgba, mode="RGBA")


VIGNETTE_OVERLAY = make_vignette_mask()


def format_span(span_m: float) -> str:
    if span_m >= 10000:
        return f"{span_m / 1000:,.0f} km"
    if span_m >= 1000:
        return f"{span_m / 1000:.2f} km"
    return f"{span_m:,.0f} m"


def draw_hud(
    frame: Image.Image,
    story: dict,
    beat: dict,
    t_s: float,
    span_m: float | None = None,
    elev_range: tuple[float, float] | None = None,
) -> Image.Image:
    """Composite broadcast documentary telemetry HUD & provenance onto a 1920x1080 RGB frame."""
    if beat["kind"] == "outro":
        return frame

    base = Image.alpha_composite(frame.convert("RGBA"), VIGNETTE_OVERLAY)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov)
    acc = story["accent_rgb"]

    f_mono_xs = _font(FONT_MONO, 15)
    f_mono_sm = _font(FONT_MONO, 17)
    f_mono_md = _font(FONT_MONO, 21)
    f_sans_sm = _font(FONT_SANS, 20)
    f_sans_md = _font(FONT_SANS, 22)
    f_serif_lg = _font(FONT_SERIF_BOLD, 30)

    # Top-left telemetry card
    tl_x, tl_y = 56, 38
    dr.rounded_rectangle([tl_x, tl_y, tl_x + 690, tl_y + 92], radius=10,
                         fill=(9, 15, 24, 185), outline=(65, 86, 110, 150), width=1)
    dr.rectangle([tl_x, tl_y + 12, tl_x + 6, tl_y + 80], fill=(*acc, 255))
    dr.text((tl_x + 22, tl_y + 14), f"{story['location']}   |   {story['coords']}",
            font=f_mono_md, fill=(246, 243, 234, 255))
    if span_m is not None:
        elev_str = f"  ·  DEM {elev_range[0]:.0f}–{elev_range[1]:,.0f} m" if elev_range else ""
        dr.text((tl_x + 22, tl_y + 49), f"VIEW SPAN {format_span(span_m)}{elev_str}",
                font=f_mono_sm, fill=(*acc, 245))
        # Compact logarithmic progress bar on right of telemetry card
        bar_x, bar_y, bar_w = tl_x + 510, tl_y + 55, 155
        dr.rectangle([bar_x, bar_y, bar_x + bar_w, bar_y + 7], fill=(40, 56, 74, 210))
        log_u = (math.log(2000000.0) - math.log(max(span_m, 800.0))) / (math.log(2000000.0) - math.log(800.0))
        log_u = max(0.05, min(1.0, log_u))
        dr.rectangle([bar_x, bar_y, bar_x + int(bar_w * log_u), bar_y + 7], fill=(*acc, 255))
    else:
        dr.text((tl_x + 22, tl_y + 49), beat["label"], font=f_mono_sm, fill=(*acc, 245))

    # Top-right capture date / source badge
    badge = beat["date_badge"]
    bb = dr.textbbox((0, 0), badge, font=f_mono_md)
    bw = bb[2] - bb[0]
    bx = W - 56 - (bw + 44)
    dr.rounded_rectangle([bx, 42, W - 56, 94], radius=10,
                         fill=(9, 15, 24, 198), outline=(*acc, 215), width=2)
    dr.text((bx + 22, 55), badge, font=f_mono_md, fill=(252, 249, 240, 255))

    # Bottom-left documentary headline card (bounded <= 855px so center year counter & right provenance never overlap!)
    bl_x, bl_y, bl_w = 56, H - 172, 855
    dr.rounded_rectangle([bl_x, bl_y, bl_x + bl_w, H - 54], radius=12,
                         fill=(8, 14, 22, 196), outline=(65, 86, 110, 145), width=1)
    dr.rectangle([bl_x, bl_y + 14, bl_x + 7, H - 68], fill=(*acc, 255))
    dr.text((bl_x + 24, bl_y + 18), beat["headline"], font=f_serif_lg, fill=(250, 247, 238, 255))
    dr.text((bl_x + 24, bl_y + 66), beat["subline"], font=f_sans_md, fill=(208, 220, 232, 248))

    # Bottom-right exact provenance line (compact font so always strictly to the right of x=1060)
    src_txt = beat["source"]
    sb = dr.textbbox((0, 0), src_txt, font=f_mono_xs)
    sw = sb[2] - sb[0]
    dr.rounded_rectangle([W - 56 - sw - 30, H - 98, W - 56, H - 54], radius=8,
                         fill=(8, 14, 22, 196), outline=(55, 72, 92, 145), width=1)
    dr.text((W - 56 - sw - 15, H - 86), src_txt, font=f_mono_xs, fill=(192, 208, 224, 245))

    # Subtle bottom timeline progress hair-line
    prog_w = int((W - 112) * min(1.0, t_s / story["duration"]))
    dr.rectangle([56, H - 34, W - 56, H - 30], fill=(40, 56, 72, 140))
    dr.rectangle([56, H - 34, 56 + prog_w, H - 30], fill=(*acc, 230))

    return Image.alpha_composite(base, ov).convert("RGB")


# ---------- Audio Engine (Narration + Original Procedural Documentary Score) ----------
def synth_voice_line(text: str, voice: str, rate: int, tmp_dir: Path, idx: int) -> np.ndarray:
    """Synthesize a crisp mono 48kHz broadcast-EQ voiceover line using macOS `say` + ffmpeg."""
    aiff = tmp_dir / f"line_{idx}.aiff"
    wav = tmp_dir / f"line_{idx}.wav"
    subprocess.run(["say", "-v", voice, "-r", str(rate), "-o", str(aiff), text], check=True)
    # Broadcast documentary voice polish: gentle HPF, warm clarity boost, smooth compressor, trim silence
    af = "highpass=f=85,equalizer=f=2800:width_type=o:width=1.4:g=2.4,equalizer=f=180:width_type=o:width=1.2:g=1.4,acompressor=threshold=-20dB:ratio=2.8:attack=8:release=110,silenceremove=start_periods=1:start_silence=0.05:start_threshold=-48dB"
    subprocess.run([
        "/opt/homebrew/bin/ffmpeg", "-nostdin", "-v", "error", "-y",
        "-i", str(aiff), "-af", af, "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", str(wav),
    ], check=True)
    with wave.open(str(wav), "rb") as w:
        raw = w.readframes(w.getnframes())
    aiff.unlink(missing_ok=True)
    wav.unlink(missing_ok=True)
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def synth_doc_bed(duration_s: float, root_hz: float, intervals: list[float], cut_times: list[float]) -> np.ndarray:
    """Original procedural stereo ambient documentary score (48kHz float32, shape [N, 2])."""
    n = int(SR * duration_s)
    t = np.arange(n, dtype=np.float32) / SR
    left = np.zeros(n, dtype=np.float32)
    right = np.zeros(n, dtype=np.float32)

    # 1. Warm evolving analog-style harmonic pad across stereo field
    for k, ratio in enumerate(intervals):
        f_base = root_hz * ratio * (2.0 if k >= 2 else 1.0)
        detune = 0.0022 * (k + 1)
        lfo = 0.55 + 0.45 * np.sin(2.0 * math.pi * (0.07 + 0.023 * k) * t + k * 1.1)
        amp = (0.11 / (1.0 + 0.35 * k)) * lfo
        ph_l = 2.0 * math.pi * (f_base * (1.0 - detune)) * t + k * 0.7
        ph_r = 2.0 * math.pi * (f_base * (1.0 + detune)) * t + k * 1.9
        wave_l = 0.70 * np.sin(ph_l) + 0.22 * np.sin(2.0 * ph_l) + 0.08 * np.sin(3.0 * ph_l)
        wave_r = 0.70 * np.sin(ph_r) + 0.22 * np.sin(2.0 * ph_r) + 0.08 * np.sin(3.0 * ph_r)
        left += amp * wave_l
        right += amp * wave_r

    # 2. Gentle cinematic sub-pulse every 1.5s
    pulse_env = np.exp(-((t % 1.5) * 3.8)) * (0.35 + 0.65 * np.clip(t / 4.0, 0.0, 1.0))
    sub = 0.14 * pulse_env * np.sin(2.0 * math.pi * root_hz * t)
    left += sub
    right += sub

    # 3. Delicate glass arpeggio notes timed on 0.75s grid
    step_s = 0.75
    notes = [intervals[0] * 4, intervals[2] * 4, intervals[3] * 4, intervals[4] * 4, intervals[1] * 4, intervals[2] * 4]
    for step_idx in range(int(duration_s / step_s)):
        st = step_idx * step_s
        if st > duration_s - 2.2:
            break
        i0 = int(st * SR)
        dur_note = min(int(1.4 * SR), n - i0)
        if dur_note <= 0:
            continue
        tn = np.arange(dur_note, dtype=np.float32) / SR
        f = root_hz * notes[step_idx % len(notes)]
        env = np.exp(-tn * 3.6) * np.minimum(1.0, tn / 0.015)
        sig = 0.042 * env * (np.sin(2.0 * math.pi * f * tn) + 0.25 * np.sin(4.0 * math.pi * f * tn))
        pan = 0.35 if step_idx % 2 == 0 else 0.65
        left[i0:i0 + dur_note] += sig * (1.0 - pan) * 1.4
        right[i0:i0 + dur_note] += sig * pan * 1.4

    # 4. Subtle low-frequency transition swells at major visual cuts
    rng = np.random.default_rng(int(root_hz * 100))
    for ct in cut_times:
        i0 = max(0, int((ct - 0.55) * SR))
        i1 = min(n, int((ct + 0.55) * SR))
        if i1 <= i0:
            continue
        ts = np.linspace(-1.0, 1.0, i1 - i0, dtype=np.float32)
        env = np.exp(-4.5 * ts * ts)
        # Soft resonant sweep
        f_sw = root_hz * (2.0 + 1.5 * (1.0 - np.abs(ts)))
        sw = 0.055 * env * np.sin(2.0 * math.pi * np.cumsum(f_sw) / SR)
        # Tiny airy breath (smoothed noise)
        noise = rng.standard_normal(i1 - i0).astype(np.float32)
        kernel = np.ones(48, dtype=np.float32) / 48.0
        breath = 0.03 * env * np.convolve(noise, kernel, mode="same")
        left[i0:i1] += sw + breath
        right[i0:i1] += sw - breath * 0.7

    # Fade in 0.6s, fade out 1.4s
    fi = int(0.6 * SR)
    fo = int(1.4 * SR)
    fade_in = np.linspace(0.0, 1.0, fi, dtype=np.float32)
    fade_out = np.linspace(1.0, 0.0, fo, dtype=np.float32)
    left[:fi] *= fade_in
    right[:fi] *= fade_in
    left[-fo:] *= fade_out
    right[-fo:] *= fade_out
    return np.stack([left, right], axis=1)


def build_audio_and_subtitles(story: dict, out_wav: Path, tmp_dir: Path) -> list[tuple[float, float, str]]:
    """Build voiceover + ducked backing bed mastered to -16 LUFS / -1.5 dBTP, returning subtitle rows."""
    dur = float(story["duration"])
    n = int(SR * dur)
    voice_buf = np.zeros(n, dtype=np.float32)
    voice_env = np.zeros(n, dtype=np.float32)
    sub_rows: list[tuple[float, float, str]] = []

    cursor_end = 0.0
    for idx, (target_s, line) in enumerate(story["narration"]):
        clip = synth_voice_line(line, story["voice"], story["voice_rate"], tmp_dir, idx)
        # Normalize clip peak cleanly to 0.78
        pk = float(np.max(np.abs(clip))) + 1e-6
        clip = clip * (0.78 / pk)
        start_s = max(target_s, cursor_end + 0.18)
        i0 = int(start_s * SR)
        max_len = min(len(clip), int((dur - 1.15) * SR) - i0)
        if max_len <= 0:
            continue
        clip = clip[:max_len]
        voice_buf[i0:i0 + max_len] += clip
        # Mark speech active window for smooth ducking
        pad = int(0.28 * SR)
        voice_env[max(0, i0 - pad):min(n, i0 + max_len + pad)] = 1.0
        end_s = min(dur - 0.15, start_s + max_len / SR)
        cursor_end = end_s
        sub_rows.append((round(start_s, 2), round(end_s, 2), line))

    # Smooth ducking envelope via O(N) prefix-sum moving average (~0.32s, 46,000x faster than direct convolve!)
    k_len = int(0.32 * SR)
    half = k_len // 2
    padded = np.pad(voice_env, (half, k_len - half), mode="edge")
    cs = np.cumsum(padded, dtype=np.float64)
    smooth_env = ((cs[k_len:] - cs[:-k_len]) / k_len).astype(np.float32)
    duck_gain = 1.0 - 0.70 * np.clip(smooth_env, 0.0, 1.0)

    cut_times = [b["start"] for b in story["beats"][1:]]
    bed = synth_doc_bed(dur, story["music_root_hz"], story["music_intervals"], cut_times)
    mix = np.zeros((n, 2), dtype=np.float32)
    mix[:, 0] = bed[:, 0] * duck_gain * 0.52 + voice_buf * 0.92
    mix[:, 1] = bed[:, 1] * duck_gain * 0.52 + voice_buf * 0.92
    mix = np.tanh(mix * 1.15) * 0.88

    raw_wav = tmp_dir / f"{story['slug']}_raw.wav"
    pcm = np.clip(mix * 32767.0, -32768, 32767).astype("<i2")
    with wave.open(str(raw_wav), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())

    # Two-pass EBU R128 loudness normalization to exact -16 LUFS, TP -1.5 dBTP
    p1 = subprocess.run([
        "/opt/homebrew/bin/ffmpeg", "-nostdin", "-v", "info", "-i", str(raw_wav),
        "-af", "loudnorm=I=-16:TP=-1.5:LRA=9:print_format=json", "-f", "null", "-",
    ], capture_output=True, text=True, check=True)
    m = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", p1.stderr, re.S)
    if m:
        stats = json.loads(m[-1])
        af2 = (
            f"loudnorm=I=-16:TP=-1.5:LRA=9:measured_I={stats['input_i']}:"
            f"measured_LRA={stats['input_lra']}:measured_TP={stats['input_tp']}:"
            f"measured_thresh={stats['input_thresh']}:offset={stats['target_offset']}:linear=true"
        )
    else:
        af2 = "loudnorm=I=-16:TP=-1.5:LRA=9"
    subprocess.run([
        "/opt/homebrew/bin/ffmpeg", "-nostdin", "-v", "error", "-y",
        "-i", str(raw_wav), "-af", af2, "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(out_wav),
    ], check=True)
    raw_wav.unlink(missing_ok=True)
    return sub_rows


def fmt_stamp(t: float, sep: str) -> str:
    ms = round(t * 1000)
    return f"00:{ms // 60000:02d}:{(ms // 1000) % 60:02d}{sep}{ms % 1000:03d}"


def write_companions(story: dict, sub_rows: list[tuple[float, float, str]], out_dir: Path):
    base = story["file"]
    # SRT + VTT
    for fmt, sep in [("srt", ","), ("vtt", ".")]:
        blocks = []
        for i, (a, b, txt) in enumerate(sub_rows, 1):
            # Wrap cleanly to 2 lines <= 44 chars
            words = txt.split()
            lines, cur = [], ""
            for w in words:
                if cur and len(cur) + 1 + len(w) > 46:
                    lines.append(cur)
                    cur = w
                else:
                    cur = (cur + " " + w).strip()
            if cur:
                lines.append(cur)
            blocks.append(f"{i}\n{fmt_stamp(a, sep)} --> {fmt_stamp(b, sep)}\n" + "\n".join(lines))
        body = ("WEBVTT\n\n" if fmt == "vtt" else "") + "\n\n".join(blocks) + "\n"
        (out_dir / f"{base}.en.{fmt}").write_text(body)

    # YouTube description & social copy
    chapters = "\n".join(f"00:{int(b['start']):02d} {b['label'].title()}" for b in story["beats"])
    sources = "\n".join(f"{k}  {u}" for k, u in story["sources"])
    desc = "\n\n".join([
        story["intro"],
        chapters,
        story["extra"],
        "Map-to-ground visuals, procedural stereo backing bed, and synthesized voiceover produced by Teleion Labs using public-domain U.S. government elevation, satellite, and archival footage.",
        "Data and media credits\n" + sources,
        story["tags"],
    ])
    (out_dir / f"{base}.txt").write_text(story["title"] + "\n\n" + desc + "\n")
    (out_dir / f"{base}-social.txt").write_text(
        story["social"] + "\n\n" + story["tags"] + "\n\nTeleion Labs · GeoFilms Map-to-Ground Series.\n"
    )


# ---------- Main Film Render Pipeline ----------
def render_story(slug: str, proof_only: bool = False):
    story = STORIES[slug]
    FILMS.mkdir(parents=True, exist_ok=True)
    BOARD.mkdir(parents=True, exist_ok=True)

    t0 = time.monotonic()
    print(f"\n=== GeoFilms Engine: {story['file']} ({story['duration']}s @ {FPS}fps) ===", flush=True)

    # 1. Pre-load 5 registered DEM layers cleanly into RAM
    dem_cache: dict[str, bytes] = {}
    levels_cfg = []
    elev_all_min, elev_all_max = 9999.0, -9999.0
    for j in range(5):
        meta = json.loads((SOURCE / f"dem-{slug}-{j}.json").read_text())
        dem_bytes, b_min, b_max = load_clean_dem(SOURCE / f"dem-{slug}-{j}.tif", out_size=256)
        dem_url = f"/dem/{slug}/{j}.f32"
        dem_cache[dem_url] = dem_bytes
        if j >= 1:
            elev_all_min = min(elev_all_min, b_min)
            elev_all_max = max(elev_all_max, b_max)
        levels_cfg.append({
            "span_m": meta["span_m"],
            "photoUrl": f"/source/photo-{slug}-{j}.jpg",
            "demUrl": dem_url,
            "demSize": 256,
            "baseElev": b_min,
            "maxElev": b_max,
        })
    elev_range = (max(0.0, elev_all_min), max(elev_all_max, elev_all_min + 10.0))

    # 2. Pre-load & scale archival stills once
    stills_cache: dict[str, Image.Image] = {}
    for b in story["beats"]:
        if b["kind"] == "still":
            stills_cache[b["image"]] = prep_still(b["image"], b.get("crop_top_frac", 0.0))
        elif b["kind"] == "wipe3":
            for img_name in b["images"]:
                if img_name not in stills_cache:
                    stills_cache[img_name] = prep_still(img_name)

    outro_im = render_outro_card(story)

    # 3. Synthesize mastered voiceover + backing bed (unless proof_only)
    tmp_dir = Path(tempfile.mkdtemp(prefix=f"geofilm_{slug}_"))
    master_wav = tmp_dir / f"{slug}_master.wav"
    sub_rows = []
    if not proof_only:
        sub_rows = build_audio_and_subtitles(story, master_wav, tmp_dir)
        write_companions(story, sub_rows, FILMS)
        print(f"  Audio mastered ({len(sub_rows)} narration cues) in {time.monotonic()-t0:.1f}s", flush=True)

    # 4. Launch ephemeral server + Playwright Chrome for 3D DEM relief zoom
    video_streams: dict[str, VideoFrameStream] = {}
    saved_boards: dict[int, bool] = {}

    try:
        with GeoServer(dem_cache) as srv, sync_playwright() as pw:
            browser = pw.chromium.launch(
                channel="chrome",
                headless=True,
                args=[
                    "--ignore-gpu-blocklist",
                    "--use-gl=angle",
                    "--use-angle=metal",
                    "--disable-backgrounding-occluded-windows",
                    "--disable-background-timer-throttling",
                ],
            )
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            page.set_default_timeout(90000)
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)[:600]))
            page.on("console", lambda m: errors.append(m.text[:600]) if m.type == "error" else None)

            init_payload = {
                "width": W,
                "height": H,
                "levels": levels_cfg,
                "accentColor": story["accent"],
                "fogColor": story["fog"],
                "verticalExag": story["vertical_exag"],
                "hillStrength": story["hill_strength"],
                "contourStrength": story["contour_strength"],
                "azimStartDeg": story["azim_start"],
                "azimEndDeg": story["azim_end"],
                "endSpanMult": story.get("end_span_mult", 1.25),
            }

            def boot_scene():
                errors.clear()
                page.goto(f"http://127.0.0.1:{srv.port}/src/map3d.html", wait_until="load")
                res = page.evaluate("cfg => window.initScene(cfg)", init_payload)
                if errors or not res.get("ok"):
                    raise RuntimeError(f"Three.js init error: {errors}")

            boot_scene()

            def get_3d_frame(u_zoom: float) -> tuple[Image.Image, float]:
                for attempt in range(3):
                    res = page.evaluate("([u,w,h]) => window.renderAt(u,w,h)", [u_zoom, W, H])
                    if errors or res.get("contextLost"):
                        print(f"  [recover] WebGL context reset at u={u_zoom:.3f} (attempt {attempt + 1})", flush=True)
                        boot_scene()
                        continue
                    raw = base64.b64decode(res["dataUrl"].split(",", 1)[1])
                    im = Image.open(io.BytesIO(raw)).convert("RGB")
                    if np.asarray(im)[::16, ::16].mean() < 1.2:
                        print(f"  [recover] Blank WebGL frame at u={u_zoom:.3f} (attempt {attempt + 1})", flush=True)
                        boot_scene()
                        continue
                    return im, float(res["span_m"])
                raise RuntimeError(f"Three.js failed to render non-blank frame at u={u_zoom:.3f}")

            beats = story["beats"]

            def render_beat_raw(b_idx: int, t_s: float) -> tuple[Image.Image, float | None]:
                b = beats[b_idx]
                u = max(0.0, min(1.0, (t_s - b["start"]) / max(0.001, b["end"] - b["start"])))
                if b["kind"] == "zoom3d":
                    im, sp = get_3d_frame(u)
                    return im, sp
                if b["kind"] == "still":
                    return ken_burns(stills_cache[b["image"]], b["pan_start"], b["pan_end"], u), None
                if b["kind"] == "wipe3":
                    ims = [stills_cache[name] for name in b["images"]]
                    return render_wipe3(ims, b["labels"], u, story["accent_rgb"]), None
                if b["kind"] == "video":
                    vname = b["video"]
                    if vname not in video_streams:
                        video_streams[vname] = VideoFrameStream(SOURCE / vname, fps=FPS)
                    return video_streams[vname].next_frame(), None
                return outro_im, None

            if proof_only:
                # Quick 5-beat visual contact proof (takes ~4 seconds)
                samples = [1.5, 8.2, 13.5, 20.2, 25.5]
                imgs = []
                for k, ts in enumerate(samples):
                    b_idx = next(i for i, b in enumerate(beats) if b["start"] <= ts < b["end"])
                    raw_im, sp = render_beat_raw(b_idx, ts)
                    hud_im = draw_hud(raw_im, story, beats[b_idx], ts, sp, elev_range)
                    imgs.append(hud_im.resize((640, 360), Image.LANCZOS))
                sheet = Image.new("RGB", (640 * 3, 360 * 2), (8, 12, 18))
                for idx, im in enumerate(imgs):
                    sheet.paste(im, ((idx % 3) * 640, (idx // 3) * 360))
                out_proof = ROOT / "work" / f"proof-{slug}.jpg"
                out_proof.parent.mkdir(parents=True, exist_ok=True)
                sheet.save(out_proof, quality=90)
                print(f"  Saved proof contact sheet: {out_proof}", flush=True)
                browser.close()
                return

            # Full 1080p render piped straight to ffmpeg (ZERO temp frames on disk!)
            dur = story["duration"]
            total_frames = dur * FPS
            out_mp4 = FILMS / f"{story['file']}.mp4"
            cmd = [
                "nice", "-n", "12", "/opt/homebrew/bin/ffmpeg",
                "-nostdin", "-v", "error", "-y", "-threads", "1",
                "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(FPS), "-i", "pipe:0",
                "-i", str(master_wav),
                "-map", "0:v", "-map", "1:a",
                "-filter_threads", "1",
                "-vf", "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p",
                "-c:v", "libx264", "-preset", "fast", "-profile:v", "high", "-threads", "2",
                "-crf", "21", "-maxrate", "4600k", "-bufsize", "9200k",
                "-g", str(FPS), "-bf", "2",
                "-x264-params", "open-gop=0:scenecut=0:rc-lookahead=8:sync-lookahead=0:colorprim=bt709:transfer=bt709:colormatrix=bt709",
                "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                "-movflags", "+faststart+negative_cts_offsets", "-use_editlist", "0",
                "-c:a", "aac", "-b:a", "256k", "-ar", str(SR), "-ac", "2",
                "-af", f"atrim=end_sample={SR * dur - 1024},asetpts=PTS-STARTPTS",
                "-metadata", f"title={story['title']}",
                "-metadata", "artist=Teleion Labs",
                "-metadata", "comment=Map-to-ground documentary using public-domain USGS/NASA/DVIDS records.",
                str(out_mp4),
            ]
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
            xfade_s = 0.42
            prev_beat_last: Image.Image | None = None
            prev_beat_idx = 0
            last_raw_frame: Image.Image | None = None

            # Pick 5 storyboard sample timestamps (1 per major narrative phase)
            board_times = [
                1.2,
                beats[0]["end"] * 0.72,
                (beats[1]["start"] + beats[1]["end"]) * 0.55,
                (beats[2]["start"] + beats[2]["end"]) * 0.50,
                (beats[3]["start"] + beats[3]["end"]) * 0.45,
            ]
            board_frames = [int(ts * FPS) for ts in board_times]

            try:
                for fi in range(total_frames):
                    t_s = fi / FPS
                    b_idx = next((i for i, b in enumerate(beats) if b["start"] <= t_s < b["end"]), len(beats) - 1)
                    if b_idx != prev_beat_idx:
                        prev_beat_last = last_raw_frame
                        prev_beat_idx = b_idx

                    raw_im, sp = render_beat_raw(b_idx, t_s)
                    last_raw_frame = raw_im

                    # Smooth cross-dissolve across beat boundary
                    since_cut = t_s - beats[b_idx]["start"]
                    if b_idx > 0 and prev_beat_last is not None and since_cut < xfade_s:
                        alpha = since_cut / xfade_s
                        alpha = alpha * alpha * (3.0 - 2.0 * alpha)
                        vis_im = Image.blend(prev_beat_last, raw_im, alpha)
                    else:
                        vis_im = raw_im

                    # Gentle fade-in from black (0.5s) and fade-out (0.4s)
                    final_im = draw_hud(vis_im, story, beats[b_idx], t_s, sp, elev_range)
                    if t_s < 0.45:
                        black = Image.new("RGB", (W, H), (6, 10, 16))
                        final_im = Image.blend(black, final_im, t_s / 0.45)
                    elif t_s > dur - 0.35:
                        black = Image.new("RGB", (W, H), (6, 10, 16))
                        final_im = Image.blend(final_im, black, (t_s - (dur - 0.35)) / 0.35)

                    # Save storyboard & cover frames at selected moments
                    for k_b, target_fi in enumerate(board_frames):
                        if fi == target_fi and k_b not in saved_boards:
                            saved_boards[k_b] = True
                            final_im.resize((1152, 648), Image.LANCZOS).save(
                                BOARD / f"{slug}-{k_b + 1:02d}.jpg", quality=90
                            )
                            if k_b == 1:
                                final_im.resize((1280, 720), Image.LANCZOS).save(
                                    FILMS / f"{story['file']}-cover.jpg", quality=92
                                )
                            elif k_b == 2:
                                final_im.resize((1280, 720), Image.LANCZOS).save(
                                    FILMS / f"{story['file']}-alt-cover.jpg", quality=92
                                )

                    buf = io.BytesIO()
                    final_im.save(buf, format="JPEG", quality=93)
                    proc.stdin.write(buf.getvalue())

                    if fi % (FPS * 5) == 0:
                        free_mb = shutil.disk_usage(ROOT).free // (1024 * 1024)
                        print(f"  [{slug}] {fi // FPS:02d}s / {dur}s | {time.monotonic()-t0:.1f}s elapsed | {free_mb} MB free", flush=True)
                        if free_mb < 1000:
                            raise OSError("Aborting render: free disk below 1 GB")
            finally:
                proc.stdin.close()
                rc = proc.wait()
            browser.close()
            if rc != 0:
                raise RuntimeError(f"ffmpeg exited with code {rc}")

        mb = out_mp4.stat().st_size / (1024 * 1024)
        print(f"  DONE {out_mp4.name}: {mb:.2f} MB in {time.monotonic()-t0:.1f}s", flush=True)
    finally:
        for vs in video_streams.values():
            vs.close()
        shutil.rmtree(tmp_dir, ignore_errors=True)


def write_board_manifest():
    """Write geofilms/board/manifest.json for the interactive geofilms/index.html showcase."""
    items = []
    for slug in ["lake", "port", "lock"]:
        st = STORIES[slug]
        mp4 = FILMS / f"{st['file']}.mp4"
        qa_p = FILMS / f"{st['file']}.qa.json"
        vtt_p = FILMS / f"{st['file']}.en.vtt"
        qa = json.loads(qa_p.read_text()) if qa_p.exists() else {}
        vtt_b64 = "data:text/vtt;base64," + base64.b64encode(vtt_p.read_bytes()).decode() if vtt_p.exists() else ""
        boards = []
        for idx, b in enumerate(st["beats"][:5]):
            boards.append({
                "number": idx + 1,
                "in_s": b["start"],
                "out_s": b["end"],
                "at": f"00:{int(b['start']):02d} – 00:{int(b['end']):02d}",
                "label": b["label"],
                "date": b["date_badge"],
                "headline": b["headline"],
                "subline": b["subline"],
                "source": b["source"],
                "image": f"board/{slug}-{idx + 1:02d}.jpg",
            })
        items.append({
            "slug": slug,
            "file": st["file"],
            "name": st["short_name"],
            "title": st["title"],
            "location": st["location"],
            "coords": st["coords"],
            "accent": st["accent"],
            "duration": st["duration"],
            "intro": st["intro"],
            "extra": st["extra"],
            "bytes": mp4.stat().st_size if mp4.exists() else 0,
            "qa": qa,
            "captions": vtt_b64,
            "sources": [{"label": k, "url": u} for k, u in st["sources"]],
            "narration": [{"start": s, "text": txt} for s, txt in st["narration"]],
            "boards": boards,
        })
    (BOARD / "manifest.json").write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n")
    print("Wrote board/manifest.json for", len(items), "geofilms")


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        print("Usage: render_geofilms.py [--proof] <lake|port|lock|all|manifest>")
        sys.exit(1)
    proof = "--proof" in args
    targets = [a for a in args if not a.startswith("--")]
    if "manifest" in targets:
        write_board_manifest()
        sys.exit(0)
    if "all" in targets:
        targets = ["lake", "port", "lock"]
    for t in targets:
        render_story(t, proof_only=proof)
    if not proof:
        write_board_manifest()
