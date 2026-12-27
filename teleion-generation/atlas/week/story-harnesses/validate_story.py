#!/usr/bin/env python3
"""Strict schema and anti-date-conflation validator for Teleion story specs.

Runs on Python 3 stdlib (no third-party jsonschema dependency required).
Validates structural compliance with story_schema.json plus semantic invariants:
  1. Contiguous monotonic beat timings matching duration_target_s.
  2. Valid visual_style enum and visual_mix_plan consistency (>=2 distinct styles).
  3. Explicit citation.source_url and citation.captured_date on every beat.
  4. Anti-date-conflation guard:
     - Every beat's on_screen_label must surface its capture year/date or explicit composite caveat.
     - Whenever consecutive documentary/real-media beats span distinct capture years,
       the transitioning beat MUST carry a non-empty citation.date_lock_note.
  5. Hook payoff_beat_id must resolve to an actual beat_id.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Tuple

ALLOWED_HARNESSES = {
    "article-to-story",
    "book-chapter-to-story",
    "newspaper-to-story",
    "github-project-to-story",
    "map-to-ground",
}
ALLOWED_ASPECTS = {"16:9", "9:16", "1:1"}
ALLOWED_SOURCE_TYPES = {
    "article",
    "book_chapter",
    "newspaper",
    "github_project",
    "geofilm_dossier",
}
ALLOWED_HOOK_TYPES = {
    "question",
    "contrast",
    "mystery",
    "scale_shift",
    "artifact_reveal",
    "dateline_tension",
}
ALLOWED_ACTS = {"hook", "setup", "escalation", "evidence", "turn", "synthesis", "outro"}
ALLOWED_STYLES = {
    "3d_map",
    "usgs_zoom",
    "satellite",
    "photo",
    "b_roll",
    "motion_plate",
    "terminal_code_plate",
    "diagram_plate",
    "quote_plate",
    "archival_clip",
}
ALLOWED_TRANSITIONS = {
    "fade_in",
    "cut",
    "crossfade",
    "map_dive",
    "wipe_compare",
    "match_cut",
    "push_in",
}
ALLOWED_PACING = {"hook_crisp", "measured", "building", "reflective", "emphatic", "tacit"}
ALLOWED_FACTUAL = {"measured_fact", "quoted_primary", "illustrative_visual"}
REAL_MEDIA_STYLES = {"usgs_zoom", "satellite", "photo", "b_roll", "archival_clip"}

CAPTURED_DATE_RE = re.compile(
    r"^(?:"
    r"\d{4}-\d{2}-\d{2}(?:\.\.\d{4}-\d{2}-\d{2})?"
    r"|\d{4}-\d{2}(?:\.\.\d{4}-\d{2})?"
    r"|\d{4}(?:\.\.\d{4})?"
    r"|composite-service-no-single-capture-date"
    r"|undated-verified"
    r")$"
)
YEAR_RE = re.compile(r"\b(1[6-9]\d{2}|20\d{2})\b")
URL_RE = re.compile(r"^(?:https?://\S+|local://\S+|file://\S+)$")


def _extract_years(value: str) -> List[str]:
    return YEAR_RE.findall(value or "")


def validate_story(data: Dict[str, Any]) -> Tuple[bool, List[str], List[str]]:
    """Return (is_valid, errors, warnings)."""
    errors: List[str] = []
    warnings: List[str] = []

    if not isinstance(data, dict):
        return False, ["Root document must be a JSON object."], []

    required_top = [
        "schema_version",
        "story_id",
        "harness",
        "title",
        "subtitle",
        "created_at",
        "aspect_ratio",
        "duration_target_s",
        "source",
        "hook",
        "visual_mix_plan",
        "beats",
    ]
    for field in required_top:
        if field not in data:
            errors.append(f"Missing required top-level field: '{field}'")
    if errors:
        return False, errors, warnings

    if data["schema_version"] != "1.0.0":
        errors.append(f"Unsupported schema_version '{data['schema_version']}' (expected '1.0.0').")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,63}", str(data["story_id"])):
        errors.append(f"Invalid story_id '{data['story_id']}' (must be lowercase slug).")
    if data["harness"] not in ALLOWED_HARNESSES:
        errors.append(f"Invalid harness '{data['harness']}'.")
    if data["aspect_ratio"] not in ALLOWED_ASPECTS:
        errors.append(f"Invalid aspect_ratio '{data['aspect_ratio']}'.")
    dur_target = data["duration_target_s"]
    if not isinstance(dur_target, (int, float)) or not (10 <= dur_target <= 600):
        errors.append(f"duration_target_s must be 10..600, got {dur_target!r}.")

    # Source metadata checks
    src = data["source"]
    if not isinstance(src, dict):
        errors.append("'source' must be an object.")
    else:
        for f in ("title", "author", "source_type", "source_url", "published_date", "captured_date", "license_or_terms"):
            if not str(src.get(f, "")).strip():
                errors.append(f"source.{f} must be a non-empty string.")
        if src.get("source_type") not in ALLOWED_SOURCE_TYPES:
            errors.append(f"Invalid source.source_type '{src.get('source_type')}'.")
        if src.get("source_url") and not URL_RE.match(str(src["source_url"])):
            errors.append(f"source.source_url must start with https://, http://, local://, or file:// (got {src['source_url']!r}).")
        if src.get("captured_date") and not CAPTURED_DATE_RE.match(str(src["captured_date"])):
            errors.append(f"source.captured_date '{src['captured_date']}' must be ISO date/year/range or explicit caveat.")

    # Hook checks
    hook = data["hook"]
    if not isinstance(hook, dict):
        errors.append("'hook' must be an object.")
    else:
        for f in ("question_or_claim", "hook_type", "opening_visual", "duration_s", "payoff_beat_id"):
            if f not in hook or hook[f] in (None, ""):
                errors.append(f"Missing hook.{f}.")
        if hook.get("hook_type") not in ALLOWED_HOOK_TYPES:
            errors.append(f"Invalid hook.hook_type '{hook.get('hook_type')}'.")
        if not isinstance(hook.get("duration_s"), (int, float)) or not (2 <= hook["duration_s"] <= 12):
            errors.append(f"hook.duration_s must be between 2 and 12 seconds (got {hook.get('duration_s')!r}).")

    # Beats checks
    beats = data["beats"]
    if not isinstance(beats, list) or not (4 <= len(beats) <= 40):
        errors.append(f"'beats' must contain 4..40 items (got {len(beats) if isinstance(beats, list) else type(beats).__name__}).")
        return False, errors, warnings

    seen_ids = set()
    style_counts: Counter = Counter()
    prev_end = 0.0
    prev_media_years: List[str] = []
    prev_media_date: str = ""

    for idx, beat in enumerate(beats, start=1):
        prefix = f"beats[{idx - 1}]"
        if not isinstance(beat, dict):
            errors.append(f"{prefix} must be an object.")
            continue
        req_beat = [
            "beat_id",
            "index",
            "act",
            "title",
            "start_s",
            "end_s",
            "duration_s",
            "visual_style",
            "transition_in",
            "camera_move",
            "visual_prompt",
            "on_screen_label",
            "narration",
            "audio_cue",
            "citation",
            "factual_status",
        ]
        for rf in req_beat:
            if rf not in beat:
                errors.append(f"{prefix} missing required field '{rf}'.")
        if any(rf not in beat for rf in req_beat):
            continue

        bid = str(beat["beat_id"])
        if not re.fullmatch(r"b\d{2}(_[a-z0-9_]+)?", bid):
            errors.append(f"{prefix}.beat_id '{bid}' must match ^b[0-9]{{2}}(_[a-z0-9_]+)?$.")
        if bid in seen_ids:
            errors.append(f"Duplicate beat_id '{bid}'.")
        seen_ids.add(bid)

        if beat["index"] != idx:
            errors.append(f"{prefix}.index is {beat['index']} but expected {idx}.")
        if beat["act"] not in ALLOWED_ACTS:
            errors.append(f"{prefix}.act '{beat['act']}' invalid.")
        if beat["visual_style"] not in ALLOWED_STYLES:
            errors.append(f"{prefix}.visual_style '{beat['visual_style']}' invalid.")
        else:
            style_counts[beat["visual_style"]] += 1
        if beat["transition_in"] not in ALLOWED_TRANSITIONS:
            errors.append(f"{prefix}.transition_in '{beat['transition_in']}' invalid.")
        if beat["factual_status"] not in ALLOWED_FACTUAL:
            errors.append(f"{prefix}.factual_status '{beat['factual_status']}' invalid.")

        # Timing checks
        s, e, d = beat["start_s"], beat["end_s"], beat["duration_s"]
        if not all(isinstance(v, (int, float)) for v in (s, e, d)):
            errors.append(f"{prefix} start_s/end_s/duration_s must be numeric.")
        else:
            if abs(s - prev_end) > 0.05:
                errors.append(f"{prefix} non-contiguous timing: start_s={s} != previous end_s={prev_end}.")
            if e <= s:
                errors.append(f"{prefix} end_s ({e}) must be > start_s ({s}).")
            if abs((e - s) - d) > 0.05:
                errors.append(f"{prefix} duration_s ({d}) != end_s - start_s ({round(e - s, 3)}).")
            prev_end = float(e)

        # Audio cue checks
        ac = beat["audio_cue"]
        if not isinstance(ac, dict):
            errors.append(f"{prefix}.audio_cue must be an object.")
        else:
            for af in ("music_mood", "sfx", "voice_pacing"):
                if not str(ac.get(af, "")).strip():
                    errors.append(f"{prefix}.audio_cue.{af} must be non-empty.")
            if ac.get("voice_pacing") not in ALLOWED_PACING:
                errors.append(f"{prefix}.audio_cue.voice_pacing '{ac.get('voice_pacing')}' invalid.")

        # Citation & anti-date-conflation checks
        cit = beat["citation"]
        label = str(beat["on_screen_label"]).strip()
        if len(label) < 6:
            errors.append(f"{prefix}.on_screen_label too short (must display source/date context).")
        if not isinstance(cit, dict):
            errors.append(f"{prefix}.citation must be an object.")
        else:
            s_url = str(cit.get("source_url", "")).strip()
            c_date = str(cit.get("captured_date", "")).strip()
            attrib = str(cit.get("attribution", "")).strip()
            d_note = str(cit.get("date_lock_note", "")).strip()

            if not s_url or not URL_RE.match(s_url):
                errors.append(f"{prefix}.citation.source_url invalid or missing: {s_url!r}.")
            if not c_date or not CAPTURED_DATE_RE.match(c_date):
                errors.append(f"{prefix}.citation.captured_date invalid: {c_date!r}.")
            if len(attrib) < 3:
                errors.append(f"{prefix}.citation.attribution must be at least 3 chars.")

            # Anti-date-conflation: label must reflect capture year or composite caveat
            years = _extract_years(c_date)
            if c_date == "composite-service-no-single-capture-date":
                if not any(tok in label.lower() for tok in ("composite", "mosaic", "service", "multi-date")):
                    errors.append(
                        f"{prefix}.on_screen_label must state 'composite'/'mosaic'/'service' for composite imagery (got {label!r})."
                    )
            elif c_date == "undated-verified":
                if "undated" not in label.lower() and "archive" not in label.lower() and "source" not in label.lower():
                    warnings.append(f"{prefix}.on_screen_label should note undated/archival provenance.")
            elif years:
                if not any(y in label for y in years):
                    errors.append(
                        f"{prefix}.on_screen_label ({label!r}) must include capture year {years} from citation.captured_date ({c_date}) to prevent date conflation."
                    )

            # Consecutive real-media year-jump guard
            if beat["visual_style"] in REAL_MEDIA_STYLES:
                if prev_media_date and prev_media_date != c_date:
                    prev_set = set(prev_media_years)
                    curr_set = set(years)
                    if (prev_set and curr_set and prev_set != curr_set) or (
                        "composite" in prev_media_date and curr_set
                    ) or ("composite" in c_date and prev_set):
                        if len(d_note) < 12:
                            errors.append(
                                f"{prefix} jumps capture date ({prev_media_date} -> {c_date}) without a citation.date_lock_note preventing conflation."
                            )
                prev_media_date = c_date
                prev_media_years = years

        # Check narration pacing warning
        words = len(str(beat["narration"]).split())
        if beat["duration_s"] > 0 and words / float(beat["duration_s"]) > 4.2:
            warnings.append(
                f"{prefix} narration is dense ({words} words in {beat['duration_s']}s = {words / beat['duration_s']:.1f} w/s)."
            )

    # Hook payoff exists
    if isinstance(hook, dict) and hook.get("payoff_beat_id") not in seen_ids:
        errors.append(f"hook.payoff_beat_id '{hook.get('payoff_beat_id')}' not found in beats.")

    # Duration close to target
    if isinstance(dur_target, (int, float)) and abs(prev_end - dur_target) > max(4.0, dur_target * 0.25):
        warnings.append(f"Total beat duration ({prev_end:.1f}s) diverges from duration_target_s ({dur_target}s).")

    # Visual mix plan matches actual beats
    vmp = data["visual_mix_plan"]
    if not isinstance(vmp, dict):
        errors.append("'visual_mix_plan' must be an object.")
    else:
        if vmp.get("distinct_styles") != len(style_counts):
            errors.append(
                f"visual_mix_plan.distinct_styles ({vmp.get('distinct_styles')}) != actual distinct styles ({len(style_counts)})."
            )
        if len(style_counts) < 2:
            errors.append(f"Story must use >=2 distinct visual styles (found {len(style_counts)}: {dict(style_counts)}).")
        if dict(vmp.get("counts_by_style", {})) != dict(style_counts):
            errors.append(
                f"visual_mix_plan.counts_by_style ({vmp.get('counts_by_style')}) != actual beat style counts ({dict(style_counts)})."
            )

    return len(errors) == 0, errors, warnings


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate one or more Teleion story.json specs.")
    parser.add_argument("files", nargs="+", type=Path, help="Path(s) to story JSON files.")
    parser.add_argument("--strict-warnings", action="store_true", help="Fail if warnings are emitted.")
    args = parser.parse_args(argv)

    failed = 0
    for path in args.files:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"FAIL {path}: could not parse JSON ({exc})")
            failed += 1
            continue
        ok, errors, warnings = validate_story(payload)
        if ok and (not args.strict_warnings or not warnings):
            total_s = payload["beats"][-1]["end_s"]
            styles = len(payload["visual_mix_plan"]["counts_by_style"])
            print(
                f"PASS {path}: {len(payload['beats'])} beats, {total_s:.1f}s, "
                f"{styles} visual styles ({payload['harness']})"
            )
            for w in warnings:
                print(f"  WARN: {w}")
        else:
            failed += 1
            print(f"FAIL {path}: {len(errors)} error(s), {len(warnings)} warning(s)")
            for err in errors:
                print(f"  ERROR: {err}")
            for w in warnings:
                print(f"  WARN: {w}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
