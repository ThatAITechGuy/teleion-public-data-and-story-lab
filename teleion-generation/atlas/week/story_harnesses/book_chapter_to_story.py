#!/usr/bin/env python3
"""Book-Chapter-to-Story Harness (TXT / MD / PDF -> Dramatic Episode StoryPackage).

Extracts narrative arc, characters/entities, dialogue, conceptual metaphors,
computed tension curve, voice + ambient audio map, and timed visual beats.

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
    extract_dated_facts,
    extract_quotes,
    split_sentences,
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
        # Try pdftotext cleanly if installed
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
        # Skip sentence-initial token to avoid false proper nouns
        for sent in split_sentences(p):
            rest = sent.split(" ", 1)[1] if " " in sent else ""
            for m in PROPER_NOUN_RE.findall(rest):
                if m not in STOP_PROPER and len(m) > 2:
                    counts[m] += 1
    return [name for name, _ in counts.most_common(top_k)]


def build_chapter_story(chapter_path: Path, out_dir: Path, slug: str | None = None, title_override: str | None = None) -> Path:
    detected_title, paras = load_chapter(chapter_path)
    title = title_override or detected_title
    slug = slug or re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:36] or "chapter"

    if not paras:
        raise ValueError(f"No readable paragraphs found in {chapter_path}")

    # Partition chapter into 6 dramatic narrative acts/beats
    n_beats = 6
    chunk_size = max(1, math.ceil(len(paras) / n_beats))
    chunks = [paras[i:i + chunk_size] for i in range(0, len(paras), chunk_size)]
    while len(chunks) < n_beats:
        chunks.append(chunks[-1])
    chunks = chunks[:n_beats]

    tensions = [score_tension(" ".join(c)) for c in chunks]
    entities = extract_entities(paras)
    quotes = extract_quotes(paras, limit=6)
    facts = extract_dated_facts(paras, limit=6)
    metaphors = [
        s for p in paras for s in split_sentences(p)
        if METAPHOR_CUES.search(s) and 35 <= len(s) <= 230
    ][:4]

    opening_sent = split_sentences(paras[0])[0] if split_sentences(paras[0]) else paras[0]
    peak_idx = max(range(len(tensions)), key=lambda i: tensions[i])
    peak_sent = split_sentences(chunks[peak_idx][0])[0] if split_sentences(chunks[peak_idx][0]) else chunks[peak_idx][0]
    metaphor_line = metaphors[0] if metaphors else opening_sent

    hooks = [
        {"angle": "Opening Premise", "line": truncate_words(opening_sent, 26)},
        {"angle": "Peak Tension", "line": truncate_words(peak_sent, 26)},
        {"angle": "Visual Metaphor", "line": truncate_words(metaphor_line, 26)},
    ]

    phases = [
        ("Act I · Entry", "hook", "Wide atmospheric establishing visual introducing the chapter's central premise."),
        ("Act I · Concept", "metaphor", "Stylized conceptual visual metaphor translating abstract ideas into motion."),
        ("Act II · Escalation", "diagram", "Structural relationship diagram mapping forces, characters, or cause-and-effect."),
        ("Act II · Climax", "quote_card", "High-contrast dramatic centerpiece frame timed to peak chapter tension."),
        ("Act III · Turn", "metaphor", "Reflective wide camera pullback illustrating consequence and interconnection."),
        ("Act III · Resonance", "outro", "Closing chapter card with provenance, key motifs, and next-episode bridge."),
    ]
    ambients = [
        "Soft room tone + sparse solo piano pulse",
        "Layered harmonic drone + gentle Foley texture matching metaphor",
        "Rhythmic cello ostinato rising with conceptual complexity",
        "Full harmonic swell + brief dramatic silence before climax line",
        "Strings thin into warm acoustic resonance",
        "Slow sustained chord resolving to clean fade-out",
    ]

    beats: list[ShotBeat] = []
    t_cur = 0.0
    beat_dur = 7.5
    for i in range(n_beats):
        phase_name, vtype, vdir = phases[i]
        c_sents = [s for p in chunks[i] for s in split_sentences(p)]
        key_sent = c_sents[0] if c_sents else chunks[i][0]
        if i == 3 and quotes:
            nar = truncate_words(quotes[0], 28)
        elif i == 1 and metaphors:
            nar = truncate_words(metaphors[0], 28)
        else:
            nar = truncate_words(key_sent, 28)

        ddata: dict = {"tension_curve": tensions, "callout": truncate_words(key_sent, 18)}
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
            out_s=round(t_cur + beat_dur, 2),
            phase=phase_name,
            visual_type=vtype,
            label=f"Beat {i + 1} · Tension {int(tensions[i] * 100)}%",
            headline=truncate_words(key_sent, 6),
            visual_direction=vdir,
            narration=nar,
            audio_cue=ambients[i],
            source_attribution=f"{title} ({chapter_path.name}, segment {i + 1}/{n_beats})",
            diagram_data=ddata,
            tension=tensions[i],
        ))
        t_cur += beat_dur

    pkg = StoryPackage(
        harness="book-chapter-to-story",
        slug=slug,
        title=title,
        subtitle=f"Dramatic chapter adaptation ({len(paras)} paragraphs · peak tension beat {peak_idx + 1} · entities: {', '.join(entities[:4]) or 'narrative concepts'})",
        source_ref=str(chapter_path.expanduser().resolve()),
        source_type="Book Chapter Adaptation",
        accent_hex="#c68ef7",
        created_utc=utc_now(),
        duration_s=round(t_cur, 2),
        hooks=hooks,
        verified_facts=facts,
        quotes=quotes or metaphors[:3],
        beats=beats,
        audio_plan={
            "voice_style": "Warm literary narrator (158 WPM), distinct timbre for dialogue quotes",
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
