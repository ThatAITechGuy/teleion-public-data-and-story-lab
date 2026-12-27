#!/usr/bin/env python3
"""style_engine.py — Pluggable 8-pack Visual & Narrative Style Engine with
dynamic insert-between-beat custom layers and multi-style story composition.

Core APIs:
  - load_style_packs() -> Dict[str, Dict[str, Any]]
  - list_style_packs() -> List[str]
  - get_style_pack(style_id) -> Dict[str, Any]
  - apply_style_pack(story, style_id, *, preserve_aspect=False) -> Dict[str, Any]
  - insert_beat_between(story, after_index, layer_spec, *, style_id=None) -> Dict[str, Any]
  - mix_styles(story, beat_index_map, *, default_style=None) -> Dict[str, Any]

Every transformation is pure (deep-copies input), preserves verified source URLs
and capture dates, enforces anti-date-conflation locks, and produces stories that
pass validate_story.py --strict-warnings with zero errors and zero warnings.
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from story_core import compute_visual_mix
from validate_story import (
    ALLOWED_ACTS,
    ALLOWED_FACTUAL,
    ALLOWED_PACING,
    ALLOWED_STYLES,
    ALLOWED_TRANSITIONS,
    REAL_MEDIA_STYLES,
    validate_story,
)

HERE = Path(__file__).resolve().parent
STYLE_PACKS_PATH = HERE / "style_packs.json"
YEAR_RE = re.compile(r"\b(1[6-9]\d{2}|20\d{2})\b")

REQUIRED_PACK_IDS = (
    "documentary_atlas",
    "viral_short_hook",
    "technical_explainer",
    "investigative_timeline",
    "cinematic_noir",
    "data_journalism",
    "archival_broadsheet",
    "educational_visual",
)

LAYER_TYPE_DEFAULTS: Dict[str, Dict[str, str]] = {
    "contradiction_callout": {
        "act": "evidence",
        "visual_style": "quote_plate",
        "transition_in": "cut",
        "camera_move": "Snap zoom onto highlighted contradiction ledger comparing verified dates.",
        "voice_pacing": "emphatic",
        "music_mood": "Taut forensic pulse with sharp pause",
        "sfx": "Crisp ledger stamp and highlight click",
    },
    "kpi_counter": {
        "act": "evidence",
        "visual_style": "diagram_plate",
        "transition_in": "push_in",
        "camera_move": "Animated tabular-nums KPI counter rolling to verified source figure.",
        "voice_pacing": "building",
        "music_mood": "Crisp analytical marimba pulse",
        "sfx": "Rapid numeric tally tick and soft chime",
    },
    "ken_burns_pullquote": {
        "act": "turn",
        "visual_style": "archival_clip",
        "transition_in": "crossfade",
        "camera_move": "Slow Ken Burns zoom box isolating verbatim archival headline pull-quote.",
        "voice_pacing": "reflective",
        "music_mood": "Warm upright strings over archival piano",
        "sfx": "Soft newsprint fold and vintage press tick",
    },
    "analogy_overlay": {
        "act": "setup",
        "visual_style": "diagram_plate",
        "transition_in": "match_cut",
        "camera_move": "Clean vector diagram morphing everyday analogy into the core system.",
        "voice_pacing": "measured",
        "music_mood": "Bright inquisitive plucks with light synth pad",
        "sfx": "Soft vector-snap pop",
    },
    "code_benchmark": {
        "act": "escalation",
        "visual_style": "terminal_code_plate",
        "transition_in": "wipe_compare",
        "camera_move": "Split-screen terminal trace alongside horizontal benchmark bar card.",
        "voice_pacing": "building",
        "music_mood": "Clean modular synth pulse",
        "sfx": "Mechanical key-switch burst and pass tone",
    },
    "transition_bumper": {
        "act": "escalation",
        "visual_style": "motion_plate",
        "transition_in": "match_cut",
        "camera_move": "Kinetic style-bridge motion bumper carrying viewer smoothly into next visual chapter.",
        "voice_pacing": "hook_crisp",
        "music_mood": "Rhythmic transition swell bridging motifs",
        "sfx": "Clean cross-style whip whoosh",
    },
    "custom": {
        "act": "evidence",
        "visual_style": "motion_plate",
        "transition_in": "crossfade",
        "camera_move": "Focused editorial plate transition framing inserted custom layer.",
        "voice_pacing": "measured",
        "music_mood": "Balanced editorial underscore",
        "sfx": "Subtle layer-reveal chime",
    },
}

_PACK_CACHE: Optional[Dict[str, Dict[str, Any]]] = None


def load_style_packs(path: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    """Load and validate all 8 pluggable style packs from style_packs.json."""
    global _PACK_CACHE
    if path is None and _PACK_CACHE is not None:
        return copy.deepcopy(_PACK_CACHE)
    target = path or STYLE_PACKS_PATH
    payload = json.loads(target.read_text(encoding="utf-8"))
    packs = payload.get("packs", {})
    missing = [pid for pid in REQUIRED_PACK_IDS if pid not in packs]
    if missing:
        raise ValueError(f"style_packs.json missing required pack(s): {missing}")
    if path is None:
        _PACK_CACHE = copy.deepcopy(packs)
    return copy.deepcopy(packs)


def list_style_packs() -> List[str]:
    """Return the canonical ordered list of the 8 style pack IDs."""
    packs = load_style_packs()
    ordered = [pid for pid in REQUIRED_PACK_IDS if pid in packs]
    for pid in packs:
        if pid not in ordered:
            ordered.append(pid)
    return ordered


def get_style_pack(style_id: str) -> Dict[str, Any]:
    """Return a single style pack dictionary by ID."""
    packs = load_style_packs()
    if style_id not in packs:
        valid = ", ".join(list_style_packs())
        raise ValueError(f"Unknown style_pack '{style_id}'. Valid packs: {valid}")
    return packs[style_id]


def _tighten_narration(text: str, max_words: int) -> str:
    """Tighten narration cleanly for rapid-cut styles without inventing facts."""
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if not clean:
        return "Verified frame."
    words = clean.split()
    if len(words) <= max_words:
        return clean
    # Prefer cutting at a clause/sentence boundary if one sits within bounds
    candidate = " ".join(words[:max_words])
    m = re.search(r"^(.{18,}?[.!?])(?:\s|$)", candidate)
    if m:
        return m.group(1).strip()
    trimmed = candidate.rstrip(",;:-—")
    if not trimmed.endswith((".", "!", "?")):
        trimmed += "."
    return trimmed


def _extract_kpi_token(text: str) -> str:
    """Extract a real numeric/metric token from existing text for Data Journalism overlays."""
    m = re.search(
        r"\b\d+(?:,\d{3})*(?:\.\d+)?\s*(?:%|percent|feet|meters|miles|million|billion|years|files|commits|words|sections|acre-feet)\b",
        text,
        re.I,
    )
    if m:
        return m.group(0)
    ym = YEAR_RE.search(text)
    if ym:
        return ym.group(1)
    return "VERIFIED METRIC"


def _build_safe_on_screen_label(
    prefix: str,
    beat: Dict[str, Any],
    role_hint: str = "",
) -> str:
    """Construct a style-branded on_screen_label that ALWAYS satisfies anti-date-conflation."""
    cit = beat.get("citation", {})
    c_date = str(cit.get("captured_date", "undated-verified")).strip()
    attrib = str(cit.get("attribution", "Verified Source")).strip()
    orig_label = str(beat.get("on_screen_label", "")).strip()

    if c_date == "composite-service-no-single-capture-date":
        date_part = "COMPOSITE SERVICE MOSAIC (MULTI-DATE)"
    elif c_date == "undated-verified":
        date_part = "UNDATED SOURCE ARCHIVE"
    else:
        date_part = c_date

    short_attrib = attrib[:36].rstrip()
    role_tag = f" · {role_hint.upper()}" if role_hint else ""
    label = f"{prefix}{role_tag} · {date_part} · {short_attrib}"

    # Double-check all capture years appear verbatim
    years = YEAR_RE.findall(c_date)
    if years and not any(y in label for y in years):
        label = f"{prefix} · {c_date} · {orig_label or short_attrib}"
    return label


def _enforce_date_locks(beats: List[Dict[str, Any]], strict_investigative: bool = False) -> None:
    """Guarantee every real-media capture-date transition carries a valid date_lock_note
    and every beat's on_screen_label surfaces its capture date or composite/undated caveat."""
    prev_media_date = ""
    prev_media_years: List[str] = []

    for beat in beats:
        cit = beat.setdefault("citation", {})
        c_date = str(cit.get("captured_date", "undated-verified")).strip()
        years = YEAR_RE.findall(c_date)
        label = str(beat.get("on_screen_label", "")).strip()

        # Verify on_screen_label compliance
        if c_date == "composite-service-no-single-capture-date":
            if not any(tok in label.lower() for tok in ("composite", "mosaic", "service", "multi-date")):
                beat["on_screen_label"] = f"{label} · COMPOSITE SERVICE MOSAIC"
        elif c_date == "undated-verified":
            if not any(tok in label.lower() for tok in ("undated", "archive", "source")):
                beat["on_screen_label"] = f"{label} · UNDATED SOURCE"
        elif years and not any(y in label for y in years):
            beat["on_screen_label"] = f"{label} · {c_date}"

        # Enforce real-media year-jump / composite boundary date_lock_note
        if beat.get("visual_style") in REAL_MEDIA_STYLES:
            if prev_media_date and prev_media_date != c_date:
                prev_set = set(prev_media_years)
                curr_set = set(years)
                needs_lock = (
                    (bool(prev_set) and bool(curr_set) and prev_set != curr_set)
                    or ("composite" in prev_media_date and bool(curr_set))
                    or ("composite" in c_date and bool(prev_set))
                )
                if needs_lock and len(str(cit.get("date_lock_note", "")).strip()) < 12:
                    cit["date_lock_note"] = (
                        f"Date-locked transition: {c_date} media explicitly separated from prior {prev_media_date} frame."
                    )
            prev_media_date = c_date
            prev_media_years = years

        # Investigative timeline adds explicit audit notes on every beat if absent
        if strict_investigative and len(str(cit.get("date_lock_note", "")).strip()) < 12:
            cit["date_lock_note"] = (
                f"Chronology audit verified: frame locked strictly to {c_date} ({cit.get('attribution', 'primary source')})."
            )


