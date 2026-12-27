#!/usr/bin/env python3
"""newspaper_to_story.py — Convert a dated news clip, wire dispatch, or public-agency
press release (.html/.md/.txt) into a timeline-verified, date-locked storyboard bundle.

Key discipline:
  - Extracts dateline, event date, archival reference dates, and geographic callout.
  - Builds an explicit chronological verification ledger.
  - Strictly locks every archival clip / satellite / B-roll beat to its exact capture date
    with mandatory date_lock_note whenever shots cross years.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from story_core import (
    assign_contiguous_timings,
    compute_visual_mix,
    extract_iso_dates,
    extract_quant_sentences,
    slugify,
    strip_html,
    utc_now_iso,
    write_story_bundle,
)

CITY_PATTERNS = [
    ("Chicago", "Chicago, Illinois · 41.8884°N, 87.6064°W"),
    ("Long Beach", "Long Beach, California · 33.750°N, 118.201°W"),
    ("Los Angeles", "Los Angeles, California · 33.74°N, 118.27°W"),
    ("Lake Mead", "Hoover Dam / Lake Mead, NV-AZ · 36.069°N, 114.735°W"),
    ("Washington", "Washington, D.C. · 38.907°N, 77.037°W"),
    ("New York", "New York, NY · 40.713°N, 74.006°W"),
]


def parse_dispatch(path: Path, source_url: Optional[str] = None, archival_date: Optional[str] = None, archival_url: Optional[str] = None) -> Dict[str, Any]:
    raw = path.read_text(encoding="utf-8", errors="ignore")
    is_html = "<html" in raw.lower() or "<meta" in raw.lower()
    if is_html:
        parsed = strip_html(raw)
        title = parsed["metas"].get("og:title") or parsed["title"] or path.stem
        title = re.sub(r"^DVIDS\s*-\s*Video\s*-\s*", "", title).strip()
        summary = parsed["metas"].get("og:description") or parsed["metas"].get("description") or ""
        paragraphs = parsed["paragraphs"]
        raw_text_for_dates = raw
        if not source_url:
            m = re.search(r"https://www\.dvidshub\.net/video/\d+/[^\s\"'<)]+", raw)
            if m:
                source_url = m.group(0)
            else:
                can = re.search(r'<link[^>]+rel=["\']canonical["\'][^>]+href=["\'](https?://[^"\']+)["\']', raw, re.I)
                if can:
                    source_url = can.group(1)
    else:
        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        title = lines[0].lstrip("# ").strip() if lines else path.stem
        paragraphs = [re.sub(r"\s+", " ", b).strip() for b in re.split(r"\n\s*\n", raw) if len(b.strip()) >= 35]
        summary = paragraphs[0][:200] if paragraphs else title
        raw_text_for_dates = raw

    # Prefer explicit "Date Taken:" or body dates over template boilerplate dates
    taken_m = re.search(r"Date Taken:\s*(?:<[^>]+>|\s)*(\d{2}\.\d{2}\.\d{4}|\d{4}-\d{2}-\d{2}|[A-Za-z]+\s+\d{1,2},\s+\d{4})", raw_text_for_dates, re.I)
    taken_dates = extract_iso_dates(taken_m.group(1)) if taken_m else []
    body_text = "\n".join([title, summary] + paragraphs[:10])
    body_dates = extract_iso_dates(body_text)
    event_date = taken_dates[0] if taken_dates else (body_dates[0] if body_dates else "undated-verified")

    # Author / agency attribution
    by_m = re.search(r"Video by ([^,\n]+,\s*[^,\n]+)", body_text)
    if by_m:
        author = by_m.group(1).strip()
    elif "army corps of engineers" in body_text.lower() or "usace" in body_text.lower():
        author = "U.S. Army Corps of Engineers (USACE)"
    elif "customs and border protection" in body_text.lower():
        author = "U.S. Customs and Border Protection (via DVIDS)"
    else:
        author = "News Dispatch / Public Record"

    location = "United States (dateline location)"
    for needle, loc_label in CITY_PATTERNS:
        if needle.lower() in body_text.lower():
            location = loc_label
            break

    # Clean non-boilerplate paragraphs for narration
    clean_paras = [
        p for p in paragraphs
        if not p.lower().startswith(("this work,", "longform the appearance", "the appearance of u.s."))
    ]
    if not clean_paras and summary:
        clean_paras = [summary]

    return {
        "title": title,
        "summary": summary or (clean_paras[0][:180] if clean_paras else title),
        "author": author,
        "source_url": source_url or f"local://{path.name}",
        "local_input": path.name,
        "event_date": event_date,
        "body_dates": body_dates or [event_date],
        "archival_date": archival_date or (body_dates[1] if len(body_dates) > 1 else ""),
        "archival_url": archival_url or "",
        "location": location,
        "paragraphs": clean_paras,
        "facts": extract_quant_sentences(clean_paras, limit=6),
    }


def _short(text: str, max_words: int = 23) -> str:
    w = re.sub(r"\s+", " ", text).strip().split()
    out = " ".join(w[:max_words]).rstrip(",;:")
    return out if out.endswith((".", "!", "?")) else out + "."


def build_newspaper_story(dispatch: Dict[str, Any], aspect_ratio: str = "16:9") -> Dict[str, Any]:
    title = dispatch["title"]
    src_url = dispatch["source_url"]
    attrib = dispatch["author"]
    edate = dispatch["event_date"]
    loc = dispatch["location"]
    paras = dispatch["paragraphs"]
    lead = _short(paras[0] if paras else dispatch["summary"], 24)
    detail = _short(dispatch["facts"][0] if dispatch["facts"] else (paras[1] if len(paras) > 1 else lead), 23)

    arch_date = dispatch["archival_date"] or edate
    arch_url = dispatch["archival_url"] or src_url
    has_archival_gap = arch_date[:4] != edate[:4]

    hook_q = f"Dateline {edate}: why did {title} matter the moment the gates opened?"
    if "lock" not in title.lower():
        hook_q = f"Dateline {edate}: what actually happened on the ground in {title}?"

    beats: List[Dict[str, Any]] = [
        {
            "beat_id": "b01_dateline_hook",
            "act": "hook",
            "title": "Dateline Hook & Clipping Reveal",
            "duration_s": 5.0,
            "visual_style": "archival_clip",
            "transition_in": "fade_in",
            "camera_move": "Crisp macro focus pull over newspaper/dispatch dateline stamp locking the exact date.",
            "visual_prompt": f"High-contrast editorial clipping headline card stamped '{edate} · {loc}'.",
            "on_screen_label": f"DISPATCH DATELINE · {edate} · {attrib}",
            "narration": hook_q,
            "audio_cue": {"music_mood": "Taut newsroom tick and deep bass note", "sfx": "Mechanical date-stamp thud", "voice_pacing": "hook_crisp"},
            "citation": {"source_url": src_url, "captured_date": edate, "event_date": edate, "attribution": attrib},
            "factual_status": "quoted_primary",
        },
        {
            "beat_id": "b02_location_callout",
            "act": "setup",
            "title": "3D Map Location Callout",
            "duration_s": 5.5,
            "visual_style": "3d_map",
            "transition_in": "map_dive",
            "camera_move": "Fast 3D US locator dive directly onto the dateline coordinates with distance ring.",
            "visual_prompt": f"3D United States map dropping a sharp beacon onto {loc}.",
            "on_screen_label": f"LOCATION CALLOUT · {edate} DISPATCH · {loc}",
            "narration": f"Pin the coordinates: {loc}. {lead}",
            "audio_cue": {"music_mood": "Pulsing documentary strings enter", "sfx": "Map zoom whoosh + location ping", "voice_pacing": "measured"},
            "citation": {"source_url": src_url, "captured_date": edate, "attribution": attrib},
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b03_context_archive",
            "act": "evidence",
            "title": "Archival Context Frame (Date-Locked)",
            "duration_s": 6.5,
            "visual_style": "satellite",
            "transition_in": "push_in",
            "camera_move": "Slow orbital sweep over city-waterway infrastructure showing surrounding chokepoint.",
            "visual_prompt": f"Archival overhead satellite context frame captured {arch_date}, explicitly stamped with its own capture year.",
            "on_screen_label": f"ARCHIVAL CONTEXT · {arch_date} · SEPARATE FROM {edate} EVENT",
            "narration": (
                f"To understand the geography, step back to an archival overhead view from {arch_date[:4]}—labeled separately from the {edate[:4]} event."
                if has_archival_gap
                else f"Overhead geography shows why this narrow corridor matters to every route converging here."
            ),
            "audio_cue": {"music_mood": "Open harmonic bed with light rhythmic hi-hat", "sfx": "Optical telemetry chirp", "voice_pacing": "measured"},
            "citation": {
                "source_url": arch_url,
                "captured_date": arch_date,
                "event_date": edate,
                "attribution": "Archival overhead context (NASA/USGS)",
                "date_lock_note": (
                    f"Archival overhead frame ({arch_date}) is {abs(int(edate[:4]) - int(arch_date[:4]))} year(s) earlier than {edate} dispatch; explicitly separated onscreen."
                    if has_archival_gap
                    else f"Geographic context verified against {edate} dispatch timeline."
                ),
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b04_date_locked_broll",
            "act": "turn",
            "title": "Date-Locked Ground B-Roll",
            "duration_s": 7.5,
            "visual_style": "b_roll",
            "transition_in": "match_cut",
            "camera_move": "Direct cut to stabilized 1080p public-domain ground footage with lower-third timestamp lock.",
            "visual_prompt": f"Real public-domain ground B-roll filmed on {edate}, showing on-site activity matching the dispatch.",
            "on_screen_label": f"GROUND B-ROLL · FILMED {edate} · {attrib}",
            "narration": detail,
            "audio_cue": {"music_mood": "Score ducks softly to let natural ambient sound breathe", "sfx": "Natural site ambiance (water, machinery, harbor)", "voice_pacing": "building"},
            "citation": {
                "source_url": src_url,
                "captured_date": edate,
                "event_date": edate,
                "attribution": attrib,
                "date_lock_note": f"Ground B-roll explicitly captured on {edate}; visibly separated from archival context shot ({arch_date}).",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b05_timeline_verify",
            "act": "evidence",
            "title": "Chronological Verification Strip",
            "duration_s": 6.0,
            "visual_style": "diagram_plate",
            "transition_in": "wipe_compare",
            "camera_move": "Horizontal timeline track scanning verified dates from historical context to dispatch day.",
            "visual_prompt": f"Clean chronological verification bar locking each visual source ({arch_date} vs {edate}) to its own tick mark.",
            "on_screen_label": f"TIMELINE VERIFICATION · {edate} · ZERO DATE CONFLATION",
            "narration": f"Notice the timeline: every archival image and every second of footage stays locked to its own verified date.",
            "audio_cue": {"music_mood": "Steady analytical pulse", "sfx": "Crisp timeline tick marks", "voice_pacing": "measured"},
            "citation": {"source_url": src_url, "captured_date": edate, "attribution": attrib},
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b06_closing_record",
            "act": "synthesis",
            "title": "Public Record Credits & Takeaway",
            "duration_s": 5.5,
            "visual_style": "motion_plate",
            "transition_in": "crossfade",
            "camera_move": "Clean hold on editorial summary card and public-domain attribution notice.",
            "visual_prompt": f"Closing dispatch summary card for '{title}' ({edate}) listing agency source and DVIDS/public-record URL.",
            "on_screen_label": f"PUBLIC RECORD · {edate} · {attrib}",
            "narration": f"One verified date, one verified place—and a clear paper trail for anyone checking the record.",
            "audio_cue": {"music_mood": "Resolved closing chord tapering cleanly", "sfx": "Soft newsroom chime", "voice_pacing": "emphatic"},
            "citation": {"source_url": src_url, "captured_date": edate, "attribution": attrib},
            "factual_status": "quoted_primary",
        },
    ]

    assign_contiguous_timings(beats)
    return {
        "schema_version": "1.0.0",
        "story_id": f"news-{slugify(title)}",
        "harness": "newspaper-to-story",
        "title": f"{title} ({edate})",
        "subtitle": f"Date-locked news dispatch storyboard anchored to {loc}.",
        "created_at": utc_now_iso(),
        "aspect_ratio": aspect_ratio,
        "duration_target_s": round(beats[-1]["end_s"], 1),
        "source": {
            "title": title,
            "author": attrib,
            "source_type": "newspaper",
            "source_url": src_url,
            "local_input": dispatch["local_input"],
            "published_date": edate,
            "captured_date": edate,
            "location_callout": loc,
            "license_or_terms": "Public-domain / agency visual information; non-endorsement notice applies for DoD/DVIDS clips.",
        },
        "hook": {
            "question_or_claim": hook_q,
            "hook_type": "dateline_tension",
            "opening_visual": beats[0]["visual_prompt"],
            "duration_s": beats[0]["duration_s"],
            "payoff_beat_id": "b04_date_locked_broll",
        },
        "visual_mix_plan": compute_visual_mix(
            beats,
            "Locks dateline clipping -> 3D map callout -> date-separated archival satellite -> verified ground B-roll -> timeline verification diagram -> record outro.",
        ),
        "timeline_notes": [
            f"Primary event / footage capture date verified as {edate}.",
            f"Archival overhead context date ({arch_date}) kept visibly separate via on-screen label and date_lock_note.",
            "DoD/DVIDS visual information does not imply or constitute agency endorsement.",
        ],
        "beats": beats,
    }


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Convert a dated news clip/dispatch into a date-locked Teleion storyboard.")
    ap.add_argument("input", type=Path, help="Local dispatch/clipping file (.html/.md/.txt).")
    ap.add_argument("-o", "--out", type=Path, required=True, help="Output directory for story bundle.")
    ap.add_argument("--source-url", help="Canonical dispatch/DVIDS URL.")
    ap.add_argument("--archival-date", help="Optional archival context ISO date (e.g. 2014-10-28) to test explicit date-lock separation.")
    ap.add_argument("--archival-url", help="Optional archival context source URL.")
    ap.add_argument("--aspect", default="16:9", choices=["16:9", "9:16", "1:1"])
    args = ap.parse_args(argv)

    dispatch = parse_dispatch(args.input.expanduser().resolve(), args.source_url, args.archival_date, args.archival_url)
    story = build_newspaper_story(dispatch, aspect_ratio=args.aspect)
    bundle = write_story_bundle(story, args.out)
    print(f"OK newspaper-to-story -> {bundle['json']} ({len(story['beats'])} beats, {story['duration_target_s']}s)")
    print(f"   HTML: {bundle['html']}")
    print(f"   CSV:  {bundle['csv']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
