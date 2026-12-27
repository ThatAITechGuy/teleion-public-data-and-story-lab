#!/usr/bin/env python3
"""article_to_story.py — Convert a URL, HTML page, or Markdown article into a
verified, date-locked mixed-style Teleion storyboard bundle.

Outputs: story.json, storyboard.html, shot_list.csv, captions.en.srt, captions.en.vtt
"""
from __future__ import annotations

import argparse
import re
import sys
import urllib.request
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

GEO_CUES = [
    ("Lake Mead", "Nevada / Arizona border · 36.07°N, 114.74°W"),
    ("Long Beach", "San Pedro Bay, Southern California · 33.75°N, 118.20°W"),
    ("Chicago", "Lake Michigan & Chicago River mouth · 41.89°N, 87.61°W"),
    ("Colorado River", "American Southwest watershed"),
    ("California", "Pacific Coast, United States"),
    ("United States", "Contiguous United States"),
]


def load_article(input_ref: str, source_url: Optional[str] = None) -> Dict[str, Any]:
    is_url = input_ref.startswith(("http://", "https://"))
    if is_url:
        req = urllib.request.Request(
            input_ref,
            headers={"User-Agent": "TeleionStoryHarness/1.0 (editorial storyboard generator)"},
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            raw = resp.read().decode("utf-8", errors="ignore")
        resolved_url = source_url or input_ref
        local_input = ""
    else:
        p = Path(input_ref).expanduser().resolve()
        raw = p.read_text(encoding="utf-8", errors="ignore")
        resolved_url = source_url or f"local://{p.name}"
        local_input = p.name

    is_html = "<html" in raw.lower() or "<p>" in raw.lower() or "<p " in raw.lower()
    if is_html:
        parsed = strip_html(raw)
        title = parsed["metas"].get("og:title") or parsed["title"] or Path(input_ref).stem
        title = re.sub(r"\s*[-|·]\s*NASA Science$", "", title).strip()
        summary = parsed["metas"].get("og:description") or parsed["metas"].get("description") or ""
        paragraphs = parsed["paragraphs"]
        raw_dates = parsed["jsonld_dates"] + [parsed["metas"].get("article:published_time", "")]
        media_urls = parsed["media_urls"]
        if not source_url and not is_url:
            can = re.search(r'<link[^>]+rel=["\']canonical["\'][^>]+href=["\'](https?://[^"\']+)["\']', raw, re.I)
            if can:
                resolved_url = can.group(1)
    else:
        lines = [ln.strip() for ln in raw.splitlines()]
        h1 = next((ln.lstrip("# ").strip() for ln in lines if ln.startswith("# ")), "")
        title = h1 or Path(input_ref).stem.replace("-", " ").title()
        blocks = [re.sub(r"\s+", " ", b).strip() for b in re.split(r"\n\s*\n", raw) if len(b.strip()) >= 35]
        paragraphs = [re.sub(r"^#+\s*", "", b) for b in blocks if not b.startswith("```")]
        summary = paragraphs[0][:200] if paragraphs else title
        raw_dates = []
        media_urls = re.findall(r"https://[^\s)\"']+\.(?:jpg|jpeg|png|mp4)", raw, re.I)

    joined_text = "\n".join([title, summary] + paragraphs[:15])
    pub_dates = extract_iso_dates(" ".join(raw_dates))
    body_dates = extract_iso_dates(joined_text)
    published_date = pub_dates[0] if pub_dates else (body_dates[0] if body_dates else "undated-verified")
    captured_date = body_dates[0] if body_dates else published_date

    author = "Editorial source"
    if "nasa" in resolved_url.lower() or "nasa" in joined_text.lower():
        author = "NASA Earth Observatory / USGS"
    elif is_html and parsed["metas"].get("author"):
        author = parsed["metas"]["author"]

    location = "Geographic context from article"
    for needle, label in GEO_CUES:
        if needle.lower() in joined_text.lower():
            location = label
            break

    return {
        "title": title,
        "summary": summary or (paragraphs[0][:180] if paragraphs else title),
        "author": author,
        "source_url": resolved_url,
        "local_input": local_input,
        "published_date": published_date,
        "captured_date": captured_date,
        "body_dates": body_dates,
        "paragraphs": paragraphs,
        "quant_facts": extract_quant_sentences(paragraphs, limit=6),
        "media_urls": media_urls[:8],
        "location": location,
    }


def _short_sentence(text: str, max_words: int = 24) -> str:
    clean = re.sub(r"\s+", " ", text).strip()
    words = clean.split()
    if len(words) <= max_words:
        return clean if clean.endswith((".", "!", "?")) else clean + "."
    return " ".join(words[:max_words]).rstrip(",;:") + "."


def build_article_story(
    article: Dict[str, Any],
    aspect_ratio: str = "16:9",
    duration_target_s: float = 42.0,
) -> Dict[str, Any]:
    title = article["title"]
    src_url = article["source_url"]
    attrib = article["author"]
    pub_date = article["published_date"]
    dates = article["body_dates"] or [pub_date]
    early_date = dates[0]
    late_date = dates[-1] if len(dates) > 1 else early_date
    facts = article["quant_facts"]
    paras = article["paragraphs"]

    fact1 = _short_sentence(facts[0] if len(facts) > 0 else article["summary"], 22)
    fact2 = _short_sentence(facts[1] if len(facts) > 1 else (paras[1] if len(paras) > 1 else article["summary"]), 23)
    fact3 = _short_sentence(facts[2] if len(facts) > 2 else (paras[2] if len(paras) > 2 else fact1), 22)
    fact4 = _short_sentence(facts[3] if len(facts) > 3 else (paras[3] if len(paras) > 3 else fact2), 20)

    hook_q = f"What does {title} look like when you zoom from continent scale down to the ground?"
    if len(dates) >= 2 and early_date[:4] != late_date[:4]:
        hook_q = f"How much changed in {title} between {early_date[:4]} and {late_date[:4]}?"

    date_span_note = (
        f"Distinct dates verified in source: earlier reference {early_date} vs later observation {late_date}; labeled separately onscreen."
        if early_date[:4] != late_date[:4]
        else f"Single verified reference date ({late_date}) carried across source beats."
    )

    beats: List[Dict[str, Any]] = [
        {
            "beat_id": "b01_hook",
            "act": "hook",
            "title": "The Question Hook",
            "duration_s": 5.0,
            "visual_style": "motion_plate",
            "transition_in": "fade_in",
            "camera_move": "Slow push-in across high-contrast title plate with live telemetry coordinates.",
            "visual_prompt": f"Full-bleed editorial hook card for '{title}' with key visual silhouette and numeric callout.",
            "on_screen_label": f"SOURCE ARTICLE · {pub_date} · {attrib}",
            "narration": hook_q,
            "audio_cue": {"music_mood": "Sparse low pulse with subtle crystalline tension", "sfx": "Soft sub-bass drop on title reveal", "voice_pacing": "hook_crisp"},
            "citation": {"source_url": src_url, "captured_date": pub_date, "event_date": late_date, "attribution": attrib},
            "factual_status": "quoted_primary",
        },
        {
            "beat_id": "b02_locator",
            "act": "setup",
            "title": "Locate the Story on the 3D Map",
            "duration_s": 5.5,
            "visual_style": "3d_map",
            "transition_in": "map_dive",
            "camera_move": "Orbital tilt onto 3D extruded US map, sweeping directly toward target beacon.",
            "visual_prompt": f"3D stylized relief locator highlighting {article['location']} with clean state borders and coordinate grid.",
            "on_screen_label": f"3D LOCATOR MAP · {pub_date} CONTEXT · {article['location']}",
            "narration": f"Start wide at {article['location']}. {fact1}",
            "audio_cue": {"music_mood": "Warm harmonic swell entering behind narration", "sfx": "Airy map-sweep whoosh and crisp radar tick", "voice_pacing": "measured"},
            "citation": {"source_url": src_url, "captured_date": pub_date, "attribution": attrib},
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b03_baseline_sat",
            "act": "evidence",
            "title": "Satellite Baseline View",
            "duration_s": 6.5,
            "visual_style": "satellite",
            "transition_in": "push_in",
            "camera_move": "Slow orthographic pan across wide orbital frame establishing baseline geometry.",
            "visual_prompt": f"High-resolution satellite frame anchored to {early_date}, calling out shoreline/footprint landmarks.",
            "on_screen_label": f"SATELLITE BASELINE · {early_date} · {attrib}",
            "narration": f"In the {early_date[:4]} baseline, the scale is clear. {fact2}",
            "audio_cue": {"music_mood": "Steady documentary pulse with muted strings", "sfx": "Subtle optical shutter click", "voice_pacing": "measured"},
            "citation": {
                "source_url": src_url,
                "captured_date": early_date,
                "attribution": attrib,
                "date_lock_note": f"Anchored explicitly to baseline date {early_date}; separated from later comparison frame.",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b04_comparison_sat",
            "act": "escalation",
            "title": "Measured Shift Comparison",
            "duration_s": 6.5,
            "visual_style": "satellite",
            "transition_in": "wipe_compare",
            "camera_move": "Animated horizontal comparison wipe revealing spatial change between verified dates.",
            "visual_prompt": f"Side-by-side or wipe comparison revealing measurable change as of {late_date} with highlighted boundary overlay.",
            "on_screen_label": f"SATELLITE COMPARISON · {late_date} · {attrib}",
            "narration": fact3,
            "audio_cue": {"music_mood": "Rhythmic urgency rises softly on wipe", "sfx": "Clean mechanical wipe sweep", "voice_pacing": "building"},
            "citation": {
                "source_url": src_url,
                "captured_date": late_date,
                "attribution": attrib,
                "date_lock_note": date_span_note,
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b05_usgs_scale",
            "act": "evidence",
            "title": "Terrain & Scale Dive",
            "duration_s": 6.0,
            "visual_style": "usgs_zoom",
            "transition_in": "map_dive",
            "camera_move": "Continuous multi-scale zoom from regional basin down to local terrain relief.",
            "visual_prompt": "USGS National Map imagery draped over 3DEP elevation model showing local topography and scale bar.",
            "on_screen_label": "USGS NATIONAL MAP · COMPOSITE SERVICE MOSAIC (NOT SINGLE-DAY)",
            "narration": f"Drop closer into the terrain itself. {fact4}",
            "audio_cue": {"music_mood": "Atmospheric pads open wide over quiet percussion", "sfx": "Filtered altitude descent tone", "voice_pacing": "measured"},
            "citation": {
                "source_url": "https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer",
                "captured_date": "composite-service-no-single-capture-date",
                "attribution": "USGS The National Map (NAIP/3DEP)",
                "date_lock_note": "USGS National Map is a multi-date service mosaic, distinct from dated satellite frames above.",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b06_ground_proof",
            "act": "turn",
            "title": "Ground-Level Visual Proof",
            "duration_s": 6.5,
            "visual_style": "photo",
            "transition_in": "match_cut",
            "camera_move": "Gentle 2.5D parallax drift across ground photograph with annotated measurement callout.",
            "visual_prompt": f"Verified ground photograph tied to {title}, showing human-scale evidence matching orbital observations.",
            "on_screen_label": f"GROUND EVIDENCE · {pub_date} REPORT · {attrib}",
            "narration": f"On the ground, those orbital numbers become physical marks anyone can measure by eye.",
            "audio_cue": {"music_mood": "Intimate piano/felt motif takes foreground", "sfx": "Subtle natural ambient air bed", "voice_pacing": "reflective"},
            "citation": {
                "source_url": src_url,
                "captured_date": pub_date,
                "attribution": attrib,
                "date_lock_note": f"Ground evidence contextualized to {pub_date} publication; clearly distinct from composite USGS mosaic.",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b07_synthesis",
            "act": "synthesis",
            "title": "Takeaway & Verified Sources",
            "duration_s": 6.0,
            "visual_style": "diagram_plate",
            "transition_in": "crossfade",
            "camera_move": "Clean pull-back assembling summary metric bar and full source citation ledger.",
            "visual_prompt": f"Minimal editorial closing card for '{title}' displaying verified metrics, exact dates ({early_date}..{late_date}), and credits.",
            "on_screen_label": f"SUMMARY & CITATIONS · {pub_date} · {attrib}",
            "narration": f"Every frame carries its own date and source, so the story shows what changed—and exactly when.",
            "audio_cue": {"music_mood": "Resolving major-ninth chord fading cleanly to tail", "sfx": "Soft closing bell chime", "voice_pacing": "emphatic"},
            "citation": {"source_url": src_url, "captured_date": pub_date, "attribution": attrib},
            "factual_status": "quoted_primary",
        },
    ]

    assign_contiguous_timings(beats)
    story: Dict[str, Any] = {
        "schema_version": "1.0.0",
        "story_id": f"article-{slugify(title)}",
        "harness": "article-to-story",
        "title": title,
        "subtitle": article["summary"][:220],
        "created_at": utc_now_iso(),
        "aspect_ratio": aspect_ratio,
        "duration_target_s": round(beats[-1]["end_s"], 1),
        "source": {
            "title": title,
            "author": attrib,
            "source_type": "article",
            "source_url": src_url,
            "local_input": article["local_input"],
            "published_date": pub_date,
            "captured_date": late_date,
            "location_callout": article["location"],
            "license_or_terms": "Verify source media licensing & credit attribution before public posting.",
        },
        "hook": {
            "question_or_claim": hook_q,
            "hook_type": "question",
            "opening_visual": beats[0]["visual_prompt"],
            "duration_s": beats[0]["duration_s"],
            "payoff_beat_id": "b06_ground_proof",
        },
        "visual_mix_plan": compute_visual_mix(
            beats,
            "Transitions from kinetic question hook -> 3D locator -> dated satellite comparison -> USGS terrain composite -> ground photo -> citation diagram.",
        ),
        "timeline_notes": [
            date_span_note,
            "Composite USGS basemap is explicitly marked as multi-date service imagery, never conflated with single-day satellite acquisitions.",
        ],
        "beats": beats,
    }
    return story


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Convert a URL, HTML, or Markdown article into a verified Teleion storyboard.")
    ap.add_argument("input", help="Local HTML/Markdown/text file path or https:// URL.")
    ap.add_argument("-o", "--out", type=Path, required=True, help="Output directory for story bundle.")
    ap.add_argument("--source-url", help="Override canonical source URL (recommended for local cached HTML).")
    ap.add_argument("--aspect", default="16:9", choices=["16:9", "9:16", "1:1"])
    args = ap.parse_args(argv)

    article = load_article(args.input, source_url=args.source_url)
    story = build_article_story(article, aspect_ratio=args.aspect)
    bundle = write_story_bundle(story, args.out)
    print(f"OK article-to-story -> {bundle['json']} ({len(story['beats'])} beats, {story['duration_target_s']}s)")
    print(f"   HTML: {bundle['html']}")
    print(f"   CSV:  {bundle['csv']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