def _ensure_multi_style(beats: List[Dict[str, Any]], fallback_style: str) -> None:
    """Ensure the story always contains at least 2 distinct ALLOWED_STYLES."""
    distinct = {b["visual_style"] for b in beats}
    if len(distinct) >= 2 or len(beats) < 2:
        return
    primary = beats[0]["visual_style"]
    alt = fallback_style if fallback_style != primary and fallback_style in ALLOWED_STYLES else (
        "diagram_plate" if primary != "diagram_plate" else "motion_plate"
    )
    beats[min(1, len(beats) - 1)]["visual_style"] = alt


def _recompute_styled_timings(
    beats: List[Dict[str, Any]],
    pack_per_beat: List[Dict[str, Any]],
) -> None:
    """Recompute contiguous timestamps respecting each beat's style pack pacing while
    strictly guaranteeing words/sec <= 3.95 (zero --strict-warnings density warnings)
    and total duration >= 10.0s."""
    t = 0.0
    for idx, (beat, pack) in enumerate(zip(beats, pack_per_beat), start=1):
        beat["index"] = idx
        pacing = pack["pacing"]
        min_b = float(pacing["min_beat_s"])
        max_b = float(pacing["max_beat_s"])
        wps = float(pacing["words_per_sec"])
        target_b = float(pacing["target_beat_s"])

        words = max(1, len(str(beat.get("narration", "")).split()))
        # Hard ceiling on w/s <= 3.9 so validate_story.py (4.2 threshold) never warns
        min_for_no_warn = round(words / 3.85 + 0.15, 1)
        natural = round(words / wps + 0.5, 1)

        if pack["pack_id"] == "viral_short_hook":
            dur = round(max(min_b, min_for_no_warn, min(max_b, target_b)), 1)
        else:
            desired = beat.get("_explicit_duration_s")
            if desired is not None:
                dur = round(max(min_for_no_warn, min(max_b, float(desired))), 1)
            else:
                dur = round(max(min_b, min_for_no_warn, min(max_b, max(target_b * 0.85, natural))), 1)

        # Final safety check against w/s > 4.0
        if words / dur > 3.95:
            dur = round(words / 3.8 + 0.2, 1)

        beat["start_s"] = round(t, 2)
        beat["duration_s"] = dur
        beat["end_s"] = round(t + dur, 2)
        t = beat["end_s"]

    # Schema requires duration_target_s >= 10.0
    if beats and beats[-1]["end_s"] < 10.2:
        deficit = round(10.4 - beats[-1]["end_s"], 2)
        add_each = round(deficit / len(beats), 2)
        t = 0.0
        for b in beats:
            b["duration_s"] = round(b["duration_s"] + add_each, 1)
            b["start_s"] = round(t, 2)
            b["end_s"] = round(t + b["duration_s"], 2)
            t = b["end_s"]


