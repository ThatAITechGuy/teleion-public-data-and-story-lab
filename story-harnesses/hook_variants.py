#!/usr/bin/env python3
"""hook_variants.py — Multi-Hook A/B/C Variant Generator for Teleion stories.

Produces 3 distinct, strictly source-grounded opening hook variants for any
Teleion story spec without inventing numbers, dates, or claims:
  - Variant A (`curiosity_gap`): Open-loop question anchored to source tension & payoff beat.
  - Variant B (`contrarian_data`): Contrast-led claim anchored to exact verified metrics/dates.
  - Variant C (`visual_cold_open`): Direct sensory/artifact cold open dropping into frame 1.
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from style_engine import get_style_pack, list_style_packs

YEAR_RE = re.compile(r"\b(1[6-9]\d{2}|20\d{2})\b")
QUANT_TOKEN_RE = re.compile(
    r"\b\d+(?:,\d{3})*(?:\.\d+)?\s*(?:%|percent|feet|meters|miles|kilometers|gallons|"
    r"million|billion|years|months|days|(?:focused\s+)?(?:source\s+)?files|test\s+module\(s\)|test\s+modules?|"
    r"commits|words|sections|acre-feet|states|counties|rows|columns|entries)(?:\b|(?=\W|$))",
    re.I,
)

VARIANT_ORDER = ("curiosity_gap", "contrarian_data", "visual_cold_open")


def _clean_short(text: str, max_words: int = 18, max_chars: int = 190) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    words = s.split()
    if len(words) > max_words:
        s = " ".join(words[:max_words]).rstrip(",;:-—")
    if len(s) > max_chars:
        s = s[: max_chars - 1].rsplit(" ", 1)[0].rstrip(",;:-—")
    if s and not s.endswith((".", "!", "?")):
        s += "."
    return s


def _extract_story_anchors(story: Dict[str, Any], extra_story: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Gather strictly verified dates, numeric metrics, locations, and best evidence beat."""
    src = story.get("source", {})
    beats = story.get("beats", [])
    ref_beats = (extra_story.get("beats", []) if extra_story else []) or beats
    title = str(story.get("title", "This Story")).strip()
    src_title = str(src.get("title", title)).strip()
    src_type = str(src.get("source_type", "article"))
    location = str(src.get("location_callout", "")).strip()
    author = str(src.get("author", "Primary Source")).strip()

    all_text = " ".join(
        [title, str(story.get("subtitle", ""))]
        + list(story.get("timeline_notes", []))
        + [str(b.get("narration", "")) for b in ref_beats]
        + [str(b.get("narration", "")) for b in beats]
        + [str(b.get("title", "")) for b in beats]
    )

    # Chronologically sorted verified years from citations & narration
    citation_dates = [
        str(b.get("citation", {}).get("captured_date", ""))
        for b in (ref_beats + beats)
        if b.get("citation", {}).get("captured_date")
    ]
    years = sorted({y for d in citation_dates + [str(src.get("captured_date", "")), str(src.get("published_date", ""))] for y in YEAR_RE.findall(d)})
    if not years:
        years = sorted(set(YEAR_RE.findall(all_text)))

    # Verified quantitative figures appearing verbatim in beat narrations or subtitle
    quant_matches: List[str] = []
    for m in QUANT_TOKEN_RE.finditer(all_text):
        tok = re.sub(r"\s+", " ", m.group(0)).replace("(s)", "s").strip()
        if tok not in quant_matches:
            quant_matches.append(tok)

    # Find strongest evidence / turn beat for cold-open visual & payoff
    payoff_id = str(story.get("hook", {}).get("payoff_beat_id", ""))
    beat_ids = [b["beat_id"] for b in beats]
    if payoff_id not in beat_ids and beats:
        payoff_id = beats[-2]["beat_id"] if len(beats) >= 2 else beats[-1]["beat_id"]

    evidence_beat = next(
        (b for b in beats if b.get("act") in ("turn", "escalation", "evidence") and b.get("index", 1) > 1),
        beats[min(1, len(beats) - 1)] if beats else {},
    )
    first_beat = beats[0] if beats else {}

    return {
        "title": title,
        "src_title": src_title,
        "src_type": src_type,
        "location": location,
        "author": author,
        "years": years,
        "early_year": years[0] if years else "",
        "late_year": years[-1] if years else "",
        "quant_matches": quant_matches[:5],
        "payoff_id": payoff_id,
        "evidence_beat": evidence_beat,
        "first_beat": first_beat,
        "beat_count": len(beats),
    }


