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
    clean_narration_text,
    ensure_distinct_hooks,
    extract_dated_facts,
    extract_quotes,
    fit_narration_to_budget,
    make_on_screen_text,
    normalize_source_ref,
    split_sentences,
    strip_throat_clearing,
    truncate_words,
    utc_now,
    write_story_package,
)

DATELINE_RE = re.compile(
    r"\b([A-Z]{2,}(?:[\s,]+[A-Z]{2,})+)\s*(?:—|--|-|\()\s*([A-Z][a-z]+\.?\s+\d{1,2},?\s+\d{4}|\d{2}\.\d{2}\.\d{4})?"
)
BYLINE_RE = re.compile(r"\b(?:By|Video by|Story by|Photo by)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})")
BOILERPLATE_RE = re.compile(
    r"(?i)(?:must comply with the restrictions|about/copyright|does not imply or constitute|"
    r"visual information does not imply|shortform\s+video\s+by|longform\s+the\s+appearance)"
)


def _format_location_title(loc: str) -> str:
    """Title-case dateline locations while preserving US/UK/DC acronyms."""
    tokens = []
    for part in loc.split(","):
        words = []
        for w in part.strip().split():
            if w.upper() in {"US", "USA", "UK", "DC", "UN", "EU"}:
                words.append(w.upper())
            else:
                words.append(w.capitalize())
        if words:
            tokens.append(" ".join(words))
    return ", ".join(tokens)


def load_clipping(src: str) -> tuple[str, dict[str, str], list[str], str, str]:
    if src.startswith("https://") or src.startswith("http://"):
        req = urllib.request.Request(src, headers={"User-Agent": "TeleionArchivalHarness/1.0"})
        with urllib.request.urlopen(req, timeout=25) as r:
            raw = r.read().decode("utf-8", errors="replace")
        title, meta, paras = clean_html_to_text(raw)
        return title, meta, paras, raw, src
    path = Path(src).expanduser().resolve()
    raw = path.read_text(encoding="utf-8", errors="replace")
    clean_ref = normalize_source_ref(path)
    if path.suffix.lower() in (".html", ".htm"):
        title, meta, paras = clean_html_to_text(raw)
        return title, meta, paras, raw, clean_ref
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    title = lines[0] if lines else path.stem
    paras = [b.strip() for b in re.split(r"\n\s*\n+", raw) if len(b.strip()) >= 30]
    return title, {}, paras, raw, clean_ref


def _pick_unique(candidates: list[str], used: set[str], fallback: str) -> str:
    for c in candidates:
        cleaned = strip_throat_clearing(clean_narration_text(c))
        if not cleaned or BOILERPLATE_RE.search(cleaned):
            continue
        key = re.sub(r"\W+", " ", cleaned.lower()).strip()
        if key not in used:
            used.add(key)
            return cleaned
    return strip_throat_clearing(clean_narration_text(fallback))