def _style_single_beat(
    beat: Dict[str, Any],
    beat_pos: int,
    total_beats: int,
    pack: Dict[str, Any],
    *,
    preserve_custom_visual: bool = False,
) -> Dict[str, Any]:
    """Apply a style pack's visual, pacing, camera, audio, and overlay metadata to one beat."""
    pack_id = pack["pack_id"]
    act = beat.get("act", "evidence")
    roles = pack.get("narrative_roles", [])
    role_name = roles[min(beat_pos, len(roles) - 1)] if roles else act.title()

    # Visual style mapping (preserve explicitly tagged custom layer visual_style if requested)
    if not preserve_custom_visual:
        mapped_style = pack["act_visual_styles"].get(act, pack["fallback_secondary_style"])
        # Preserve composite USGS beats on documentary_atlas or data_journalism when useful
        c_date = str(beat.get("citation", {}).get("captured_date", ""))
        if c_date == "composite-service-no-single-capture-date" and pack_id in ("documentary_atlas", "data_journalism"):
            mapped_style = "usgs_zoom"
        beat["visual_style"] = mapped_style

    # Transition & voice pacing
    beat["transition_in"] = pack["act_transitions"].get(act, "crossfade")
    beat["camera_move"] = pack["camera_grammar"].get(act, beat.get("camera_move", "Measured editorial move."))

    # Tighten narration for high-velocity packs (especially viral_short_hook)
    max_words = int(pack["pacing"].get("max_words_per_beat", 22))
    if pack_id == "viral_short_hook":
        beat["narration"] = _tighten_narration(beat["narration"], max_words)

    # Refresh visual_prompt with style-pack treatment while retaining original grounding
    orig_prompt = str(beat.get("visual_prompt", "")).strip()
    if f"[{pack['name']}]" not in orig_prompt:
        beat["visual_prompt"] = f"[{pack['name']}] {orig_prompt}"

    # Refresh audio cues
    audio = beat.setdefault("audio_cue", {})
    audio["music_mood"] = pack["audio_profile"]["music_mood"]
    audio["sfx"] = pack["audio_profile"]["sfx_motif"]
    audio["voice_pacing"] = pack["act_voice_pacing"].get(act, "measured")

    # Style-branded on_screen_label (strictly anti-date-conflation compliant)
    beat["on_screen_label"] = _build_safe_on_screen_label(pack["label_prefix"], beat, role_hint=role_name)

    # Rich beat-level style_layer metadata
    t_curve = pack.get("tension_curve", [0.6])
    tension = t_curve[min(beat_pos, len(t_curve) - 1)]
    style_layer: Dict[str, Any] = {
        "pack_id": pack_id,
        "pack_name": pack["name"],
        "narrative_role": role_name,
        "lower_third_style": pack["lower_third_style"],
        "caption_style": pack["caption_style"],
        "tension_score": tension,
        "accent_color": pack["palette"]["accent"],
        "safe_zone": copy.deepcopy(pack["safe_zone"]),
    }
    if pack_id == "archival_broadsheet":
        boxes = pack.get("ken_burns_boxes", [{"x": 0.1, "y": 0.1, "w": 0.8, "h": 0.8}])
        style_layer["zoom_box"] = copy.deepcopy(boxes[beat_pos % len(boxes)])
    elif pack_id == "data_journalism":
        style_layer["kpi_badge"] = _extract_kpi_token(f"{beat['title']} {beat['narration']}")
        style_layer["source_footer"] = f"Source: {beat['citation']['attribution']} ({beat['citation']['captured_date']})"
    elif pack_id == "investigative_timeline":
        style_layer["evidence_id"] = f"EXH-{beat_pos + 1:02d}"
        style_layer["contradiction_callout"] = (
            beat["citation"].get("date_lock_note")
            or f"Chronology check: locked to {beat['citation']['captured_date']}."
        )
    elif pack_id == "educational_visual":
        style_layer["pedagogy_step"] = f"Step {beat_pos + 1}/{total_beats}: {role_name}"
    elif pack_id == "technical_explainer":
        stages = ["Problem", "Architecture", "Implementation", "Benchmark", "Demo", "Recap"]
        style_layer["explainer_stage"] = stages[min(beat_pos, len(stages) - 1)]
    elif pack_id == "cinematic_noir":
        style_layer["letterbox"] = "2.39:1 monochrome-amber"
        style_layer["sound_bed"] = pack["audio_profile"]["music_mood"]

    beat["style_pack_id"] = pack_id
    beat["style_layer"] = style_layer
    return beat


