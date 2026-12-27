#!/usr/bin/env python3
"""Newspaper / Archival Clipping to Story Harness.

Separates masthead, headline, dateline (city + date), verified facts, and direct quotes;
builds chronological timeline, map-to-ground cue sheet (compatible with geofilms/),
attribution lower-thirds, and interactive storyboard.

Usage:
    python3 newspaper_to_story.py <clipping_file_or_url> --out <output_dir> [--masthead <name>] [--coords <lat,lon>]
"""
from __future__ import annotations

import argparse
import re
import urllib.request
from pathlib import Path

from core import (
    DATE_RE,
    ShotBeat,
    StoryPackage,
    clean_html_to_text,
    extract_dated_facts,
    extract_quotes,
    split_sentences,
    truncate_words,
    utc_now,
    write_story_package,
)

DATELINE_RE = re.compile(
    r"\b([A-Z]{2,}(?:[\s,]+[A-Z]{2,})+)\s*(?:—|--|-|\()\s*([A-Z][a-z]+\.?\s+\d{1,2},?\s+\d{4}|\d{2}\.\d{2}\.\d{4})?"
)
BYLINE_RE = re.compile(r"\b(?:By|Video by|Story by|Photo by)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})")


def load_clipping(src: str) -> tuple[str, dict[str, str], list[str], str, str]:
    if src.startswith("https://") or src.startswith("http://"):
        req = urllib.request.Request(src, headers={"User-Agent": "TeleionArchivalHarness/1.0"})
        with urllib.request.urlopen(req, timeout=25) as r:
            raw = r.read().decode("utf-8", errors="replace")
        title, meta, paras = clean_html_to_text(raw)
        return title, meta, paras, raw, src
    path = Path(src).expanduser().resolve()
    raw = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() in (".html", ".htm"):
        title, meta, paras = clean_html_to_text(raw)
        return title, meta, paras, raw, str(path)
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    title = lines[0] if lines else path.stem
    paras = [b.strip() for b in re.split(r"\n\s*\n+", raw) if len(b.strip()) >= 30]
    return title, {}, paras, raw, str(path)


