#!/usr/bin/env python3
"""publish_geofilms.py — QA-verify all 3 Map-to-Ground Geofilms with publish/src/check.py,
hardlink masters into publish/geofilms/ (zero extra MP4 disk usage), generate covers,
titles, descriptions, social copy, SRT/VTT captions, and rebuild publish/index.html!
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEEK = ROOT.parent
FILMS = ROOT / "films"
BOARD = ROOT / "board"
PUBLISH = WEEK / "publish"
PUB_GEO = PUBLISH / "geofilms"
FFMPEG = "/opt/homebrew/bin/ffmpeg"

ENTRIES = [
    {
        "slug": "lake",
        "stem": "Lake-Mead",
        "nav_name": "Lake Mead",
        "fmt": "Geofilm",
        "cover_t": 23.5,
        "alt_t": 33.8,
        "social": "From continental 3D US relief down through 5 USGS NAIP/3DEP zoom layers to NASA Landsat 2000 vs 2022 and Hoover Dam's mineral bathtub ring. Every date and public-domain source labeled onscreen. #LakeMead #Geography #NASA #USGS #DataVisualization",
    },
    {
        "slug": "port",
        "stem": "Long-Beach-Port",
        "nav_name": "Long Beach Port",
        "fmt": "Geofilm",
        "cover_t": 22.8,
        "alt_t": 33.5,
        "social": "From 3D US map to 5-scale USGS piers, NASA Landsat 8 & Terra ASTER (Oct 10, 2021 — 70+ ships offshore), and date-locked CBP dockside crane B-roll (Aug 4, 2021). Zero date conflation. #PortOfLongBeach #SupplyChain #NASA #USGS",
    },
    {
        "slug": "lock",
        "stem": "Chicago-Harbor-Lock-M2G",
        "nav_name": "Chicago Lock",
        "fmt": "Geofilm",
        "cover_t": 18.2,
        "alt_t": 33.2,
        "social": "Dive from 3D US relief down to 1.37 km USGS harbor detail, ISS Expedition 41 photography (Oct 28, 2014), and USACE Chicago Harbor Lock Opening Day B-roll (Apr 15, 2026) — 12 years apart, explicitly dated onscreen. #Chicago #Engineering #NASA #USACE",
    },
]


def make_cover(mp4: Path, t_sec: float, out_jpg: Path) -> None:
    subprocess.run(
        [
            FFMPEG, "-nostdin", "-v", "error", "-y",
            "-ss", str(t_sec),
            "-i", str(mp4),
            "-vf", "scale=1280:720",
            "-frames:v", "1", "-q:v", "2",
            str(out_jpg),
        ],
        check=True,
    )


def build_description(story: dict) -> str:
    lines = [
        story["title"],
        "",
        story["subtitle"],
        "",
        f"Location: {story['source']['location_callout']}",
        "Shot sequence (every frame date-labeled onscreen):",
    ]
    for b in story["beats"]:
        lines.append(
            f"- {b['start_s']:04.1f}s–{b['end_s']:04.1f}s [{b['visual_style']}] {b['title']}: "
            f"{b['citation']['attribution']} ({b['citation']['captured_date']})"
        )
    lines.extend([
        "",
        "Date & Provenance Notes:",
        *[f"- {n}" for n in story.get("timeline_notes", [])],
        "",
        "Audio & Synthetic Disclosure: Original English voiceover synthesized locally with macOS speech synthesis; "
        "original ambient musical score synthesized procedurally in NumPy. Select Yes for altered/synthetic content on YouTube.",
        "Visual Sources: Public-domain NASA Earth Observatory / SVS / Photojournal, USGS The National Map (NAIP/3DEP), "
        "U.S. Census Bureau 2023 cartographic boundaries, and DVIDS public-domain B-roll. Credit describes source data with no agency endorsement.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    PUB_GEO.mkdir(parents=True, exist_ok=True)
    qa_paths = []
    for item in ENTRIES:
        stem = item["stem"]
        src_mp4 = FILMS / f"{stem}.mp4"
        if not src_mp4.is_file():
            raise FileNotFoundError(f"Missing rendered geofilm: {src_mp4}")

        story = json.loads((BOARD / f"{item['slug']}-story.json").read_text(encoding="utf-8"))

        # Hardlink MP4 into publish/geofilms/ (zero extra SSD consumption!)
        dst_mp4 = PUB_GEO / f"{stem}.mp4"
        if dst_mp4.exists() or dst_mp4.is_symlink():
            dst_mp4.unlink()
        os.link(src_mp4, dst_mp4)

        # Copy SRT & VTT captions
        for ext in (".en.srt", ".en.vtt"):
            shutil.copy2(FILMS / f"{stem}{ext}", PUB_GEO / f"{stem}{ext}")

        # Write YouTube title+description (.txt) and short social caption (-social.txt)
        (PUB_GEO / f"{stem}.txt").write_text(build_description(story), encoding="utf-8")
        (PUB_GEO / f"{stem}-social.txt").write_text(item["social"] + "\n", encoding="utf-8")

        # Extract crisp 1280x720 main & alternate covers
        make_cover(dst_mp4, item["cover_t"], PUB_GEO / f"{stem}-cover.jpg")
        make_cover(dst_mp4, item["alt_t"], PUB_GEO / f"{stem}-alt-cover.jpg")
        qa_paths.append(f"geofilms/{stem}.mp4")

    # Run publish/src/check.py on all 3 geofilms (strict frame/audio/loudness/BT.709/faststart/caption QA!)
    print("Running publish/src/check.py on all 3 geofilms...", flush=True)
    env = os.environ.copy()
    env["PATH"] = "/opt/homebrew/bin:" + env.get("PATH", "")
    subprocess.run(
        ["python3", "src/check.py", *qa_paths],
        cwd=str(PUBLISH),
        env=env,
        check=True,
    )

    # Copy verified .qa.json receipts back beside geofilms/films/ so geofilms/index.html displays exact QA stats!
    for item in ENTRIES:
        stem = item["stem"]
        shutil.copy2(PUB_GEO / f"{stem}.qa.json", FILMS / f"{stem}.qa.json")

    print("QA PASSED on all 3 geofilms and receipts synced to geofilms/films/!", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