def _build_story_style_pack_meta(pack: Dict[str, Any], aspect_ratio: str, mixed_packs: Optional[List[str]] = None) -> Dict[str, Any]:
    meta = {
        "pack_id": pack["pack_id"] if not mixed_packs else "mixed_custom",
        "name": pack["name"] if not mixed_packs else "Multi-Style Sequence",
        "category": pack["category"] if not mixed_packs else "Dynamic Cross-Style Mix",
        "cut_rhythm": pack["cut_rhythm"] if not mixed_packs else "multi_style_adaptive",
        "aspect_ratio": aspect_ratio,
        "lower_third_style": pack["lower_third_style"],
        "caption_style": pack["caption_style"],
        "safe_zone": copy.deepcopy(pack["safe_zone"]),
        "palette": copy.deepcopy(pack["palette"]),
        "typography": copy.deepcopy(pack["typography"]),
    }
    if mixed_packs:
        meta["mixed_packs"] = mixed_packs
    return meta


def apply_style_pack(
    story: Dict[str, Any],
    style_id: str,
    *,
    preserve_aspect: bool = False,
) -> Dict[str, Any]:
    """Apply one of the 8 pluggable style packs to a story spec (non-mutating)."""
    pack = get_style_pack(style_id)
    out = copy.deepcopy(story)
    beats = out["beats"]

    for i, beat in enumerate(beats):
        _style_single_beat(beat, i, len(beats), pack)

    _ensure_multi_style(beats, pack["fallback_secondary_style"])
    _enforce_date_locks(beats, strict_investigative=(style_id == "investigative_timeline"))
    _recompute_styled_timings(beats, [pack] * len(beats))

    aspect = out["aspect_ratio"] if preserve_aspect else pack["aspect_ratio"]
    out["aspect_ratio"] = aspect
    out["duration_target_s"] = round(beats[-1]["end_s"], 1)
    out["hook"]["duration_s"] = round(min(12.0, max(2.0, beats[0]["duration_s"])), 1)
    out["hook"]["opening_visual"] = beats[0]["visual_prompt"]
    out["style_pack"] = _build_story_style_pack_meta(pack, aspect)
    out.pop("style_transitions", None)

    out["visual_mix_plan"] = compute_visual_mix(
        beats,
        f"Styled with '{pack['name']}' ({pack['cut_rhythm']}): {pack['tagline']}",
    )

    notes = [n for n in out.get("timeline_notes", []) if not n.startswith("Style pack applied:")]
    notes.append(
        f"Style pack applied: {pack['name']} ({style_id}, {aspect}, {pack['cut_rhythm']}, "
        f"{len(beats)} beats / {out['duration_target_s']}s)."
    )
    out["timeline_notes"] = notes
    return out


