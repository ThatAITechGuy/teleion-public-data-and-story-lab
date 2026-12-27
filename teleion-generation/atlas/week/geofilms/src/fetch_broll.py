#!/usr/bin/env python3
"""Extract lightweight 10-second 1080p public-domain DVIDS B-roll clips directly via
HTTP range-seeking (avoids downloading 550+ MB full raw files onto a tight SSD).

Preserves full source URL, DVIDS ID, Date Taken, videographer attribution, and SHA-256.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "source"
REVIEW = ROOT / "work" / "review"
FFMPEG = "/opt/homebrew/bin/ffmpeg"
FFPROBE = "/opt/homebrew/bin/ffprobe"

CLIPS = [
    {
        "slug": "port",
        "key": "lb2",
        "dvids_id": "822461",
        "page_url": "https://www.dvidshub.net/video/822461/b-roll-long-beach-sea-port",
        "title": "B-Roll - Long Beach Sea Port",
        "captured_date": "2021-08-04",
        "attribution": "Mani Albrecht, U.S. Customs and Border Protection, via DVIDS (ID 822461)",
        "start_s": 32.0,
        "duration_s": 10.0,
        "out_name": "broll-port.mp4",
    },
    {
        "slug": "lock",
        "key": "lockvid",
        "dvids_id": "1002692",
        "page_url": "https://www.dvidshub.net/video/1002692/chicago-harbor-lock-opening-day-2026",
        "title": "Chicago Harbor Lock Opening Day 2026",
        "captured_date": "2026-04-15",
        "attribution": "Emily Helton, U.S. Army Corps of Engineers Chicago District, via DVIDS (ID 1002692)",
        "start_s": 18.0,
        "duration_s": 10.0,
        "out_name": "broll-lock.mp4",
    },
]


def check_disk_headroom(min_free_mb: int = 500) -> float:
    free_mb = shutil.disk_usage(ROOT).free / (1024 * 1024)
    if free_mb < min_free_mb:
        raise RuntimeError(f"Insufficient disk headroom ({free_mb:.1f} MB < {min_free_mb} MB)")
    return free_mb


def extract_clip(spec: dict, url: str) -> dict:
    out_mp4 = SOURCE / spec["out_name"]
    meta_json = out_mp4.with_suffix(".json")
    if out_mp4.is_file() and out_mp4.stat().st_size > 200_000 and meta_json.is_file():
        print(f"SKIP {out_mp4.name} (already extracted: {out_mp4.stat().st_size / 1e6:.2f} MB)")
        return json.loads(meta_json.read_text(encoding="utf-8"))

    cmd = [
        "nice", "-n", "12",
        FFMPEG, "-nostdin", "-v", "error", "-y",
        "-ss", str(spec["start_s"]),
        "-i", url,
        "-t", str(spec["duration_s"]),
        "-an",
        "-vf", "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,format=yuv420p",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-movflags", "+faststart",
        "-threads", "2",
        str(out_mp4),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    if proc.returncode != 0 or not out_mp4.is_file() or out_mp4.stat().st_size < 100_000:
        raise RuntimeError(f"ffmpeg range extract failed for {spec['slug']}: {proc.stderr[:300]}")

    # Extract 3-frame review contact strip for visual verification
    REVIEW.mkdir(parents=True, exist_ok=True)
    review_jpg = REVIEW / f"broll-{spec['slug']}-strip.jpg"
    subprocess.run(
        [
            FFMPEG, "-nostdin", "-v", "error", "-y",
            "-i", str(out_mp4),
            "-vf", "fps=0.35,scale=360:202,tile=3x1:padding=4:color=black",
            "-frames:v", "1", "-q:v", "3",
            str(review_jpg),
        ],
        check=True,
    )

    probe = json.loads(
        subprocess.check_output(
            [
                FFPROBE, "-v", "error",
                "-show_entries", "stream=width,height,r_frame_rate,nb_frames,codec_name:format=duration,size",
                "-of", "json",
                str(out_mp4),
            ],
            text=True,
        )
    )
    sha = hashlib.sha256(out_mp4.read_bytes()).hexdigest()
    receipt = {
        "file": out_mp4.name,
        "slug": spec["slug"],
        "dvids_id": spec["dvids_id"],
        "page_url": spec["page_url"],
        "media_url": url,
        "title": spec["title"],
        "captured_date": spec["captured_date"],
        "attribution": spec["attribution"],
        "disclaimer": "The appearance of U.S. Department of Defense (DoD) visual information does not imply or constitute DoD endorsement.",
        "extract_start_s": spec["start_s"],
        "extract_duration_s": spec["duration_s"],
        "bytes": out_mp4.stat().st_size,
        "sha256": sha,
        "probe": probe,
        "review_strip": str(review_jpg.relative_to(ROOT)),
    }
    meta_json.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"OK {out_mp4.name}: {receipt['bytes'] / 1e6:.2f} MB, sha256={sha[:12]}, captured={spec['captured_date']}")
    return receipt


def main() -> int:
    free_mb = check_disk_headroom()
    print(f"Disk headroom OK: {free_mb / 1024:.2f} GiB free")
    chosen = json.loads((SOURCE / "chosen.json").read_text(encoding="utf-8"))
    results = []
    for spec in CLIPS:
        url = chosen[spec["key"]]
        try:
            results.append(extract_clip(spec, url))
        except Exception as exc:
            print(f"WARN {spec['slug']} remote B-roll unavailable ({exc}); renderer will use archival fallback.", file=sys.stderr)
    print(f"Extracted {len(results)}/{len(CLIPS)} DVIDS B-roll clips.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