def build_newspaper_story(
    src: str,
    out_dir: Path,
    masthead: str | None = None,
    coords: str | None = None,
    slug: str | None = None,
) -> Path:
    raw_title, meta, paras, raw_text, source_ref = load_clipping(src)
    # Separate masthead vs headline cleanly
    parts = [p.strip() for p in re.split(r"\s+[-|·—]\s+", raw_title) if p.strip()]
    detected_masthead = masthead or (parts[0] if len(parts) >= 2 and len(parts[0]) <= 36 else "Archival Press Dispatch")
    headline = parts[-1] if len(parts) >= 2 else (raw_title or "Archival News Report")
    slug = slug or re.sub(r"[^a-z0-9]+", "_", headline.lower()).strip("_")[:36] or "newspaper"

    # Extract dateline, date, byline (supports wire-style datelines and agency/DVIDS metadata blocks)
    body_text = " ".join(paras)
    plain_raw = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw_text))
    loc_meta = re.search(r"Location:\s*([A-Z][A-Za-z.\s]+,\s*[A-Z][A-Za-z.\s]+(?:,\s*US)?)", plain_raw)
    dl_m = DATELINE_RE.search(body_text) or DATELINE_RE.search(plain_raw)
    if loc_meta:
        dateline_loc = loc_meta.group(1).strip(" ,")
    elif dl_m:
        dateline_loc = dl_m.group(1).strip(" ,")
    else:
        dateline_loc = "LOCATION VERIFIED IN CLIPPING"

    date_taken = re.search(r"Date Taken:\s*(\d{2}\.\d{2}\.\d{4}|\d{4}-\d{2}-\d{2})", plain_raw)
    all_dates = DATE_RE.findall(body_text) or DATE_RE.findall(plain_raw)
    dateline_date = all_dates[0] if all_dates else (date_taken.group(1) if date_taken else (meta.get("article:published_time", "")[:10] or "Dated Record"))
    by_m = BYLINE_RE.search(body_text) or BYLINE_RE.search(plain_raw)
    byline = by_m.group(1) if by_m else "Staff / Official Public Affairs"

    facts = extract_dated_facts(paras, limit=8)
    quotes = extract_quotes(paras, limit=6)
    sents = [s for p in paras for s in split_sentences(p)]
    lead = meta.get("description") or meta.get("og:description") or (sents[0] if sents else headline)

    # Build chronological evidence timeline events
    timeline_events = []
    for f in facts[:4]:
        timeline_events.append((f["date"], truncate_words(f["statement"], 10)))
    if not timeline_events:
        timeline_events = [
            (dateline_date, truncate_words(lead, 10)),
            ("Verification", f"Archived from {detected_masthead}"),
        ]

    hooks = [
        {"angle": "Broadsheet Dateline", "line": f"{dateline_loc}, {dateline_date} — {truncate_words(lead, 20)}"},
        {"angle": "Archival Headline", "line": f"“{headline}” — {truncate_words(facts[0]['statement'] if facts else lead, 18)}"},
        {"angle": "Map-to-Ground Context", "line": f"Zoom down to {dateline_loc.title()} on {dateline_date} to see what happened on the ground."},
    ]

    # Map-to-ground cue sheet directly interoperable with geofilms/
    map_cue_sheet = {
        "location_label": dateline_loc,
        "coords": coords or "Specify exact WGS84 lat,lon for geofilms/src/map_source.py",
        "recommended_spans_m": [1980000, 440000, 76000, 6000, 1400],
        "basemap_services": ["USGS 3DEP Elevation", "USGSImageryOnly"],
        "capture_date_rule": "Never label USGS basemap refresh as the clipping's event date; attach archival date only to primary clipping & dated footage.",
    }

    f0 = facts[0]["statement"] if len(facts) > 0 else lead
    f1 = facts[1]["statement"] if len(facts) > 1 else (sents[min(2, len(sents) - 1)] if sents else f0)
    f2 = facts[2]["statement"] if len(facts) > 2 else (sents[min(4, len(sents) - 1)] if sents else f1)
    q0 = quotes[0] if quotes else f1

    beats = [
        ShotBeat(
            number=1, in_s=0.0, out_s=6.5, phase="Masthead & Dateline", visual_type="hook",
            label="Archival Broadsheet Reveal",
            headline=truncate_words(headline, 7),
            visual_direction=f"Ken Burns push-in across archival headline & masthead ({detected_masthead}); dated broadcast lower-third stamps {dateline_date}.",
            narration=hooks[0]["line"],
            audio_cue="Subtle archival paper/teletype texture fades into crisp documentary bed.",
            source_attribution=f"{detected_masthead} · {dateline_date} · By {byline}",
            diagram_data={"callout": f"{detected_masthead.upper()} | {dateline_date} — {headline}", "tension_curve": [0.50, 0.65, 0.78, 0.85, 0.68, 0.45]},
            tension=0.62,
        ),
        ShotBeat(
            number=2, in_s=6.5, out_s=14.0, phase="Map-to-Ground", visual_type="map_zoom",
            label="Geographic Dateline Zoom",
            headline=f"Locating {dateline_loc.title()}",
            visual_direction="Five-level USGS 3DEP + Imagery zoom anchoring the dateline city before cutting to ground evidence.",
            narration=truncate_words(f0, 28),
            audio_cue="Low atmospheric wind swell synced to altitude drop.",
            source_attribution="USGS National Map 3DEP & USGSImageryOnly (basemap composite) + Archival Dateline",
            diagram_data={"coords": coords or dateline_loc, "span": "1,980 km → 1.4 km"},
            tension=0.70,
        ),
        ShotBeat(
            number=3, in_s=14.0, out_s=22.0, phase="Timeline", visual_type="timeline",
            label="Chronological Evidence Sequence",
            headline="How Events Unfolded",
            visual_direction="Dated archival timeline cards connecting every verified milestone from the clipping.",
            narration=truncate_words(f1, 28),
            audio_cue="Crisp percussive pulse ticks cleanly on each date reveal.",
            source_attribution=f"Verified chronology — {detected_masthead} ({dateline_date})",
            diagram_data={"events": timeline_events},
            tension=0.80,
        ),
        ShotBeat(
            number=4, in_s=22.0, out_s=29.5, phase="Primary Quote / Record", visual_type="quote_card",
            label="Direct Archival Record",
            headline="From the Primary Dispatch",
            visual_direction="Zoom-box cutout highlighting verbatim wording with exact credit card & date stamp.",
            narration=truncate_words(q0, 28),
            audio_cue="Music thins to spare chord pad for documentary quote clarity.",
            source_attribution=f"{detected_masthead} · By {byline} · {dateline_date}",
            diagram_data={"callout": truncate_words(q0, 24), "tension_curve": [0.50, 0.65, 0.78, 0.88, 0.70, 0.45]},
            tension=0.84,
        ),
        ShotBeat(
            number=5, in_s=29.5, out_s=36.0, phase="Attribution & Close", visual_type="outro",
            label="Archival Attribution Card",
            headline="Verified Public Record",
            visual_direction="Full provenance slate separating original dispatch date, author, rights notice, and map layers.",
            narration=truncate_words(f2, 24),
            audio_cue="Warm documentary resolve to clean silence (-16 LUFS).",
            source_attribution=f"{detected_masthead} ({dateline_date}) — {source_ref}",
            diagram_data={"callout": f"Masthead: {detected_masthead} · Dateline: {dateline_loc} ({dateline_date})", "tension_curve": [0.50, 0.65, 0.78, 0.88, 0.70, 0.40]},
            tension=0.45,
        ),
    ]

    pkg = StoryPackage(
        harness="newspaper-to-story",
        slug=slug,
        title=headline,
        subtitle=f"{detected_masthead} · {dateline_loc} ({dateline_date}) · By {byline}",
        source_ref=source_ref,
        source_type="Newspaper / Archival Dispatch",
        accent_hex="#5dade2",
        created_utc=utc_now(),
        duration_s=36.0,
        hooks=hooks,
        verified_facts=facts,
        quotes=quotes,
        beats=beats,
        audio_plan={
            "voice_style": "Crisp broadcast news-documentary narration (170 WPM)",
            "sfx_cues": ["subtle archival texture on open", "altitude whoosh on map-to-ground", "soft clock tick on timeline"],
            "target_lufs": -16.0,
        },
        render_manifest={
            "resolution": [1920, 1080],
            "fps": 24,
            "map_to_ground_cue_sheet": map_cue_sheet,
            "qa_validator": "../publish/src/check.py",
        },
        extras={
            "masthead": detected_masthead,
            "headline": headline,
            "dateline_location": dateline_loc,
            "dateline_date": dateline_date,
            "byline": byline,
            "map_to_ground_cue_sheet": map_cue_sheet,
        },
    )
    return write_story_package(pkg, out_dir)


def main():
    ap = argparse.ArgumentParser(description="Convert a newspaper clipping or archival news release into a StoryPackage.")
    ap.add_argument("input", help="Path to clipping HTML/TXT or HTTPS URL")
    ap.add_argument("--out", required=True, type=Path, help="Output directory")
    ap.add_argument("--masthead", help="Explicit publication/agency masthead name")
    ap.add_argument("--coords", help="Optional WGS84 coordinates (e.g. '41.8884°N, 87.6064°W') for map-to-ground cue sheet")
    ap.add_argument("--slug", help="Optional output slug")
    args = ap.parse_args()
    board = build_newspaper_story(args.input, args.out, masthead=args.masthead, coords=args.coords, slug=args.slug)
    print(f"[newspaper-to-story] Built interactive storyboard -> {board}")


if __name__ == "__main__":
    main()