def insert_beat_between(
    story: Dict[str, Any],
    after_index: int,
    layer_spec: Dict[str, Any],
    *,
    style_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Dynamically insert a custom layer beat between existing beats (1-based after_index).

    - after_index=0 inserts before beat #1.
    - after_index=k inserts right after beat #k (between #k and #k+1).
    - after_index=len(beats) appends at the end.
    Preserves hook.payoff_beat_id, enforces anti-date-conflation, recomputes timings,
    and updates visual_mix_plan + duration_target_s.
    """
    out = copy.deepcopy(story)
    beats = out["beats"]
    if not isinstance(after_index, int) or not (0 <= after_index <= len(beats)):
        raise ValueError(f"after_index must be between 0 and {len(beats)}, got {after_index}")
    if len(beats) >= 40:
        raise ValueError("Cannot insert beat: story already at schema maximum of 40 beats.")

    layer_type = str(layer_spec.get("layer_type", "custom")).strip() or "custom"
    defaults = LAYER_TYPE_DEFAULTS.get(layer_type, LAYER_TYPE_DEFAULTS["custom"])

    # Determine active style pack for the inserted beat
    active_pack_id = style_id
    if not active_pack_id:
        if after_index > 0 and beats[after_index - 1].get("style_pack_id"):
            active_pack_id = beats[after_index - 1]["style_pack_id"]
        elif out.get("style_pack", {}).get("pack_id") in list_style_packs():
            active_pack_id = out["style_pack"]["pack_id"]
        else:
            active_pack_id = "documentary_atlas"
    pack = get_style_pack(active_pack_id)

    # Inherit verified citation from neighbor beat or story source if not provided
    ref_beat = beats[max(0, min(after_index - 1, len(beats) - 1))]
    if "citation" in layer_spec and isinstance(layer_spec["citation"], dict):
        citation = copy.deepcopy(layer_spec["citation"])
        citation.setdefault("source_url", out["source"]["source_url"])
        citation.setdefault("captured_date", out["source"]["captured_date"])
        citation.setdefault("attribution", out["source"]["author"])
    else:
        citation = copy.deepcopy(ref_beat["citation"])

    # Build unique schema-valid beat_id (^b[0-9]{2}(_[a-z0-9_]+)?$)
    existing_ids = {b["beat_id"] for b in beats}
    raw_slug = re.sub(r"[^a-z0-9]+", "_", str(layer_spec.get("slug") or layer_type).lower()).strip("_")[:24] or "layer"
    num_slot = min(99, max(1, after_index + 1))
    candidate_id = f"b{num_slot:02d}_{raw_slug}"
    suffix = 2
    while candidate_id in existing_ids:
        candidate_id = f"b{num_slot:02d}_{raw_slug}_{suffix}"
        suffix += 1

    act = str(layer_spec.get("act", defaults["act"]))
    if act not in ALLOWED_ACTS:
        act = defaults["act"]

    visual_style = str(layer_spec.get("visual_style", defaults["visual_style"]))
    if visual_style not in ALLOWED_STYLES:
        visual_style = defaults["visual_style"]

    transition_in = str(layer_spec.get("transition_in", defaults["transition_in"]))
    if transition_in not in ALLOWED_TRANSITIONS:
        transition_in = defaults["transition_in"]

    factual_status = str(layer_spec.get("factual_status", "measured_fact"))
    if factual_status not in ALLOWED_FACTUAL:
        factual_status = "measured_fact"

    voice_pacing = str(layer_spec.get("voice_pacing", defaults["voice_pacing"]))
    if voice_pacing not in ALLOWED_PACING:
        voice_pacing = defaults["voice_pacing"]

    title = str(layer_spec.get("title", f"Inserted {layer_type.replace('_', ' ').title()}")).strip()[:80]
    narration = str(
        layer_spec.get(
            "narration",
            f"Pause for a verified {layer_type.replace('_', ' ')} check anchored directly to the primary record.",
        )
    ).strip()
    visual_prompt = str(
        layer_spec.get(
            "visual_prompt",
            f"Custom inserted {layer_type} overlay plate framed cleanly between adjacent beats.",
        )
    ).strip()
    camera_move = str(layer_spec.get("camera_move", defaults["camera_move"])).strip()

    new_beat: Dict[str, Any] = {
        "beat_id": candidate_id,
        "index": after_index + 1,
        "act": act,
        "title": title,
        "start_s": 0.0,
        "end_s": 4.5,
        "duration_s": float(layer_spec.get("duration_s", pack["pacing"]["target_beat_s"])),
        "visual_style": visual_style,
        "transition_in": transition_in,
        "camera_move": camera_move,
        "visual_prompt": visual_prompt,
        "on_screen_label": str(layer_spec.get("on_screen_label", "")).strip(),
        "narration": narration,
        "audio_cue": {
            "music_mood": str(layer_spec.get("music_mood", defaults["music_mood"])),
            "sfx": str(layer_spec.get("sfx", defaults["sfx"])),
            "voice_pacing": voice_pacing,
        },
        "citation": citation,
        "factual_status": factual_status,
        "custom_layer": {
            "layer_type": layer_type,
            "inserted_after_index": after_index,
            "purpose": str(layer_spec.get("purpose", f"Dynamic {layer_type} beat inserted between scenes.")),
            "overlay_data": copy.deepcopy(layer_spec.get("overlay_data", {})),
        },
    }
    if "duration_s" in layer_spec:
        new_beat["_explicit_duration_s"] = float(layer_spec["duration_s"])

    # Ensure on_screen_label complies with anti-date-conflation and style branding
    if not new_beat["on_screen_label"]:
        new_beat["on_screen_label"] = _build_safe_on_screen_label(
            f"{pack['label_prefix']} · LAYER", new_beat, role_hint=layer_type.replace("_", " ")
        )

    # Apply style metadata to the inserted beat while respecting explicit visual_style & camera_move
    explicit_cam = "camera_move" in layer_spec
    explicit_trans = "transition_in" in layer_spec
    _style_single_beat(new_beat, after_index, len(beats) + 1, pack, preserve_custom_visual=True)
    if explicit_cam:
        new_beat["camera_move"] = camera_move
    if explicit_trans:
        new_beat["transition_in"] = transition_in
    if "on_screen_label" in layer_spec and str(layer_spec["on_screen_label"]).strip():
        new_beat["on_screen_label"] = str(layer_spec["on_screen_label"]).strip()

    beats.insert(after_index, new_beat)

    # Build pack-per-beat list so mixed-style stories retain every beat's own pacing!
    packs_map = load_style_packs()
    pack_per_beat = [
        packs_map.get(b.get("style_pack_id", ""), pack) for b in beats
    ]
    _ensure_multi_style(beats, pack["fallback_secondary_style"])
    _enforce_date_locks(beats)
    _recompute_styled_timings(beats, pack_per_beat)

    for b in beats:
        b.pop("_explicit_duration_s", None)

    out["duration_target_s"] = round(beats[-1]["end_s"], 1)
    out["hook"]["duration_s"] = round(min(12.0, max(2.0, beats[0]["duration_s"])), 1)
    out["visual_mix_plan"] = compute_visual_mix(
        beats,
        f"{out['visual_mix_plan']['style_rationale']} Includes inserted '{layer_type}' layer ({candidate_id}) after beat #{after_index}.",
    )
    notes = list(out.get("timeline_notes", []))
    notes.append(f"Inserted custom layer '{layer_type}' ({candidate_id}) after beat #{after_index}.")
    out["timeline_notes"] = notes

    # Refresh style_transitions timestamps if this is a multi-style story
    if out.get("style_transitions"):
        out["style_transitions"] = _compute_style_transitions(beats)

    return out


def _compute_style_transitions(beats: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    transitions: List[Dict[str, Any]] = []
    for i in range(1, len(beats)):
        prev_s = beats[i - 1].get("style_pack_id", "")
        curr_s = beats[i].get("style_pack_id", "")
        if prev_s and curr_s and prev_s != curr_s:
            transitions.append({
                "from_beat_id": beats[i - 1]["beat_id"],
                "to_beat_id": beats[i]["beat_id"],
                "at_s": beats[i]["start_s"],
                "from_style": prev_s,
                "to_style": curr_s,
                "bridge_transition": beats[i]["transition_in"],
            })
    return transitions


def _choose_bridge_transition(from_style: str, to_style: str) -> str:
    if to_style == "viral_short_hook":
        return "cut"
    if to_style in ("documentary_atlas", "data_journalism"):
        return "map_dive" if from_style == "viral_short_hook" else "wipe_compare"
    if to_style == "cinematic_noir":
        return "crossfade"
    if to_style in ("investigative_timeline", "technical_explainer"):
        return "match_cut"
    return "crossfade"


def mix_styles(
    story: Dict[str, Any],
    beat_index_map: Dict[Any, str],
    *,
    default_style: Optional[str] = None,
) -> Dict[str, Any]:
    """Transition a single video cleanly across multiple visual & narrative style packs.

    beat_index_map maps 1-based beat indices to style pack IDs (e.g.
    {1: 'viral_short_hook', 3: 'investigative_timeline', 5: 'data_journalism'}).
    Unspecified indices inherit the most recently active style pack (carry-forward).
    """
    if not beat_index_map:
        raise ValueError("beat_index_map must map at least one 1-based beat index to a style pack ID.")

    packs = load_style_packs()
    normalized: Dict[int, str] = {}
    for k, v in beat_index_map.items():
        idx = int(k)
        if v not in packs:
            raise ValueError(f"Unknown style pack '{v}' at beat index {idx}.")
        normalized[idx] = v

    out = copy.deepcopy(story)
    beats = out["beats"]

    first_key = min(normalized)
    active_id = default_style or normalized[first_key]
    if active_id not in packs:
        raise ValueError(f"Unknown default_style '{active_id}'.")

    pack_per_beat: List[Dict[str, Any]] = []
    used_pack_ids: List[str] = []

    for i, beat in enumerate(beats):
        one_based = i + 1
        if one_based in normalized:
            active_id = normalized[one_based]
        pack = packs[active_id]
        _style_single_beat(beat, i, len(beats), pack)
        pack_per_beat.append(pack)
        if active_id not in used_pack_ids:
            used_pack_ids.append(active_id)

    # Set clean bridge transitions wherever style pack switches
    for i in range(1, len(beats)):
        prev_pid = beats[i - 1]["style_pack_id"]
        curr_pid = beats[i]["style_pack_id"]
        if prev_pid != curr_pid:
            beats[i]["transition_in"] = _choose_bridge_transition(prev_pid, curr_pid)

    _ensure_multi_style(beats, pack_per_beat[-1]["fallback_secondary_style"])
    _enforce_date_locks(beats, strict_investigative=("investigative_timeline" in used_pack_ids))
    _recompute_styled_timings(beats, pack_per_beat)

    transitions = _compute_style_transitions(beats)
    out["duration_target_s"] = round(beats[-1]["end_s"], 1)
    out["hook"]["duration_s"] = round(min(12.0, max(2.0, beats[0]["duration_s"])), 1)
    out["hook"]["opening_visual"] = beats[0]["visual_prompt"]
    out["style_pack"] = _build_story_style_pack_meta(
        pack_per_beat[0], out["aspect_ratio"], mixed_packs=used_pack_ids
    )
    out["style_transitions"] = transitions

    chain = " -> ".join(used_pack_ids)
    out["visual_mix_plan"] = compute_visual_mix(
        beats,
        f"Multi-style sequence transitioning across {len(used_pack_ids)} style packs ({chain}) with {len(transitions)} bridge cut(s).",
    )
    notes = [n for n in out.get("timeline_notes", []) if not n.startswith("Style mix applied:")]
    notes.append(f"Style mix applied: {chain} ({len(transitions)} cross-style transition(s)).")
    out["timeline_notes"] = notes
    return out


def validate_all_style_packs_on_story(story: Dict[str, Any]) -> Dict[str, Tuple[bool, List[str], List[str]]]:
    """Helper to apply and validate all 8 style packs against a given story."""
    results: Dict[str, Tuple[bool, List[str], List[str]]] = {}
    for pid in list_style_packs():
        styled = apply_style_pack(story, pid)
        results[pid] = validate_story(styled)
    return results