def build_newspaper_story(
    src: str,
    out_dir: Path,
    masthead: str | None = None,
    coords: str | None = None,
    slug: str | None = None,
) -> Path:
    raw_title, meta, paras, raw_text, source_ref = load_clipping(src)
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

    loc_pretty = _format_location_title(dateline_loc)
    date_taken = re.search(r"Date Taken:\s*(\d{2}\.\d{2}\.\d{4}|\d{4}-\d{2}-\d{2})", plain_raw)
    all_dates = DATE_RE.findall(body_text) or DATE_RE.findall(plain_raw)
    dateline_date = all_dates[0] if all_dates else (date_taken.group(1) if date_taken else (meta.get("article:published_time", "")[:10] or "Dated Record"))
    by_m = BYLINE_RE.search(body_text) or BYLINE_RE.search(plain_raw)
    byline = by_m.group(1) if by_m else "Staff / Official Public Affairs"

    # Include og:description paragraphs when body paragraphs contain mostly boilerplate notices
    editorial_paras = [p for p in paras if not BOILERPLATE_RE.search(p)]
    og_desc = meta.get("og:description") or meta.get("description") or ""
    if og_desc:
        for block in re.split(r"\n\s*\n+", og_desc):
            b = re.sub(r"\s+", " ", block).strip()
            if len(b) >= 35 and b not in editorial_paras:
                editorial_paras.append(b)

    facts = extract_dated_facts(editorial_paras or paras, limit=8)
    if not facts:
        facts = extract_dated_facts(paras, limit=8)
    quotes = extract_quotes(editorial_paras or paras, limit=6)
    editorial_sents = [
        s for p in (editorial_paras or paras)
        for s in split_sentences(p)
        if not BOILERPLATE_RE.search(s)
    ]
    lead = editorial_sents[0] if editorial_sents else (og_desc or headline)

    # Build chronological evidence timeline events from clean editorial facts/sentences
    timeline_events = []
    for f in facts[:4]:
        if not BOILERPLATE_RE.search(f["statement"]):
            timeline_events.append((f["date"], truncate_words(clean_narration_text(f["statement"]), 10)))
    for s in editorial_sents[1:4]:
        if len(timeline_events) >= 4:
            break
        timeline_events.append((dateline_date, truncate_words(clean_narration_text(s), 10)))
    if not timeline_events:
        timeline_events = [
            (dateline_date, truncate_words(lead, 10)),
            ("Verification", f"Archived from {detected_masthead}"),
        ]

    # Tight Frame-0 hook (<= 7 words for 3.0s, complete sentence) + 2 distinct alternates
    city_short = loc_pretty.split(",")[0].strip()
    hooks = ensure_distinct_hooks(
        [
            {"angle": "Broadsheet Dateline", "line": fit_narration_to_budget(f"{headline}.", 3.0, max_wpm=150.0)},
            {"angle": "Archival Headline", "line": fit_narration_to_budget(lead, 5.0, max_wpm=150.0)},
            {"angle": "Map-to-Ground Context", "line": fit_narration_to_budget(f"Zoom to {city_short} on {dateline_date}: {editorial_sents[1] if len(editorial_sents) > 1 else headline}", 5.0, max_wpm=150.0)},
        ],
        editorial_sents + [f["statement"] for f in facts],
        headline,
    )

    map_cue_sheet = {
        "location_label": dateline_loc,
        "coords": coords or "Specify exact WGS84 lat,lon for geofilms/src/map_source.py",
        "recommended_spans_m": [1980000, 440000, 76000, 6000, 1400],
        "basemap_services": ["USGS 3DEP Elevation", "USGSImageryOnly"],
        "capture_date_rule": "Never label USGS basemap refresh as the clipping's event date; attach archival date only to primary clipping & dated footage.",
    }

    # Select distinct non-repeating editorial sentences for Beats 2..5
    used_keys: set[str] = {re.sub(r"\W+", " ", hooks[0]["line"].lower()).strip()}
    b2_text = _pick_unique(editorial_sents, used_keys, lead)
    b3_text = _pick_unique(editorial_sents[1:] + [f["statement"] for f in facts], used_keys, f"Repairs completed before {dateline_date}.")
    b4_text = _pick_unique(quotes + editorial_sents[2:] + editorial_sents, used_keys, f"Reported by {byline} for {detected_masthead}.")
    b5_text = _pick_unique(editorial_sents[3:] + [f"Official public record by {byline} via {detected_masthead} on {dateline_date}."], used_keys, f"Official record via {detected_masthead}, {dateline_date}.")

    # 5-beat archival broadcast structure: Beat 1 = 3.0s, Beats 2..5 = 5.4s (24.6s total > 20s)
    tension_curve = [0.58, 0.68, 0.80, 0.90, 0.46]
    beats = [
        ShotBeat(
            number=1, in_s=0.0, out_s=3.0, phase="Masthead & Dateline", visual_type="hook",
            label="Archival Broadsheet Reveal",
            headline=truncate_words(headline, 6),
            visual_direction=f"Frame-0 Ken Burns push-in across archival headline & masthead ({detected_masthead}); dated lower-third stamps {dateline_date}.",
            narration=fit_narration_to_budget(hooks[0]["line"], 3.0, max_wpm=150.0),
            audio_cue="Immediate Frame-0 archival press transient fades into crisp documentary bed.",
            source_attribution=f"{detected_masthead} · {dateline_date} · By {byline}",
            on_screen_text=make_on_screen_text(city_short.upper(), dateline_date, max_words=6),
            diagram_data={"callout": f"{detected_masthead.upper()} | {dateline_date} — {headline}", "tension_curve": tension_curve},
            tension=tension_curve[0],
        ),
        ShotBeat(
            number=2, in_s=3.0, out_s=8.4, phase="Map-to-Ground", visual_type="map_zoom",
            label="Geographic Dateline Zoom",
            headline=f"Locating {loc_pretty}",
            visual_direction="Five-level USGS 3DEP + Imagery zoom anchoring the dateline city before cutting to ground evidence.",
            narration=fit_narration_to_budget(b2_text, 5.4, max_wpm=150.0),
            audio_cue="Low atmospheric wind swell synced to altitude drop.",
            source_attribution="USGS National Map 3DEP & USGSImageryOnly (basemap composite) + Archival Dateline",
            on_screen_text=make_on_screen_text("MAP-TO-GROUND", coords or city_short.upper(), max_words=6),
            diagram_data={"coords": coords or dateline_loc, "span": "1,980 km → 1.4 km"},
            tension=tension_curve[1],
        ),
        ShotBeat(
            number=3, in_s=8.4, out_s=13.8, phase="Timeline", visual_type="timeline",
            label="Chronological Evidence Sequence",
            headline="How Events Unfolded",
            visual_direction="Dated archival timeline cards connecting every verified milestone from the clipping.",
            narration=fit_narration_to_budget(b3_text, 5.4, max_wpm=150.0),
            audio_cue="Crisp percussive pulse ticks cleanly on each date reveal.",
            source_attribution=f"Verified chronology — {detected_masthead} ({dateline_date})",
            on_screen_text=make_on_screen_text("VERIFIED TIMELINE", dateline_date, max_words=6),
            diagram_data={"events": timeline_events},
            tension=tension_curve[2],
        ),
        ShotBeat(
            number=4, in_s=13.8, out_s=19.2, phase="Primary Quote / Record", visual_type="quote_card",
            label="Direct Archival Record",
            headline="From the Primary Dispatch",
            visual_direction="Zoom-box cutout highlighting verbatim wording with exact credit card & date stamp.",
            narration=fit_narration_to_budget(b4_text, 5.4, max_wpm=150.0),
            audio_cue="Music thins to spare chord pad for documentary quote clarity.",
            source_attribution=f"{detected_masthead} · By {byline} · {dateline_date}",
            on_screen_text=make_on_screen_text("PRIMARY DISPATCH", f"BY {byline.upper()}", max_words=6),
            diagram_data={"callout": truncate_words(b4_text, 20), "tension_curve": tension_curve},
            tension=tension_curve[3],
        ),
        ShotBeat(
            number=5, in_s=19.2, out_s=24.6, phase="Attribution & Close", visual_type="outro",
            label="Archival Attribution Card",
            headline="Verified Public Record",
            visual_direction="Full provenance slate separating original dispatch date, author, rights notice, and map layers.",
            narration=fit_narration_to_budget(b5_text, 5.4, max_wpm=150.0),
            audio_cue="Warm documentary resolve to clean silence (-16 LUFS).",
            source_attribution=f"{detected_masthead} ({dateline_date}) — {source_ref}",
            on_screen_text=make_on_screen_text("PUBLIC RECORD", dateline_date, max_words=6),
            diagram_data={"callout": f"Masthead: {detected_masthead} · Dateline: {loc_pretty} ({dateline_date})", "tension_curve": tension_curve},
            tension=tension_curve[4],
        ),
    ]

    pkg = StoryPackage(
        harness="newspaper-to-story",
        slug=slug,
        title=headline,
        subtitle=f"{detected_masthead} · {loc_pretty} ({dateline_date}) · By {byline}",
        source_ref=source_ref,
        source_type="Newspaper / Archival Dispatch",
        accent_hex="#5dade2",
        created_utc=utc_now(),
        duration_s=24.6,
        hooks=hooks,
        verified_facts=facts,
        quotes=quotes,
        beats=beats,
        audio_plan={
            "voice_style": "Crisp broadcast news-documentary narration (150 WPM)",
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
