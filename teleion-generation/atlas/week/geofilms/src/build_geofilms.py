#!/usr/bin/env python3
"""Build complete 3D geofilms/ terrain assets, 3-episode interactive storyboard, and reusable town storyboard generator."""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import math
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

GEO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = GEO_ROOT / "source"
ASSETS_DIR = GEO_ROOT / "assets"
SITE_DIR = GEO_ROOT / "site"
BOARD_DIR = GEO_ROOT / "board"
WORK_DIR = GEO_ROOT / "work"
COSMOS_THREE = GEO_ROOT.parent / "cosmos" / "node_modules" / "three"

SITES: List[Dict[str, Any]] = [
    {
        "key": "lake",
        "slug": "lake-mead",
        "title": "Lake Mead: The Bathtub Ring",
        "location": "Lake Mead · Nevada / Arizona",
        "coords": "36.069°N, 114.735°W",
        "lon": -114.735,
        "lat": 36.069,
        "summary": "From continental Colorado River basin to Hoover Dam's bleached mineral shoreline — five registered USGS 3DEP + NAIP zoom levels meeting NASA Landsat imagery (2000–2022) and NASA SVS 15010 timelapse.",
        "broll_video": "../assets/broll/mead_timelapse.mp4",
        "broll_label": "NASA SVS 15010 · Annual Landsat Timelapse (2000–2022)",
        "broll_credit": "NASA Scientific Visualization Studio 15010 (Public Domain)",
        "broll_date": "July 2000 – July 2022",
        "nasa_compare": {
            "left_src": "../assets/nasa/lakemead_2000.jpg",
            "left_label": "Landsat 7 ETM+ · July 6, 2000 (Near Full Pool)",
            "right_src": "../assets/nasa/lakemead_2022.jpg",
            "right_label": "Landsat 9 OLI-2 · July 3, 2022 (27% Capacity)",
            "mid_src": "../assets/nasa/lakemead_2021.jpg",
            "mid_label": "Landsat 8 OLI · July 8, 2021",
            "credit": "NASA Earth Observatory · Story 150111 (Public Domain)",
        },
        "hooks": [
            {
                "id": "H1",
                "strategy": "contrarian_metric",
                "title": "Twenty-Seven Percent",
                "line": "In July 2022, America's largest reservoir stood at just 27 percent of capacity — its lowest point since Hoover Dam first began filling in April 1937.",
            },
            {
                "id": "H2",
                "strategy": "curiosity_gap",
                "title": "The White Stripe From Space",
                "line": "A pale mineral rim rings every canyon wall around Lake Mead. Follow the terrain down from 1,980 kilometers to see how 22 years of drought carved it into rock.",
            },
            {
                "id": "H3",
                "strategy": "visual_immersion",
                "title": "Five Zooms Into Black Canyon",
                "line": "Start across the entire Southwest, then dive through five real elevation meshes until the concrete arch of Hoover Dam locks into frame.",
            },
        ],
        "shots": [
            ("Continental Basin", "00:00 – 00:04", 4.0, "3DEP + NAIP Level 0 (1,980 km)", "Orbit high above the Colorado River watershed showing snowpack mountains feeding the arid Mojave basin.", "Across seven states and northern Mexico, one river system feeds more than forty million people.", "Low sub-bass pulse + desert wind swell", "USGS 3DEP / NAIP Service (Scale: 1,980 km)", "terrain-lake-0"),
            ("Mojave & Basin Rim", "00:04 – 00:08", 4.0, "3DEP + NAIP Level 1 (481 km)", "Smooth camera plunge from continental relief down onto the Mojave Desert and Colorado Plateau edge.", "Nearly all of that stored water converges behind a single concrete plug in Black Canyon.", "Subtle whoosh on zoom transition", "USGS 3DEP 10m DEM · Mojave Region (481 km)", "terrain-lake-1"),
            ("Lake Mead Arms", "00:08 – 00:12", 4.0, "3DEP + NAIP Level 2 (140 km)", "Tilt into oblique 3D perspective revealing Overton Arm, Virgin Basin, and Boulder Basin topography.", "From orbit, Lake Mead looks like a branching blue fracture cut through red canyon rock.", "Crystalline string harmonic rises", "USGS 3DEP + NAIP · Lake Mead Basin (140 km)", "terrain-lake-2"),
            ("Boulder Basin Relief", "00:12 – 00:16", 4.0, "3DEP + NAIP Level 3 (38 km)", "Drop lower over Boulder Basin as real 3DEP canyon walls rise steeply above the water surface.", "Notice the bleached mineral bathtub ring tracing every shoreline inlet.", "Soft sonar ping over ambient bed", "USGS 3DEP + NAIP · Boulder Basin (38 km)", "terrain-lake-3"),
            ("Hoover Dam Ground Detail", "00:16 – 00:20", 4.0, "3DEP + NAIP Level 4 (6.2 km)", "Lock onto 6.2 km ground-level detail over Hoover Dam, intake towers, and exposed shoreline benches.", "Right beside the intake towers, exposed rock marks more than a hundred and seventy feet of missing water.", "Deep metallic dam resonance", "USGS 3DEP + NAIP · Hoover Dam (6.2 km)", "terrain-lake-4"),
            ("Landsat 2000 vs 2022 Wipe", "00:20 – 00:25", 5.0, "NASA Earth Observatory Comparison", "Horizontal wipe comparing July 6, 2000 Landsat 7 ETM+ against July 3, 2022 Landsat 9 OLI-2.", "Slide twenty-two years forward: July 2000 on the left, July 2022 on the right. Capacity dropped from near full to twenty-seven percent.", "Crisp divider sweep + data click", "NASA Earth Observatory · July 6, 2000 vs July 3, 2022", "nasa-lake-compare"),
            ("Annual Satellite Timelapse", "00:25 – 00:32", 7.0, "NASA SVS 15010 (mead.mp4)", "Play real 6.67s NASA Scientific Visualization Studio Landsat timelapse showing shoreline retreat year by year.", "Year after year, the Overton Arm narrows and dry sediment deltas push out into what used to be deep water.", "Minimal piano pulse ticking per year", "NASA SVS 15010 · Landsat Timelapse 2000–2022", "nasa-lake-timelapse"),
            ("Provenance & Relief Hold", "00:32 – 00:36", 4.0, "3D Relief Closing Slate", "Pull slowly upward over the 3D Boulder Basin DEM mesh with verified source dates and credits.", "Every meter of rock and every acquisition date comes straight from public federal elevation and satellite records.", "Final warm chord decay to silence", "Sources: USGS 3DEP · USGS NAIP · NASA EO · NASA SVS 15010", "terrain-lake-4"),
        ],
    },
    {
        "key": "port",
        "slug": "port-of-long-beach",
        "title": "Port of Long Beach: Waiting to Unload",
        "location": "San Pedro Bay · California",
        "coords": "33.750°N, 118.201°W",
        "lon": -118.201,
        "lat": 33.750,
        "summary": "From Southern California's coastal mountains down to San Pedro Bay's container piers — pairing 5-scale USGS 3DEP + NAIP terrain with NASA's October 10, 2021 ship-queue imagery and public-domain DVIDS dockside B-roll.",
        "broll_video": "../assets/broll/lb1_clip.mp4",
        "broll_label": "DVIDS DOD_108693783 · Long Beach Sea Port B-Roll (Mani Albrecht)",
        "broll_credit": "DVIDS / Mani Albrecht · Nov 2021 (Public Domain)",
        "broll_date": "November 2021",
        "nasa_compare": {
            "left_src": "../assets/nasa/longbeach_2021.jpg",
            "left_label": "NASA Landsat 8 OLI · Oct 10, 2021 (San Pedro Bay Queue)",
            "right_src": "../assets/nasa/longbeach_pia24902.jpg",
            "right_label": "NASA/JPL-Caltech PIA24902 · Port Backup Overview",
            "mid_src": "../assets/textures/photo-port-4.jpg",
            "mid_label": "USGS NAIP Pier Detail (4.85 km)",
            "credit": "NASA Earth Observatory 148956 & JPL PIA24902 (Public Domain)",
        },
        "hooks": [
            {
                "id": "H1",
                "strategy": "contrarian_metric",
                "title": "Two Ports, One Bottleneck",
                "line": "On October 10, 2021, Landsat 8 looked down on San Pedro Bay and counted dozens of container ships anchored offshore outside America's two busiest ports.",
            },
            {
                "id": "H2",
                "strategy": "curiosity_gap",
                "title": "Dots Outside the Breakwater",
                "line": "Zoom in past the Los Angeles basin and tiny bright specks appear across open Pacific water. Each speck is a thousand-foot vessel waiting for a single crane slot.",
            },
            {
                "id": "H3",
                "strategy": "visual_immersion",
                "title": "From Coastal Range to Gantry Crane",
                "line": "Drop from Southern California's mountain rim straight onto the steel breakwaters and container stacks of Long Beach.",
            },
        ],
        "shots": [
            ("Pacific Coast Relief", "00:00 – 00:04", 4.0, "3DEP + NAIP Level 0 (1,980 km)", "Establish California coastline and Transverse Ranges framing the Pacific gateway.", "Nearly forty percent of America's containerized imports funnel through one sheltered stretch of Southern California coast.", "Oceanic low pad + distant foghorn shimmer", "USGS 3DEP / NAIP Service (Scale: 1,980 km)", "terrain-port-0"),
            ("Los Angeles Basin", "00:04 – 00:08", 4.0, "3DEP + NAIP Level 1 (448 km)", "Zoom past the San Gabriel Mountains into the dense metropolitan plain meeting San Pedro Bay.", "Behind the harbor sits a flat coastal plain threaded with rail yards and freight corridors.", "Soft rhythmic marimba pulse enters", "USGS 3DEP + NAIP · Southern California (448 km)", "terrain-port-1"),
            ("San Pedro Bay Shelf", "00:08 – 00:12", 4.0, "3DEP + NAIP Level 2 (96 km)", "Angle low across Palos Verdes Peninsula and the federal breakwater protecting twin ports.", "Two side-by-side complexes — Los Angeles and Long Beach — share a single deep-water harbor mouth.", "Subtle harbor buoy chime", "USGS 3DEP + NAIP · San Pedro Bay (96 km)", "terrain-port-2"),
            ("Twin Breakwater & Piers", "00:12 – 00:16", 4.0, "3DEP + NAIP Level 3 (15.4 km)", "Zoom onto artificial landfill piers, channel cuts, and the Gerald Desmond / Long Beach International Gateway span.", "Every rectangular finger of land here was engineered to berth ultra-large container vessels.", "Mechanical pulse tightens", "USGS 3DEP + NAIP · Twin Ports Complex (15.4 km)", "terrain-port-3"),
            ("Container Yard Grid", "00:16 – 00:20", 4.0, "3DEP + NAIP Level 4 (4.85 km)", "Drop to 4.85 km scale showing crisp crane rows, chassis lanes, and stacked steel boxes.", "When warehouse space fills inland, every link from ship to crane to truck backs up into the bay.", "Crisp click-track cadence", "USGS 3DEP + NAIP · Long Beach Piers (4.85 km)", "terrain-port-4"),
            ("NASA Oct 10, 2021 Queue", "00:20 – 00:25", 5.0, "NASA Landsat 8 OLI + PIA24902", "Compare NASA's October 10, 2021 Landsat view against JPL PIA24902 showing anchored vessels outside the breakwater.", "On October tenth, 2021, NASA's Landsat eight captured the queue from seven hundred kilometers up — bright hulls waiting miles offshore.", "Clean comparison sweep SFX", "NASA Earth Observatory 148956 · Oct 10, 2021", "nasa-port-compare"),
            ("Dockside Crane B-Roll", "00:25 – 00:32", 7.0, "DVIDS DOD_108693783 & 108694070", "Cut to real public-domain DVIDS ground video of gantry cranes hoisting containers onto waiting chassis.", "At ground level, each lift takes minutes, yet clearing a single mega-ship demands thousands of synchronized crane cycles.", "Authentic industrial rhythm beneath voice", "DVIDS · Mani Albrecht · Nov 2021 (Public Domain)", "broll-port"),
            ("Supply Chain Closing Slate", "00:32 – 00:36", 4.0, "3D Harbor Relief Hold", "Pull upward over the Long Beach piers with dated federal provenance credits.", "Satellite imagery, elevation grids, and dockside footage let us read global logistics from orbit down to one container latch.", "Warm synth fade out", "Sources: USGS 3DEP/NAIP · NASA EO 148956 · JPL PIA24902 · DVIDS", "terrain-port-4"),
        ],
    },
    {
        "key": "lock",
        "slug": "chicago-harbor-lock",
        "title": "Chicago Harbor Lock: The Two-Foot Gate",
        "location": "Chicago River Mouth · Illinois",
        "coords": "41.8884°N, 87.6064°W",
        "lon": -87.6064,
        "lat": 41.8884,
        "summary": "From the Great Lakes watershed down to a 600-foot concrete chamber beside Navy Pier — linking 5-scale USGS 3DEP + NAIP tiles with NASA ISS041 orbital photography and USACE Chicago District's April 15, 2026 Opening Day B-roll.",
        "broll_video": "../assets/broll/lockvid_clip.mp4",
        "broll_label": "DVIDS DOD_111630544 · Chicago Harbor Lock Opening Day 2026 (Emily Helton)",
        "broll_credit": "USACE Chicago District / DVIDS · Emily Helton · Apr 15, 2026",
        "broll_date": "April 15, 2026",
        "nasa_compare": {
            "left_src": "../assets/nasa/chicago_iss041.jpg",
            "left_label": "NASA ISS041-E-103791 · Chicago & 26 km Lakefront (Oct 2014)",
            "right_src": "../assets/textures/photo-lock-4.jpg",
            "right_label": "USGS NAIP · Chicago Harbor Lock Chamber (1.37 km)",
            "mid_src": "../assets/textures/photo-lock-3.jpg",
            "mid_label": "USGS NAIP · Chicago Loop & Navy Pier (5.9 km)",
            "credit": "NASA Earth Observatory 84943 (ISS041) & USGS National Map",
        },
        "hooks": [
            {
                "id": "H1",
                "strategy": "contrarian_metric",
                "title": "One Gate Between Two Watersheds",
                "line": "Just south of Navy Pier, a single concrete lock separates Lake Michigan from a river engineered to flow backward away from the lake.",
            },
            {
                "id": "H2",
                "strategy": "curiosity_gap",
                "title": "Eleven Meters of Relief, Millions Protected",
                "line": "Chicago's lakefront looks almost tabletop-flat on a 3D elevation map — which is exactly why two feet of water-level difference requires steel sector gates.",
            },
            {
                "id": "H3",
                "strategy": "visual_immersion",
                "title": "From the Space Station to the Sector Gate",
                "line": "Track the Lake Michigan shoreline down from an International Space Station photograph until the gates of Chicago Harbor Lock swing open for spring traffic.",
            },
        ],
        "shots": [
            ("Great Lakes Watershed", "00:00 – 00:04", 4.0, "3DEP + NAIP Level 0 (1,980 km)", "Open across the glacial basins of the Midwest showing Lake Michigan meeting the continental divide.", "Across nearly two thousand kilometers of glacial plains, Lake Michigan sits just meters above the Mississippi watershed.", "Glass-like ambient pad + lake breeze", "USGS 3DEP / NAIP Service (Scale: 1,980 km)", "terrain-lock-0"),
            ("Southern Lake Michigan", "00:04 – 00:08", 4.0, "3DEP + NAIP Level 1 (440 km)", "Glide south along the Lake Michigan shoreline toward the Chicago metropolitan arc.", "For two centuries, the mouth of the Chicago River served as the natural hinge between lake shipping and inland rivers.", "Soft plucked strings pulse", "USGS 3DEP + NAIP · Lake Michigan Basin (440 km)", "terrain-lock-1"),
            ("Chicagoland Shoreline", "00:08 – 00:12", 4.0, "3DEP + NAIP Level 2 (76 km)", "Sweep across 76 km of flat glacial lakebed terrain meeting downtown towers and breakwaters.", "In 1900, engineers reversed the river's flow to protect the city's drinking water in Lake Michigan.", "Low architectural drone builds", "USGS 3DEP + NAIP · Chicago Metro (76 km)", "terrain-lock-2"),
            ("The Loop & Navy Pier", "00:12 – 00:16", 4.0, "3DEP + NAIP Level 3 (5.9 km)", "Dive to 5.9 km directly over the Loop, Lake Shore Drive, and the harbor mouth beside Navy Pier.", "Today, controlling that boundary falls to one busy maritime structure right beside Navy Pier.", "Crisp mechanical click cadence", "USGS 3DEP + NAIP · Chicago Loop (5.9 km)", "terrain-lock-3"),
            ("Lock Chamber Micro-Relief", "00:16 – 00:20", 4.0, "3DEP + NAIP Level 4 (1.37 km)", "Resolve down to 1.37 km over the 600-foot-long, 80-foot-wide lock chamber and outer seawall.", "Inside an eighty-foot-wide concrete chamber, triangular sector gates step boats cleanly between lake level and river level.", "Water sluice rush SFX", "USGS 3DEP + NAIP · Chicago Harbor Lock (1.37 km)", "terrain-lock-4"),
            ("ISS041 Orbital View", "00:20 – 00:25", 5.0, "NASA ISS041-E-103791 Comparison", "Wipe from astronaut photography aboard the International Space Station to USGS NAIP lock detail.", "Astronauts aboard the Space Station captured twenty-six kilometers of shoreline — and the exact point where river and lake meet.", "Clean wipe transition SFX", "NASA Earth Observatory 84943 · ISS041 (Public Domain)", "nasa-lock-compare"),
            ("USACE Opening Day B-Roll", "00:25 – 00:32", 7.0, "DVIDS DOD_111630544 (Apr 15, 2026)", "Play real USACE Chicago District DVIDS ground video from April 15, 2026 lock reopening after off-season repairs.", "On April fifteenth, 2026, U.S. Army Corps of Engineers crews finished winter repairs and swung the gates open for the summer season.", "Water lapping + lock horn undertone", "USACE Chicago District / DVIDS · Emily Helton · Apr 15, 2026", "broll-lock"),
            ("Waterfront Closing Hold", "00:32 – 00:36", 4.0, "3D Lakefront Closing Slate", "Hold above the Chicago Harbor Lock 3D relief tile with complete public-domain provenance credits.", "From orbital photography to real-time lock operations, public geographic data tells the full engineering story.", "Clean harmonic resolution fade", "Sources: USGS 3DEP/NAIP · NASA ISS041 · USACE / DVIDS", "terrain-lock-4"),
        ],
    },
]