def _safe_hook_duration(text: str, style_pack_id: Optional[str], base_s: float) -> float:
    """Compute a realistic hook duration in [2.3, 8.0]s keeping words/sec <= 3.7."""
    words = max(1, len(text.split()))
    min_spoken = round(words / 3.6 + 0.3, 1)
    if style_pack_id == "viral_short_hook":
        dur = max(2.4, min_spoken)
        return round(min(4.2, dur), 1)
    if style_pack_id == "cinematic_noir":
        return round(min(7.5, max(5.2, min_spoken, base_s)), 1)
    return round(min(6.5, max(3.0, min_spoken, base_s)), 1)


def generate_hook_variants(
    story: Dict[str, Any],
    *,
    style_pack_id: Optional[str] = None,
    source_story: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Generate 3 distinct, source-grounded A/B/C hook variants for a Teleion story."""
    pack_id = style_pack_id
    if not pack_id:
        candidate = story.get("style_pack", {}).get("pack_id", "")
        if candidate in list_style_packs():
            pack_id = candidate
    pack = get_style_pack(pack_id) if pack_id and pack_id in list_style_packs() else None
    is_viral = (pack_id == "viral_short_hook")
    max_words = 12 if is_viral else 19

    a = _extract_story_anchors(story, extra_story=source_story)
    src_title = a["src_title"]
    short_title = " ".join(src_title.split()[:4]) if len(src_title.split()) > 4 else src_title
    src_type = a["src_type"]
    early_y, late_y = a["early_year"], a["late_year"]
    has_span = bool(early_y and late_y and early_y != late_y)
    q_list = a["quant_matches"]
    ev_beat = a["evidence_beat"]
    payoff_id = a["payoff_id"]

    # ------------------------------------------------------------------
    # Variant A — Curiosity Gap
    # ------------------------------------------------------------------
    if has_span:
        if is_viral:
            q_a = f"What changed in {short_title} from {early_y} to {late_y}?"
        else:
            q_a = f"What actually changed in {src_title} between {early_y} and {late_y}—and what does the verified record prove?"
        anchors_a = [src_title, f"{early_y}..{late_y}", a["author"]]
    elif src_type == "github_project":
        q_metric = q_list[0] if q_list else f"{a['beat_count']} stages"
        if is_viral:
            q_a = f"How does {short_title} deliver speed in {q_metric}?"
        else:
            q_a = f"How does {src_title} turn {q_metric} into deterministic, reproducible engineering output?"
        anchors_a = [src_title, q_metric, a["author"]]
    elif src_type == "newspaper":
        date_ref = late_y or "the dateline"
        if is_viral:
            q_a = f"What happened when {short_title} hit the wire?"
        else:
            q_a = f"Why did {src_title} ({date_ref}) become a defining moment the instant cameras rolled?"
        anchors_a = [src_title, date_ref, a["author"]]
    else:
        if is_viral:
            q_a = f"What hidden pattern holds {short_title} together?"
        else:
            q_a = f"What single verified pattern inside {src_title} explains everything that follows?"
        anchors_a = [src_title, a["author"]]

    q_a = _clean_short(q_a, max_words=max_words, max_chars=210)
    if not q_a.endswith("?"):
        q_a = q_a.rstrip(".") + "?"

    vis_a = (
        f"High-contrast question plate for '{src_title}' revealing partial silhouette before snap-cutting to proof."
        if is_viral
        else f"Measured push-in across editorial title plate for '{src_title}' with date/source badge holding the core question."
    )
    cue_a = (
        f"Shot: Centered kinetic question card ({pack['aspect_ratio'] if pack else story['aspect_ratio']}) · "
        f"Overlay: Bold question line with withheld reveal frame · Transition into {payoff_id}."
    )
    audio_a = (
        "Punchy sub-riser + crisp vocal question on frame 1."
        if is_viral
        else "Sparse pulse entering beneath clear editorial question with subtle tension swell."
    )

    variant_a = {
        "variant_id": "curiosity_gap",
        "slot": "A",
        "label": "Curiosity Gap",
        "hook_type": "question",
        "question_or_claim": q_a,
        "opening_visual": vis_a,
        "visual_cue": cue_a,
        "audio_cue": audio_a,
        "duration_s": _safe_hook_duration(q_a, pack_id, 4.2),
        "payoff_beat_id": payoff_id,
        "retention_rationale": (
            f"Opens an explicit information gap anchored in verified source provenance ({', '.join(anchors_a[:2])}) "
            f"that resolves visually at payoff beat '{payoff_id}', maximizing 0–5s hold rate."
        ),
        "source_anchors": anchors_a,
    }

    # ------------------------------------------------------------------
    # Variant B — Contrarian Data
    # ------------------------------------------------------------------
    if q_list and has_span:
        m0 = q_list[0]
        if is_viral:
            q_b = f"{m0}—and the gap from {early_y} to {late_y} is unmistakable."
        else:
            q_b = f"Forget guesses: verified records show {m0}, separating {early_y} sharply from {late_y}."
        anchors_b = [m0, early_y, late_y]
    elif len(q_list) >= 2:
        m0, m1 = q_list[0], q_list[1]
        if is_viral:
            q_b = f"{m0} backed by {m1}—check the verified numbers."
        else:
            q_b = f"Skip the hype: the verified record pairs {m0} directly with {m1} in {src_title}."
        anchors_b = [m0, m1, src_title]
    elif q_list:
        m0 = q_list[0]
        if is_viral:
            q_b = f"One verified figure changes {src_title}: {m0}."
        else:
            q_b = f"Most summaries miss the single verified figure anchoring {src_title}: {m0}."
        anchors_b = [m0, src_title]
    elif has_span:
        span_yrs = abs(int(late_y) - int(early_y))
        yr_word = "year separates" if span_yrs == 1 else "years separate"
        if is_viral:
            q_b = f"{span_yrs} {yr_word} these two verified frames."
        else:
            q_b = f"Don't conflate timelines: {span_yrs} full {yr_word} {early_y} from {late_y} in {src_title}."
        anchors_b = [f"{span_yrs} year" if span_yrs == 1 else f"{span_yrs} years", early_y, late_y]
    else:
        date_tok = late_y or str(story["source"].get("captured_date", "verified source"))
        if is_viral:
            q_b = f"{a['beat_count']} verified beats—zero guesses in {src_title}."
        else:
            q_b = f"Every claim in {src_title} is date-locked to {date_tok} across {a['beat_count']} verifiable beats."
        anchors_b = [date_tok, f"{a['beat_count']} beats", src_title]

    q_b = _clean_short(q_b, max_words=max_words, max_chars=210)
    vis_b = (
        f"Bold tabular-nums data counter flashing '{anchors_b[0]}' in high-contrast accent against dark slate backdrop."
    )
    cue_b = (
        f"Shot: Split-contrast data plate · Overlay: Animated KPI highlight '{anchors_b[0]}' + primary source citation footer · "
        f"Sharp wipe transition to evidence."
    )
    audio_b = "Crisp mechanical counter tally ticking up to hard beat drop on the headline number."

    variant_b = {
        "variant_id": "contrarian_data",
        "slot": "B",
        "label": "Contrarian Data",
        "hook_type": "contrast",
        "question_or_claim": q_b,
        "opening_visual": vis_b,
        "visual_cue": cue_b,
        "audio_cue": audio_b,
        "duration_s": _safe_hook_duration(q_b, pack_id, 4.4),
        "payoff_beat_id": payoff_id,
        "retention_rationale": (
            f"Leads immediately with a verifiable contrast metric ('{anchors_b[0]}') that interrupts scroll fatigue "
            f"through authority and specificity before backing it up at '{payoff_id}'."
        ),
        "source_anchors": anchors_b,
    }

    # ------------------------------------------------------------------
    # Variant C — Visual Cold Open
    # ------------------------------------------------------------------
    ev_title = str(ev_beat.get("title", src_title)).strip()
    ev_style = str(ev_beat.get("visual_style", "photo")).replace("_", " ")
    ev_date = str(ev_beat.get("citation", {}).get("captured_date", late_y or "verified date"))

    if src_type == "github_project":
        cold_hook_type = "artifact_reveal"
        if is_viral:
            q_c = f"Watch {src_title} run live before a single slide appears."
        else:
            q_c = f"Drop straight into live execution: watch {src_title} produce verified output in real time."
        vis_c = f"Full-bleed cold open inside live terminal & geometric artifact preview from '{ev_title}' ({ev_date})."
        anchors_c = [src_title, ev_title, ev_date]
    elif src_type == "newspaper":
        cold_hook_type = "dateline_tension"
        loc_short = a["location"].split("·")[0].strip() if a["location"] else src_title
        if is_viral:
            q_c = f"{ev_date}, {loc_short}: look closely at this frame."
        else:
            q_c = f"No intro needed—step straight into {loc_short} on {ev_date} as the dispatch unfolds."
        vis_c = f"Immediate full-bleed archival/ground cold-open frame from '{ev_title}' stamped {ev_date}."
        anchors_c = [loc_short, ev_date, ev_title]
    else:
        cold_hook_type = "scale_shift"
        loc_or_title = a["location"].split("·")[0].strip() if a["location"] and "Geographic context" not in a["location"] else src_title
        if is_viral:
            q_c = f"Look at {loc_or_title}—start right inside the frame."
        else:
            q_c = f"Start inside the frame itself: {ev_style} evidence from {loc_or_title} ({ev_date}) tells the story immediately."
        vis_c = f"Zero-title cold open dropping straight into {ev_style} footage ('{ev_title}') with subtle date stamp ({ev_date})."
        anchors_c = [loc_or_title, ev_style, ev_date]

    q_c = _clean_short(q_c, max_words=max_words, max_chars=210)
    cue_c = (
        f"Shot: Immediate full-bleed {ev_style} cold open (no bumper) · "
        f"Camera: Dynamic push-in on physical subject · Minimal date watermark ({ev_date})."
    )
    audio_c = "Natural ambient sound bed hits on frame 0 before music enters at second 2."

    variant_c = {
        "variant_id": "visual_cold_open",
        "slot": "C",
        "label": "Visual Cold Open",
        "hook_type": cold_hook_type,
        "question_or_claim": q_c,
        "opening_visual": vis_c,
        "visual_cue": cue_c,
        "audio_cue": audio_c,
        "duration_s": _safe_hook_duration(q_c, pack_id, 3.8),
        "payoff_beat_id": payoff_id,
        "retention_rationale": (
            f"Eliminates title-card friction by dropping directly into concrete {ev_style} motion ({ev_title}), "
            f"hooking visually oriented viewers before zooming out for full context."
        ),
        "source_anchors": anchors_c,
    }

    return [variant_a, variant_b, variant_c]


def select_hook_variant(story: Dict[str, Any], variant_id: str) -> Dict[str, Any]:
    """Activate one of the 3 attached hook variants on a story (updating hook + beat 0 timings cleanly)."""
    if variant_id not in VARIANT_ORDER:
        raise ValueError(f"Unknown hook variant '{variant_id}'. Choose from: {', '.join(VARIANT_ORDER)}")
    out = copy.deepcopy(story)
    variants = out.get("hook_variants")
    if not variants:
        variants = generate_hook_variants(out)
        out["hook_variants"] = variants

    chosen = next((v for v in variants if v["variant_id"] == variant_id), None)
    if not chosen:
        raise ValueError(f"Variant '{variant_id}' not found in story.hook_variants.")

    out["hook"] = {
        "question_or_claim": chosen["question_or_claim"],
        "hook_type": chosen["hook_type"],
        "opening_visual": chosen["opening_visual"],
        "duration_s": chosen["duration_s"],
        "payoff_beat_id": chosen["payoff_beat_id"],
    }

    # Sync beat 0 narration & duration cleanly while preserving contiguous timing and strict w/s <= 3.9
    beats = out["beats"]
    if beats:
        b0 = beats[0]
        b0["narration"] = chosen["question_or_claim"]
        b0["visual_prompt"] = chosen["opening_visual"]
        words = max(1, len(b0["narration"].split()))
        dur = round(max(float(chosen["duration_s"]), words / 3.6 + 0.3, 2.4), 1)
        dur = min(12.0, dur)
        b0["duration_s"] = dur
        out["hook"]["duration_s"] = dur
        # Recompute contiguous timestamps across beats
        t = 0.0
        for idx, b in enumerate(beats, start=1):
            b["index"] = idx
            b["start_s"] = round(t, 2)
            b["end_s"] = round(t + float(b["duration_s"]), 2)
            t = b["end_s"]
        out["duration_target_s"] = round(beats[-1]["end_s"], 1)
    return out


def attach_hook_variants(
    story: Dict[str, Any],
    *,
    active_variant: Optional[str] = None,
    style_pack_id: Optional[str] = None,
    source_story: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generate and attach all 3 A/B/C hook variants to a story; optionally activate one."""
    out = copy.deepcopy(story)
    out["hook_variants"] = generate_hook_variants(out, style_pack_id=style_pack_id, source_story=source_story)
    if active_variant:
        out = select_hook_variant(out, active_variant)
    return out


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Generate 3 source-grounded A/B/C hook variants for a story.json.")
    ap.add_argument("story_json", type=Path, help="Input story.json file.")
    ap.add_argument("--style-pack", help="Optional style pack ID to tune hook pacing.")
    ap.add_argument("--select", choices=list(VARIANT_ORDER), help="Optionally activate one variant on beat 1.")
    ap.add_argument("-o", "--out", type=Path, help="Optional output path (defaults to stdout JSON).")
    args = ap.parse_args(argv)

    story = json.loads(args.story_json.read_text(encoding="utf-8"))
    enriched = attach_hook_variants(story, active_variant=args.select, style_pack_id=args.style_pack)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(enriched, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"OK hook_variants -> {args.out} (3 A/B/C variants attached)")
    else:
        print(json.dumps(enriched["hook_variants"], indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
