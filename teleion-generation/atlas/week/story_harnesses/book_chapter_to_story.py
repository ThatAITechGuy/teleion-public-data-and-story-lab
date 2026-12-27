#!/usr/bin/env python3
"""Book-Chapter-to-Story Harness (TXT / MD / PDF -> Dramatic Episode StoryPackage).

Extracts narrative arc, characters/entities, dialogue, conceptual metaphors,
computed rising tension curve, voice + ambient audio map, and timed visual beats.

Usage:
    python3 book_chapter_to_story.py <chapter_file> --out <output_dir> [--slug <name>] [--title <override>]
"""
from __future__ import annotations

import argparse
import math
import re
import subprocess
from collections import Counter
from pathlib import Path

from core import (
    ShotBeat,
    StoryPackage,
    clean_narration_text,
    ensure_distinct_hooks,
    extract_dated_facts,
    extract_quotes,
    fit_narration_to_budget,
    has_throat_clearing,
    make_on_screen_text,
    normalize_source_ref,
    sculpt_tension_curve,
    split_sentences,
    strip_throat_clearing,
    truncate_words,
    utc_now,
    write_story_package,
)

TENSION_LEXICON = {
    "struggle", "battle", "death", "survive", "survival", "danger", "storm", "war",
    "destroy", "extinction", "conflict", "fear", "sudden", "crash", "dark", "shadow",
    "fierce", "crisis", "enemy", "urgent", "blood", "fire", "terror", "collapse",
    "competition", "natural selection", "power", "mystery", "astonishing", "vast",
}
METAPHOR_CUES = re.compile(
    r"\b(?:like a|as if|metaphor|resembles|mirrors|web of|tree of|machine|engine|river of|theater|stage|mirror)\b",
    re.I,
)
PROPER_NOUN_RE = re.compile(r"\b([A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,})?)\b")
STOP_PROPER = {
    "The", "This", "That", "There", "These", "Those", "When", "Where", "While", "Which",
    "What", "With", "From", "Into", "Upon", "After", "Before", "During", "Because",
    "Chapter", "Section", "However", "Therefore", "Indeed", "Thus", "Such", "Some", "Many",
    "Every", "Each", "Here", "Hence", "Although", "Though", "But", "And", "For", "Yet",
}