def read_f32_tiff(path: Path) -> Tuple[int, int, List[float]]:
    """Read uncompressed stripped or tiled (including sparse ocean-tile) 32-bit float GeoTIFF."""
    b = path.read_bytes()
    endian = "<" if b[:2] == b"II" else ">"
    magic, ifd_off = struct.unpack_from(endian + "HI", b, 2)
    if magic != 42:
        raise ValueError(f"Not a valid TIFF: {path}")
    (n_entries,) = struct.unpack_from(endian + "H", b, ifd_off)
    tags: Dict[int, Any] = {}
    type_sizes = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 11: 4, 12: 8}
    type_fmt = {1: "B", 3: "H", 4: "I", 11: "f", 12: "d"}
    for i in range(n_entries):
        tag, typ, cnt, val_off = struct.unpack_from(endian + "HHII", b, ifd_off + 2 + i * 12)
        sz = type_sizes.get(typ, 1) * cnt
        raw = struct.pack(endian + "I", val_off)[:sz] if sz <= 4 else b[val_off : val_off + sz]
        if typ in type_fmt:
            vals = struct.unpack(endian + type_fmt[typ] * cnt, raw)
            tags[tag] = vals[0] if cnt == 1 else list(vals)

    w = int(tags[256])
    h = int(tags[257])
    comp = int(tags.get(259, 1))
    if comp != 1:
        raise ValueError(f"Unsupported TIFF compression {comp} in {path}")

    grid = [0.0] * (w * h)
    if 273 in tags:
        offs = tags[273] if isinstance(tags[273], list) else [tags[273]]
        cnts = tags[279] if isinstance(tags[279], list) else [tags[279]]
        buf = bytearray()
        for o, c in zip(offs, cnts):
            if o > 0 and c > 0:
                buf.extend(b[o : o + c])
            else:
                buf.extend(b"\x00" * c)
        vals = struct.unpack(endian + "f" * (w * h), buf[: w * h * 4])
        grid = [v if (math.isfinite(v) and -600.0 < v < 9000.0) else 0.0 for v in vals]
    else:
        tw, th = int(tags[322]), int(tags[323])
        offs = tags[324] if isinstance(tags[324], list) else [tags[324]]
        cnts = tags[325] if isinstance(tags[325], list) else [tags[325]]
        tiles_x = (w + tw - 1) // tw
        for tidx, (o, c) in enumerate(zip(offs, cnts)):
            if o <= 0 or c < tw * th * 4:
                continue  # Sparse ocean / NoData tile stays at 0.0m
            tx = (tidx % tiles_x) * tw
            ty = (tidx // tiles_x) * th
            tfloats = struct.unpack_from(endian + "f" * (tw * th), b, o)
            for ry in range(th):
                gy = ty + ry
                if gy >= h:
                    break
                row_len = min(tw, w - tx)
                dst_off = gy * w + tx
                src_off = ry * tw
                for rx in range(row_len):
                    v = tfloats[src_off + rx]
                    grid[dst_off + rx] = v if (math.isfinite(v) and -600.0 < v < 9000.0) else 0.0
    return w, h, grid


def downsample_grid(w: int, h: int, grid: List[float], out_n: int = 128) -> Tuple[List[float], float, float, float]:
    out = [0.0] * (out_n * out_n)
    sx = (w - 1) / (out_n - 1)
    sy = (h - 1) / (out_n - 1)
    mn = 1e9
    mx = -1e9
    total = 0.0
    for y in range(out_n):
        fy = y * sy
        y0 = int(fy)
        y1 = min(h - 1, y0 + 1)
        wy = fy - y0
        r0 = y0 * w
        r1 = y1 * w
        for x in range(out_n):
            fx = x * sx
            x0 = int(fx)
            x1 = min(w - 1, x0 + 1)
            wx = fx - x0
            v = (
                grid[r0 + x0] * (1 - wx) * (1 - wy)
                + grid[r0 + x1] * wx * (1 - wy)
                + grid[r1 + x0] * (1 - wx) * wy
                + grid[r1 + x1] * wx * wy
            )
            out[y * out_n + x] = v
            if v < mn:
                mn = v
            if v > mx:
                mx = v
            total += v
    return out, mn, mx, total / len(out)


def run_ffmpeg_resize(src: Path, dst: Path, scale: str) -> None:
    if dst.exists() and dst.stat().st_size > 1024:
        return
    subprocess.run(
        [
            "nice", "-n", "12",
            "ffmpeg", "-nostdin", "-v", "error", "-y", "-threads", "1",
            "-i", str(src), "-filter_threads", "1",
            "-vf", scale, "-q:v", "3", "-frames:v", "1", "-threads", "1", str(dst),
        ],
        check=True,
    )


def build_vendor_three() -> None:
    vendor = SITE_DIR / "vendor"
    vendor.mkdir(parents=True, exist_ok=True)
    shutil.copy2(COSMOS_THREE / "build" / "three.module.js", vendor / "three.module.js")
    core_js = COSMOS_THREE / "build" / "three.core.js"
    if core_js.exists():
        shutil.copy2(core_js, vendor / "three.core.js")
    orbit_src = COSMOS_THREE / "examples" / "jsm" / "controls" / "OrbitControls.js"
    if orbit_src.exists():
        txt = orbit_src.read_text(encoding="utf-8").replace("from 'three'", "from './three.module.js'").replace('from "three"', 'from "./three.module.js"')
        (vendor / "OrbitControls.js").write_text(txt, encoding="utf-8")


def build_terrain_and_textures() -> Dict[str, Any]:
    terrain_dir = ASSETS_DIR / "terrain"
    tex_dir = ASSETS_DIR / "textures"
    nasa_dir = ASSETS_DIR / "nasa"
    for d in (terrain_dir, tex_dir, nasa_dir):
        d.mkdir(parents=True, exist_ok=True)

    # Optimize NASA comparison JPEGs
    nasa_map = {
        "lakemead_etm_2000188_lrg.jpg": "lakemead_2000.jpg",
        "lakemead_oli_2021189_lrg.jpg": "lakemead_2021.jpg",
        "lakemead_oli2_2022184_lrg.jpg": "lakemead_2022.jpg",
        "longbeach_oli_2021283_lrg.jpg": "longbeach_2021.jpg",
        "PIA24902.jpg": "longbeach_pia24902.jpg",
        "iss041e103791_lrg.jpg": "chicago_iss041.jpg",
    }
    for src_name, dst_name in nasa_map.items():
        sp = SRC_DIR / src_name
        if sp.exists():
            run_ffmpeg_resize(sp, nasa_dir / dst_name, "scale=1280:-2:force_original_aspect_ratio=decrease")

    manifest: Dict[str, Any] = {"grid_size": 128, "sites": {}}
    for site in SITES:
        key = site["key"]
        levels = []
        for lvl in range(5):
            dem_tif = SRC_DIR / f"dem-{key}-{lvl}.tif"
            dem_meta = json.loads((SRC_DIR / f"dem-{key}-{lvl}.json").read_text(encoding="utf-8"))
            photo_jpg = SRC_DIR / f"photo-{key}-{lvl}.jpg"

            w, h, grid = read_f32_tiff(dem_tif)
            ds, mn, mx, mean = downsample_grid(w, h, grid, out_n=128)
            span_elev = max(1.0, mx - mn)
            u16 = [max(0, min(65535, int(round((v - mn) / span_elev * 65535.0)))) for v in ds]
            bin_path = terrain_dir / f"dem-{key}-{lvl}.bin"
            bin_bytes = struct.pack("<" + "H" * len(u16), *u16)
            bin_path.write_bytes(bin_bytes)

            tex_dst = tex_dir / f"photo-{key}-{lvl}.jpg"
            run_ffmpeg_resize(photo_jpg, tex_dst, "scale=768:768")

            levels.append(
                {
                    "level": lvl,
                    "span_m": dem_meta["span_m"],
                    "span_label": f"{dem_meta['span_m']/1000:.1f} km" if dem_meta["span_m"] >= 10000 else f"{dem_meta['span_m']/1000:.2f} km",
                    "min_m": round(mn, 1),
                    "max_m": round(mx, 1),
                    "relief_m": round(mx - mn, 1),
                    "mean_m": round(mean, 1),
                    "bboxEPSG3857": dem_meta["bboxEPSG3857"],
                    "dem_bin": f"../assets/terrain/dem-{key}-{lvl}.bin",
                    "texture_jpg": f"../assets/textures/photo-{key}-{lvl}.jpg",
                    "source_dem_sha256": dem_meta["sha256"],
                }
            )
            print(f"  [terrain] {key}-{lvl}: span={dem_meta['span_m']/1000:6.1f}km  elev={mn:6.1f}..{mx:6.1f}m (relief={mx-mn:6.1f}m)")
        manifest["sites"][key] = {
            "key": key,
            "slug": site["slug"],
            "title": site["title"],
            "location": site["location"],
            "coords": site["coords"],
            "lon": site["lon"],
            "lat": site["lat"],
            "summary": site["summary"],
            "broll_video": site["broll_video"],
            "broll_label": site["broll_label"],
            "broll_credit": site["broll_credit"],
            "broll_date": site["broll_date"],
            "nasa_compare": site["nasa_compare"],
            "levels": levels,
        }

    (terrain_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    # Record trimmed DVIDS + NASA B-roll provenance
    broll_prov = []
    chosen = json.loads((SRC_DIR / "chosen.json").read_text(encoding="utf-8"))
    for key, fname, credit, cap_date in [
        ("mead", "mead_timelapse.mp4", "NASA SVS 15010 (Public Domain)", "2000–2022"),
        ("lb1", "lb1_clip.mp4", "DVIDS DOD_108693783 · Mani Albrecht (Public Domain)", "Nov 2021"),
        ("lb2", "lb2_clip.mp4", "DVIDS DOD_108694070 · Mani Albrecht (Public Domain)", "Nov 2021"),
        ("lockvid", "lockvid_clip.mp4", "DVIDS DOD_111630544 · USACE / Emily Helton (Public Domain)", "Apr 15, 2026"),
    ]:
        fp = ASSETS_DIR / "broll" / fname
        if fp.exists():
            broll_prov.append(
                {
                    "key": key,
                    "file": f"assets/broll/{fname}",
                    "bytes": fp.stat().st_size,
                    "sha256": hashlib.sha256(fp.read_bytes()).hexdigest(),
                    "source_url": chosen.get(key, ""),
                    "capture_date": cap_date,
                    "credit": credit,
                }
            )
    (SRC_DIR / "broll_clips.json").write_text(json.dumps(broll_prov, indent=2) + "\n", encoding="utf-8")
    return manifest


def build_storyboard_deck(manifest: Dict[str, Any]) -> None:
    BOARD_DIR.mkdir(parents=True, exist_ok=True)
    frames_dir = BOARD_DIR / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    # Create compact 16:9 storyboard thumbnails from real imagery/stills
    still_sources = {
        "lake": {
            "nasa-lake-compare": ASSETS_DIR / "nasa/lakemead_2022.jpg",
            "nasa-lake-timelapse": SRC_DIR / "lake_mead.png",
        },
        "port": {
            "nasa-port-compare": ASSETS_DIR / "nasa/longbeach_2021.jpg",
            "broll-port": WORK_DIR / "review/lb1_still.jpg",
        },
        "lock": {
            "nasa-lock-compare": ASSETS_DIR / "nasa/chicago_iss041.jpg",
            "broll-lock": WORK_DIR / "review/lockvid_still.jpg",
        },
    }

    episodes_out = []
    csv_rows = []
    narr_md = [
        "# Teleion GeoFilms — 3-Episode Map-to-Ground Narration & Hook Deck",
        "",
        "Dated broadcast scripts, 3-variant hooks, and verifiable USGS 3DEP / NAIP / NASA / DVIDS source lower-thirds.",
        "",
    ]

    for ep_idx, site in enumerate(SITES, 1):
        key = site["key"]
        ep_shots = []
        cursor = 0.0
        narr_md.extend([f"## Episode {ep_idx}: {site['title']}", "", f"- **Coordinates:** `{site['coords']}`", f"- **Location:** {site['location']}", "", "### Hook Variants", ""])
        for h in site["hooks"]:
            narr_md.append(f"- **{h['id']} (`{h['strategy']}` · {h['title']}):** \"{h['line']}\"")
        narr_md.extend(["", "### Shot-by-Shot Script", ""])

        for s_idx, (label, tc_label, dur, layer, action, narration, sfx, lower_third, thumb_key) in enumerate(site["shots"], 1):
            in_s = round(cursor, 1)
            out_s = round(cursor + dur, 1)
            cursor = out_s

            thumb_name = f"{key}-{s_idx:02d}.jpg"
            thumb_dst = frames_dir / thumb_name
            if thumb_key.startswith("terrain-"):
                lvl = int(thumb_key.split("-")[-1])
                src_img = ASSETS_DIR / "textures" / f"photo-{key}-{lvl}.jpg"
            else:
                src_img = still_sources[key].get(thumb_key, ASSETS_DIR / "textures" / f"photo-{key}-4.jpg")
            if src_img.exists():
                run_ffmpeg_resize(src_img, thumb_dst, "scale=640:360:force_original_aspect_ratio=increase,crop=640:360")

            shot_obj = {
                "number": s_idx,
                "label": label,
                "in_s": in_s,
                "out_s": out_s,
                "duration_s": dur,
                "timecode": tc_label,
                "layer": layer,
                "action": action,
                "narration": narration,
                "sfx": sfx,
                "lower_third": lower_third,
                "thumb": f"frames/{thumb_name}",
            }
            ep_shots.append(shot_obj)
            csv_rows.append(
                {
                    "episode": site["slug"],
                    "shot": s_idx,
                    "label": label,
                    "in_s": in_s,
                    "out_s": out_s,
                    "duration_s": dur,
                    "layer": layer,
                    "action": action,
                    "narration": narration,
                    "sfx": sfx,
                    "dated_lower_third": lower_third,
                    "thumb": f"frames/{thumb_name}",
                }
            )
            narr_md.extend(
                [
                    f"#### Shot {s_idx:02d} — {label} (`{tc_label}` · {layer})",
                    f"- **Visual:** {action}",
                    f"- **[LOWER THIRD]** `{lower_third}`",
                    f"- **[AUDIO]** {sfx}",
                    f"> {narration}",
                    "",
                ]
            )

        episodes_out.append(
            {
                "key": key,
                "slug": site["slug"],
                "title": site["title"],
                "location": site["location"],
                "coords": site["coords"],
                "summary": site["summary"],
                "duration_s": round(cursor, 1),
                "hooks": site["hooks"],
                "broll_video": site["broll_video"],
                "broll_label": site["broll_label"],
                "broll_credit": site["broll_credit"],
                "nasa_compare": site["nasa_compare"],
                "levels": manifest["sites"][key]["levels"],
                "shots": ep_shots,
                "proof_film": "../films/Lake-Mead-Map-to-Ground.mp4" if key == "lake" else "",
            }
        )

    (BOARD_DIR / "episodes.json").write_text(json.dumps(episodes_out, indent=2) + "\n", encoding="utf-8")
    (BOARD_DIR / "Narration.md").write_text("\n".join(narr_md), encoding="utf-8")

    with (BOARD_DIR / "Shot-list.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(
            fh,
            fieldnames=["episode", "shot", "label", "in_s", "out_s", "duration_s", "layer", "action", "narration", "sfx", "dated_lower_third", "thumb"],
        )
        w.writeheader()
        w.writerows(csv_rows)

    payload = json.dumps(episodes_out, ensure_ascii=False).replace("</script>", "<\\/script>")
    board_html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark">
<title>Teleion GeoFilms · 3-Episode Map-to-Ground Storyboard & Hook Deck</title>
<style>
:root{{--bg:#0d1016;--panel:#161b23;--panel2:#10141c;--rule:#2d3646;--ink:#faf4e6;--soft:#aab7c9;--cta:#ffbe73;--mint:#7ce8d5;--mono:Menlo,Consolas,monospace}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}}
main{{width:min(1440px,95%);margin:auto;padding:22px 6px 56px}}
a{{color:var(--cta);text-underline-offset:4px}}
button,.btn{{border:1px solid var(--rule);background:var(--panel);color:var(--ink);padding:8px 14px;border-radius:7px;font:13.5px inherit;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:6px}}
button:hover,.btn:hover{{border-color:var(--cta)}}
button[aria-pressed=true],.btn.primary{{background:var(--cta);color:#201207;border-color:var(--cta);font-weight:650}}
header,.row,.actions{{display:flex;align-items:center;gap:10px;flex-wrap:wrap}}header,.row{{justify-content:space-between}}
header{{border-top:2px solid var(--rule);padding:12px 0 18px}}
.brand{{font:750 13px -apple-system,sans-serif;letter-spacing:.16em;text-transform:uppercase}}
.brand:before{{content:'';display:inline-block;width:11px;height:11px;transform:rotate(45deg);background:var(--cta);margin-right:12px}}
.tag,.mono{{font:11.5px var(--mono);text-transform:uppercase;letter-spacing:.07em;color:var(--soft)}}
h1,h2,h3{{margin:0;font-family:Georgia,serif;font-weight:400}}
h1{{font-size:clamp(34px,4.5vw,60px);letter-spacing:-.04em;line-height:1.06}}
.tabs{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:16px 0 22px}}
.tabs button{{padding:13px 15px;text-align:left;display:block;border-radius:10px}}
.tabs button[aria-pressed=true]{{background:#2e2016;color:#ffedd6;border-color:var(--cta)}}
.tabs small{{display:block;font:11px var(--mono);color:var(--mint);margin-bottom:4px}}
.hooks{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:16px 0 24px}}
.hook{{background:var(--panel);border:1px solid var(--rule);border-radius:10px;padding:15px}}
.hook strong{{display:block;font:600 15px Georgia,serif;margin:5px 0}}
.hook p{{margin:0;font-size:13.5px;color:#d6deea}}
.media-band{{display:grid;grid-template-columns:1.4fr 1fr;gap:16px;margin-bottom:26px}}
.card{{background:var(--panel);border:1px solid var(--rule);border-radius:11px;padding:16px}}
video{{width:100%;aspect-ratio:16/9;background:#070a10;border-radius:8px;display:block}}
.shots{{display:grid;grid-template-columns:repeat(4,1fr);gap:13px;margin-top:14px}}
.shot{{background:var(--panel);border:1px solid var(--rule);border-radius:10px;overflow:hidden;display:flex;flex-direction:column}}
.shot img{{width:100%;aspect-ratio:16/9;object-fit:cover;display:block}}
.shot .body{{padding:13px;display:flex;flex-direction:column;gap:7px;flex:1}}
.shot h3{{font-size:17px;line-height:1.22}}
.shot p{{margin:0;font-size:13px;color:#c7d1df}}
.shot blockquote{{margin:2px 0;padding-left:10px;border-left:2.5px solid var(--cta);font:14px/1.4 Georgia,serif;color:var(--ink)}}
.lt{{margin-top:auto;padding:7px 9px;background:#0e131b;border-left:3px solid var(--mint);font:11px var(--mono);color:var(--mint);border-radius:4px}}
@media(max-width:1100px){{.shots{{grid-template-columns:repeat(2,1fr)}}.media-band{{grid-template-columns:1fr}}}}
@media(max-width:720px){{.tabs,.hooks,.shots{{grid-template-columns:1fr}}}}
</style>
</head>
<body>
<main>
<header>
  <span class="brand">Teleion GeoFilms · 3-Episode Storyboard</span>
  <div class="actions">
    <a class="btn primary" href="../site/index.html">Launch 3D WebGL Engine ↗</a>
    <a class="btn" href="../films/Lake-Mead-Map-to-Ground.mp4">Watch Proof MP4 ↗</a>
    <a class="btn" href="Shot-list.csv">Shot-list.csv</a>
    <a class="btn" href="Narration.md">Narration.md</a>
    <a class="btn" href="episodes.json">episodes.json</a>
  </div>
</header>

<nav class="tabs" id="epTabs"></nav>
<div class="row" style="margin-bottom:8px">
  <div><h1 id="epTitle"></h1><p id="epSummary" style="color:var(--soft);max-width:78ch;margin-top:6px"></p></div>
  <span class="mono" id="epMeta" style="color:var(--mint)"></span>
</div>

<section>
  <span class="tag">3 Hook Variants</span>
  <div class="hooks" id="hookGrid"></div>
</section>

<section class="media-band">
  <div class="card">
    <div class="row" style="margin-bottom:10px"><span class="tag" id="vidTitle"></span><span class="mono" id="vidCredit"></span></div>
    <video id="epVideo" controls playsinline preload="metadata"></video>
  </div>
  <div class="card">
    <span class="tag">5-Level Registered USGS 3DEP + NAIP Zoom Ladder</span>
    <div id="zoomList" style="margin-top:10px;display:grid;gap:8px"></div>
    <div class="actions" style="margin-top:14px"><a class="btn primary" id="open3d" href="../site/index.html">Fly This Terrain in 3D Three.js ↗</a></div>
  </div>
</section>

<section>
  <div class="row"><h2>8-Shot Map-to-Ground Storyboard</h2><span class="tag">Dated Lower-Thirds · Verified Public Sources</span></div>
  <div class="shots" id="shotGrid"></div>
</section>
</main>
<script>
const EPISODES = {payload};
const $ = id => document.getElementById(id);
let cur = 0;

function render(idx) {{
  cur = idx;
  const ep = EPISODES[idx];
  const tabs = $('epTabs');
  tabs.innerHTML = '';
  EPISODES.forEach((e, i) => {{
    const b = document.createElement('button');
    b.setAttribute('aria-pressed', String(i === idx));
    b.innerHTML = `<small>Episode ${{i+1}} · ${{e.coords}}</small><strong>${{e.title}}</strong>`;
    b.onclick = () => render(i);
    tabs.appendChild(b);
  }});
  $('epTitle').textContent = ep.title;
  $('epSummary').textContent = ep.summary;
  $('epMeta').textContent = `${{ep.location}} · ${{ep.shots.length}} shots · ${{ep.duration_s}}s`;
  $('hookGrid').innerHTML = ep.hooks.map(h => `<div class="hook"><span class="tag">${{h.id}} · ${{h.strategy}}</span><strong>${{h.title}}</strong><p>“${{h.line}}”</p></div>`).join('');
  const v = $('epVideo');
  v.src = ep.proof_film || ep.broll_video;
  $('vidTitle').textContent = ep.proof_film ? 'Mastered Proof Film (Lake-Mead-Map-to-Ground.mp4)' : ep.broll_label;
  $('vidCredit').textContent = ep.broll_credit;
  $('open3d').href = '../site/index.html#' + ep.key;
  $('zoomList').innerHTML = ep.levels.map(l => `<div class="row" style="padding:7px 10px;background:#10151e;border-radius:6px;border:1px solid #263142"><span><strong>L${{l.level}}</strong> · ${{l.span_label}}</span><span class="mono" style="color:var(--cta)">${{l.min_m}}m – ${{l.max_m}}m (Δ ${{l.relief_m}}m)</span></div>`).join('');
  $('shotGrid').innerHTML = ep.shots.map(s => `
    <article class="shot">
      <img src="${{s.thumb}}" alt="Shot ${{s.number}}">
      <div class="body">
        <div class="row"><span class="tag">Shot ${{String(s.number).padStart(2,'0')}}</span><span class="mono">${{s.timecode}}</span></div>
        <h3>${{s.label}}</h3>
        <p>${{s.action}}</p>
        <blockquote>“${{s.narration}}”</blockquote>
        <p style="color:#9ad7d0;font-size:12px">SFX: ${{s.sfx}}</p>
        <div class="lt">${{s.lower_third}}</div>
      </div>
    </article>`).join('');
}}
render(0);
</script>
</body>
</html>
"""
    (BOARD_DIR / "index.html").write_text(board_html, encoding="utf-8")
    print(f"Wrote 3-episode storyboard deck: {BOARD_DIR / 'index.html'} (24 shots across 3 episodes)")


def generate_town_storyboard(name: str, lon: float, lat: float, out_path: Path) -> None:
    """Reusable Map-to-Ground storyboard generator for any US town/county coordinate."""
    spans = [1980000, 440000, 96000, 15000, 3500]
    shots = [
        {"shot": i + 1, "level": i, "span_m": sp, "label": f"{name} Zoom L{i} ({sp/1000:.1f} km)", "lower_third": f"USGS 3DEP + NAIP · {name} ({lat:.4f}°N, {lon:.4f}°W)"}
        for i, sp in enumerate(spans)
    ]
    out_path.write_text(json.dumps({"town": name, "lon": lon, "lat": lat, "zoom_ladder": shots}, indent=2) + "\n", encoding="utf-8")
    print(f"Generated reusable Map-to-Ground template for {name} -> {out_path}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Build 3D geofilms WebGL terrain assets and 3-episode storyboard deck.")
    ap.add_argument("--town", help="Optional: generate a reusable Map-to-Ground storyboard JSON for a custom US town/county")
    ap.add_argument("--lon", type=float, default=-114.735)
    ap.add_argument("--lat", type=float, default=36.069)
    ap.add_argument("--out", help="Output JSON path when --town is specified")
    args = ap.parse_args()

    if args.town:
        generate_town_storyboard(args.town, args.lon, args.lat, Path(args.out or f"{args.town.lower().replace(' ', '-')}-geofilm.json"))
        return 0

    print("1/3 Copying local Three.js runtime...")
    build_vendor_three()
    print("2/3 Processing 15 real USGS 3DEP DEMs + 15 NAIP textures + NASA assets...")
    manifest = build_terrain_and_textures()
    print("3/3 Building 3-episode interactive Storyboard + Narration & Hook Deck...")
    build_storyboard_deck(manifest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