def load_chapter(path: Path) -> tuple[str, list[str]]:
    path = path.expanduser().resolve()
    if path.suffix.lower() == ".pdf":
        res = subprocess.run(["pdftotext", str(path), "-"], capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError("PDF extraction requires `pdftotext` or plain text/Markdown input.")
        raw = res.stdout
    else:
        raw = path.read_text(encoding="utf-8", errors="replace")

    # Strip Project Gutenberg boilerplate if present
    start_m = re.search(r"\*\*\*\s*START OF.*?\*\*\*", raw, re.I)
    end_m = re.search(r"\*\*\*\s*END OF.*?\*\*\*", raw, re.I)
    if start_m:
        raw = raw[start_m.end():]
    if end_m:
        raw = raw[:end_m.start()]

    blocks = [re.sub(r"\s+", " ", b).strip() for b in re.split(r"\n\s*\n+", raw) if b.strip()]
    title = path.stem.replace("_", " ").replace("-", " ").title()
    paras: list[str] = []
    for b in blocks:
        is_md_heading = b.lstrip().startswith("#")
        clean = re.sub(r"^[#\s*]+", "", b).strip()
        if not paras and (is_md_heading or (len(clean) < 110 and (clean.upper().startswith("CHAPTER") or len(clean.split()) <= 14))):
            title = clean
            continue
        if len(clean) >= 35:
            paras.append(clean)
    return title, paras


def score_tension(text: str) -> float:
    low = text.lower()
    words = re.findall(r"[a-z]+", low)
    if not words:
        return 0.35
    hits = sum(1 for w in words if w in TENSION_LEXICON)
    exclam = text.count("!") + text.count("?") * 0.5
    quotes_bonus = 0.12 if ('"' in text or "“" in text) else 0.0
    raw = 0.28 + (hits / max(len(words), 12)) * 4.2 + exclam * 0.08 + quotes_bonus
    return round(max(0.22, min(0.96, raw)), 2)


def extract_entities(paras: list[str], top_k: int = 6) -> list[str]:
    counts: Counter[str] = Counter()
    for p in paras:
        for sent in split_sentences(p):
            rest = sent.split(" ", 1)[1] if " " in sent else ""
            for m in PROPER_NOUN_RE.findall(rest):
                if m not in STOP_PROPER and len(m) > 2:
                    counts[m] += 1
    return [name for name, _ in counts.most_common(top_k)]


def _pick_vivid_sentence(sents: list[str], used: set[str], fallback: str, prefer_short: bool = False) -> str:
    """Pick the most vivid, non-throat-clearing, non-duplicate sentence from a chapter segment."""
    clean_pool = [s for s in sents if not has_throat_clearing(s)]
    ranked = sorted(
        clean_pool or sents,
        key=lambda s: (
            score_tension(s)
            + (0.15 if METAPHOR_CUES.search(s) else 0.0)
            + (0.12 if "?" in s or "!" in s else 0.0)
            + (0.22 if prefer_short and 6 <= len(s.split()) <= 18 else 0.0)
            - (0.18 if len(s) > 180 else 0.0)
            - (0.20 if "as we shall" in s.lower() or "in the next chapter" in s.lower() else 0.0)
        ),
        reverse=True,
    )
    for cand in ranked:
        cleaned = strip_throat_clearing(clean_narration_text(cand))
        key = re.sub(r"\W+", " ", cleaned.lower()).strip()
        if cleaned and key not in used:
            used.add(key)
            return cleaned
    return strip_throat_clearing(clean_narration_text(fallback))


def build_chapter_story(chapter_path: Path, out_dir: Path, slug: str | None = None, title_override: str | None = None) -> Path:
    detected_title, paras = load_chapter(chapter_path)
    title = title_override or detected_title
    slug = slug or re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:36] or "chapter"
    source_ref = normalize_source_ref(chapter_path)

    if not paras:
        raise ValueError(f"No readable paragraphs found in {chapter_path}")

    # Partition chapter into 6 dramatic narrative acts/beats
    n_beats = 6
    chunk_size = max(1, math.ceil(len(paras) / n_beats))
    chunks = [paras[i:i + chunk_size] for i in range(0, len(paras), chunk_size)]
    while len(chunks) < n_beats:
        chunks.append(chunks[-1])
    chunks = chunks[:n_beats]

    raw_tensions = [score_tension(" ".join(c)) for c in chunks]
    tensions = sculpt_tension_curve(raw_tensions)
    entities = extract_entities(paras)
    quotes = extract_quotes(paras, limit=6)
    facts = extract_dated_facts(paras, limit=6)
    metaphors = [
        s for p in paras for s in split_sentences(p)
        if METAPHOR_CUES.search(s) and 35 <= len(s) <= 230 and not has_throat_clearing(s)
    ][:4]

    chunk_sents = [[s for p in c for s in split_sentences(p)] for c in chunks]
    all_clean_sents = [s for cs in chunk_sents for s in cs if not has_throat_clearing(s)]

    peak_idx = 1 + max(range(n_beats - 2), key=lambda k: tensions[1 + k])
    hook_used: set[str] = set()
    opening_sent = _pick_vivid_sentence(chunk_sents[0], hook_used, title, prefer_short=True)
    peak_sent = _pick_vivid_sentence(chunk_sents[peak_idx], hook_used, all_clean_sents[min(2, len(all_clean_sents) - 1)] if all_clean_sents else title)
    metaphor_line = _pick_vivid_sentence(metaphors or quotes or chunk_sents[min(4, n_beats - 1)], hook_used, title)

    short_ch_title = title.split(":")[-1].strip() if ":" in title else title
    ost_tags = [
        ("ACT I · ENTRY", short_ch_title.upper()),
        ("ACT I · FORCES", entities[0].upper() if entities else "CORE FORCES"),
        ("ACT II · ESCALATION", "GEOMETRIC PRESSURE"),
        ("ACT II · CLIMAX", f"PEAK TENSION {int(tensions[3] * 100)}%"),
        ("ACT III · TURN", "SURVIVAL STAKES"),
        ("ACT III · RESONANCE", "CHAPTER ARCHIVE"),
    ]

    hooks = ensure_distinct_hooks(
        [
            {"angle": "Opening Premise", "line": fit_narration_to_budget(opening_sent, 3.0, max_wpm=150.0)},
            {"angle": "Peak Tension", "line": fit_narration_to_budget(peak_sent, 4.8, max_wpm=150.0)},
            {"angle": "Visual Metaphor", "line": fit_narration_to_budget(metaphor_line, 4.8, max_wpm=150.0)},
        ],
        metaphors + quotes + all_clean_sents,
        title,
    )

    phases = [
        ("Act I · Entry", "hook", "Frame-0 atmospheric visual interrupt introducing the chapter's central dramatic question."),
        ("Act I · Concept", "metaphor", "Stylized conceptual visual metaphor translating abstract ideas into motion."),
        ("Act II · Escalation", "diagram", "Structural relationship diagram mapping forces, characters, or cause-and-effect."),
        ("Act II · Climax", "quote_card", "High-contrast dramatic centerpiece frame timed to peak chapter tension."),
        ("Act III · Turn", "metaphor", "Reflective wide camera pullback illustrating consequence and interconnection."),
        ("Act III · Resonance", "outro", "Closing chapter card with provenance, key motifs, and next-episode bridge."),
    ]
    ambients = [
        "Immediate Frame-0 piano transient + soft room tone (0.15s entry)",
        "Layered harmonic drone + gentle Foley texture matching metaphor",
        "Rhythmic cello ostinato rising with conceptual complexity",
        "Full harmonic swell + brief dramatic silence before climax line",
        "Strings thin into warm acoustic resonance",
        "Slow sustained chord resolving to clean fade-out",
    ]

    # Beat 1 <= 3.0s, Beats 2..6 = 5.2s (total 29.0s)
    beat_durs = [3.0, 5.2, 5.2, 5.2, 5.2, 5.2]
    beats: list[ShotBeat] = []
    used_beat_keys: set[str] = set()
    t_cur = 0.0

    for i in range(n_beats):
        phase_name, vtype, vdir = phases[i]
        dur = beat_durs[i]
        if i == 0:
            key_sent = opening_sent
            nar = fit_narration_to_budget(hooks[0]["line"], dur, max_wpm=150.0)
            used_beat_keys.add(re.sub(r"\W+", " ", nar.lower()).strip())
        elif i == 3 and quotes:
            key_sent = _pick_vivid_sentence(quotes + chunk_sents[i], used_beat_keys, chunk_sents[i][0] if chunk_sents[i] else chunks[i][0])
            nar = fit_narration_to_budget(key_sent, dur, max_wpm=150.0)
        elif i == 1 and metaphors:
            key_sent = _pick_vivid_sentence(metaphors + chunk_sents[i], used_beat_keys, chunk_sents[i][0] if chunk_sents[i] else chunks[i][0])
            nar = fit_narration_to_budget(key_sent, dur, max_wpm=150.0)
        else:
            key_sent = _pick_vivid_sentence(chunk_sents[i] or [chunks[i][0]], used_beat_keys, chunks[i][0])
            nar = fit_narration_to_budget(key_sent, dur, max_wpm=150.0)

        headline = strip_throat_clearing(truncate_words(key_sent, 6), fallback=phase_name)
        ddata: dict = {"tension_curve": tensions, "callout": truncate_words(key_sent, 16)}
        if vtype == "diagram":
            ddata["diagram_title"] = "CONCEPT & ENTITY INTERACTION MAP"
            ddata["nodes"] = entities[:4] if len(entities) >= 3 else [
                "Central Thesis",
                "Competing Forces",
                "Turning Evidence",
                "Chapter Consequence",
            ]
        beats.append(ShotBeat(
            number=i + 1,
            in_s=round(t_cur, 2),
            out_s=round(t_cur + dur, 2),
            phase=phase_name,
            visual_type=vtype,
            label=f"Beat {i + 1} · Tension {int(tensions[i] * 100)}%",
            headline=headline,
            visual_direction=vdir,
            narration=nar,
            audio_cue=ambients[i],
            source_attribution=f"{title} ({chapter_path.name}, segment {i + 1}/{n_beats})",
            on_screen_text=make_on_screen_text(ost_tags[i][0], ost_tags[i][1], max_words=6),
            diagram_data=ddata,
            tension=tensions[i],
        ))
        t_cur += dur

    pkg = StoryPackage(
        harness="book-chapter-to-story",
        slug=slug,
        title=title,
        subtitle=f"Dramatic chapter adaptation ({len(paras)} paragraphs · peak tension beat {peak_idx + 1} · entities: {', '.join(entities[:4]) or 'narrative concepts'})",
        source_ref=source_ref,
        source_type="Book Chapter Adaptation",
        accent_hex="#c68ef7",
        created_utc=utc_now(),
        duration_s=round(t_cur, 2),
        hooks=hooks,
        verified_facts=facts,
        quotes=quotes or metaphors[:3],
        beats=beats,
        audio_plan={
            "voice_style": "Warm literary narrator (150 WPM), distinct timbre for dialogue quotes",
            "tension_curve": tensions,
            "ambient_map": [{"beat": i + 1, "cue": ambients[i]} for i in range(n_beats)],
            "target_lufs": -16.0,
        },
        render_manifest={
            "resolution": [1920, 1080],
            "fps": 24,
            "visual_pipeline": "Conceptual animatic boards + procedural metaphor visuals + animated tension arc",
            "qa_validator": "../publish/src/check.py",
        },
        extras={
            "detected_entities": entities,
            "metaphor_sentences": metaphors,
            "tension_curve": tensions,
            "paragraph_count": len(paras),
        },
    )
    return write_story_package(pkg, out_dir)


def main():
    ap = argparse.ArgumentParser(description="Adapt a book chapter (TXT/MD/PDF) into a timed dramatic StoryPackage.")
    ap.add_argument("input", type=Path, help="Path to chapter .txt, .md, or .pdf")
    ap.add_argument("--out", required=True, type=Path, help="Output directory")
    ap.add_argument("--slug", help="Optional output slug")
    ap.add_argument("--title", help="Optional title override")
    args = ap.parse_args()
    board = build_chapter_story(args.input, args.out, slug=args.slug, title_override=args.title)
    print(f"[book-chapter-to-story] Built interactive storyboard -> {board}")


if __name__ == "__main__":
    main()
