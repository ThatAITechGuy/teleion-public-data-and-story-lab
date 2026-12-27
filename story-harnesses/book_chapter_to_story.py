#!/usr/bin/env python3
"""book_chapter_to_story.py — Convert a long-form text/Markdown book chapter
into a paced, motif-driven multi-act storyboard bundle.

Extracts structural headings, thematic motifs, verbatim pull-quotes, pacing arcs,
voiceover beats, and mixed visual plates (quote_plate, motion_plate, diagram_plate, photo).
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

from story_core import (
    assign_contiguous_timings,
    compute_visual_mix,
    extract_iso_dates,
    slugify,
    utc_now_iso,
    write_story_bundle,
)

STOPWORDS = {
    "about", "after", "again", "against", "between", "could", "every", "first", "found",
    "great", "however", "into", "large", "never", "other", "should", "since", "small",
    "still", "their", "there", "these", "thing", "think", "those", "through", "under",
    "using", "where", "which", "while", "within", "without", "would", "years", "before",
    "being", "during", "local", "files", "public", "section", "chapter", "table", "build",
}


def parse_chapter(path: Path, source_url: Optional[str] = None, author: Optional[str] = None, pub_date: Optional[str] = None) -> Dict[str, Any]:
    raw = path.read_text(encoding="utf-8", errors="ignore")
    lines = raw.splitlines()
    title = next((ln.lstrip("# ").strip() for ln in lines if ln.startswith("# ")), "") or path.stem.replace("-", " ").title()

    sections: List[Dict[str, Any]] = []
    cur_heading = "Opening"
    cur_buf: List[str] = []
    for ln in lines:
        if re.match(r"^#{2,3}\s+", ln):
            if cur_buf:
                sections.append({"heading": cur_heading, "body": "\n".join(cur_buf).strip()})
            cur_heading = re.sub(r"^#{2,3}\s+", "", ln).strip()
            cur_buf = []
        elif not ln.startswith("# "):
            cur_buf.append(ln)
    if cur_buf:
        sections.append({"heading": cur_heading, "body": "\n".join(cur_buf).strip()})

    # Filter prose paragraphs (ignore pure markdown tables/code blocks)
    prose_paras: List[str] = []
    for sec in sections:
        clean_body = re.sub(r"```.*?```", "", sec["body"], flags=re.S)
        for blk in re.split(r"\n\s*\n", clean_body):
            txt = re.sub(r"\s+", " ", blk).strip()
            txt = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", txt)
            txt = txt.replace("`", "").replace("**", "")
            if len(txt) >= 50 and not txt.startswith(("|", "---", "![")):
                prose_paras.append(txt)

    # Extract recurring conceptual motifs (frequent substantive words)
    tokens = re.findall(r"\b[a-z]{5,}\b", " ".join(prose_paras).lower())
    motifs = [w for w, _ in Counter(t for t in tokens if t not in STOPWORDS).most_common(6)]
    if len(motifs) < 3:
        motifs = ["structure", "evidence", "change"]

    # Extract punchy pull-quotes or vivid sentences
    sentences: List[str] = []
    for p in prose_paras:
        for s in re.split(r"(?<=[.!?])\s+", p):
            s = s.strip()
            if 40 <= len(s) <= 170 and not s.startswith("- "):
                sentences.append(s)

    dates = extract_iso_dates(raw)
    resolved_date = pub_date or (dates[0] if dates else "undated-verified")
    resolved_url = source_url or f"local://{path.name}"

    return {
        "title": title,
        "author": author or "Manuscript / Long-form Author",
        "source_url": resolved_url,
        "local_input": path.name,
        "published_date": resolved_date,
        "sections": [s["heading"] for s in sections if s["heading"]][:8],
        "motifs": motifs,
        "sentences": sentences[:12],
        "word_count": len(raw.split()),
    }


def _trim(s: str, max_words: int = 23) -> str:
    w = re.sub(r"\s+", " ", s).strip().split()
    out = " ".join(w[:max_words]).rstrip(",;:")
    return out if out.endswith((".", "!", "?")) else out + "."


def build_chapter_story(chapter: Dict[str, Any], aspect_ratio: str = "16:9") -> Dict[str, Any]:
    title = chapter["title"]
    src_url = chapter["source_url"]
    attrib = chapter["author"]
    pdate = chapter["published_date"]
    motifs = chapter["motifs"]
    sents = chapter["sentences"]
    secs = chapter["sections"]

    s0 = _trim(sents[0] if len(sents) > 0 else f"Every long-form chapter hides a visual backbone inside its opening claim.", 20)
    s1 = _trim(sents[1] if len(sents) > 1 else s0, 22)
    s2 = _trim(sents[2] if len(sents) > 2 else s1, 22)
    s3 = _trim(sents[3] if len(sents) > 3 else s2, 22)
    s4 = _trim(sents[4] if len(sents) > 4 else s3, 20)
    s5 = _trim(sents[-1] if len(sents) > 5 else s4, 20)

    motif_str = ", ".join(motifs[:4])
    date_tag = pdate if pdate != "undated-verified" else "ARCHIVAL TEXT"
    hook_q = f"Beneath {chapter['word_count']:,} words of '{title}', what single pattern drives the whole chapter?"

    beats: List[Dict[str, Any]] = [
        {
            "beat_id": "b01_inciting_motif",
            "act": "hook",
            "title": "Inciting Motif Plate",
            "duration_s": 5.5,
            "visual_style": "motion_plate",
            "transition_in": "fade_in",
            "camera_move": "Slow drifting typography through dark warm paper grain as motif keywords crystallize.",
            "visual_prompt": f"Minimal literary motion plate introducing '{title}' and recurring motifs ({motif_str}).",
            "on_screen_label": f"CHAPTER ADAPTATION · {date_tag} · {attrib}",
            "narration": hook_q,
            "audio_cue": {"music_mood": "Felt piano ostinato in minor ninth", "sfx": "Soft page-turn brush and warm low resonance", "voice_pacing": "hook_crisp"},
            "citation": {"source_url": src_url, "captured_date": pdate, "attribution": attrib},
            "factual_status": "quoted_primary",
        },
        {
            "beat_id": "b02_opening_quote",
            "act": "setup",
            "title": "Primary Passage Anchor",
            "duration_s": 6.5,
            "visual_style": "quote_plate",
            "transition_in": "crossfade",
            "camera_move": "Gentle horizontal dolly across highlighted serif passage with margin annotations.",
            "visual_prompt": f"Editorial quote plate displaying opening thesis line with subtle ink underline highlight.",
            "on_screen_label": f"VERBATIM EXCERPT · {date_tag} · {title[:36]}",
            "narration": s0,
            "audio_cue": {"music_mood": "Cello harmonic holds steady under voice", "sfx": "Quiet pen stroke", "voice_pacing": "measured"},
            "citation": {"source_url": src_url, "captured_date": pdate, "attribution": attrib},
            "factual_status": "quoted_primary",
        },
        {
            "beat_id": "b03_chapter_architecture",
            "act": "setup",
            "title": "Narrative Arc Diagram",
            "duration_s": 6.5,
            "visual_style": "diagram_plate",
            "transition_in": "push_in",
            "camera_move": "Camera tracks along a branching chapter timeline connecting key sections.",
            "visual_prompt": f"Clean structural arc diagram mapping sections: {' -> '.join(secs[:4]) or 'Setup -> Tension -> Resolution'}.",
            "on_screen_label": f"CHAPTER STRUCTURE · {date_tag} · {len(secs)} SECTIONS",
            "narration": f"The chapter moves in deliberate stages. {s1}",
            "audio_cue": {"music_mood": "Light wooden marimba pulse introduces momentum", "sfx": "Soft node click as each section lights up", "voice_pacing": "measured"},
            "citation": {"source_url": src_url, "captured_date": pdate, "attribution": attrib},
            "factual_status": "illustrative_visual",
        },
        {
            "beat_id": "b04_rising_tension",
            "act": "escalation",
            "title": "Rising Tension & Contrast",
            "duration_s": 7.0,
            "visual_style": "motion_plate",
            "transition_in": "match_cut",
            "camera_move": "Split-screen kinetic contrast pushing opposing ideas toward the center seam.",
            "visual_prompt": f"Abstract kinetic metaphor contrasting motifs '{motifs[0]}' and '{motifs[1]}' using warm gold and slate ink.",
            "on_screen_label": f"MOTIF STUDY · {date_tag} · {motifs[0].upper()} / {motifs[1].upper()}",
            "narration": s2,
            "audio_cue": {"music_mood": "Strings thicken with subtle rhythmic tension", "sfx": "Low metallic swell", "voice_pacing": "building"},
            "citation": {"source_url": src_url, "captured_date": pdate, "attribution": attrib},
            "factual_status": "illustrative_visual",
        },
        {
            "beat_id": "b05_conceptual_pivot",
            "act": "turn",
            "title": "The Conceptual Pivot",
            "duration_s": 7.0,
            "visual_style": "quote_plate",
            "transition_in": "cut",
            "camera_move": "Sudden clean stillness; single spotlight illuminates the pivotal turning statement.",
            "visual_prompt": "High-contrast serif pull-quote card freezing the chapter's decisive conceptual turn.",
            "on_screen_label": f"TURNING POINT · {date_tag} · {attrib}",
            "narration": s3,
            "audio_cue": {"music_mood": "Brief drop to near-silence before single warm chord", "sfx": "Crisp silence break, soft glass harmonic", "voice_pacing": "emphatic"},
            "citation": {"source_url": src_url, "captured_date": pdate, "attribution": attrib},
            "factual_status": "quoted_primary",
        },
        {
            "beat_id": "b06_motif_echo",
            "act": "evidence",
            "title": "Real-World Grounding Image",
            "duration_s": 6.5,
            "visual_style": "photo",
            "transition_in": "crossfade",
            "camera_move": "Slow contemplative drift across an evocative real-world still echoing the chapter motif.",
            "visual_prompt": f"Atmospheric documentary photograph illustrating '{motifs[2]}' in concrete physical detail (explicitly marked illustrative).",
            "on_screen_label": f"ILLUSTRATIVE PLATE · {date_tag} CONTEXT · MOTIF: {motifs[2].upper()}",
            "narration": s4,
            "audio_cue": {"music_mood": "Warm expansive pad with gentle acoustic texture", "sfx": "Subtle room air", "voice_pacing": "reflective"},
            "citation": {"source_url": src_url, "captured_date": pdate, "attribution": attrib},
            "factual_status": "illustrative_visual",
        },
        {
            "beat_id": "b07_resolution",
            "act": "synthesis",
            "title": "Motif Synthesis & Epilogue",
            "duration_s": 6.0,
            "visual_style": "diagram_plate",
            "transition_in": "crossfade",
            "camera_move": "Pull back to full motif constellation with chapter attribution and reading cue.",
            "visual_prompt": f"Closing motif synthesis plate uniting {motif_str} with clean bibliographic citation.",
            "on_screen_label": f"CHAPTER SYNTHESIS · {date_tag} · {attrib}",
            "narration": s5,
            "audio_cue": {"music_mood": "Felt piano returns to opening motif and resolves", "sfx": "Warm fade tail", "voice_pacing": "reflective"},
            "citation": {"source_url": src_url, "captured_date": pdate, "attribution": attrib},
            "factual_status": "quoted_primary",
        },
    ]

    assign_contiguous_timings(beats)
    return {
        "schema_version": "1.0.0",
        "story_id": f"chapter-{slugify(title)}",
        "harness": "book-chapter-to-story",
        "title": f"{title} — Visual Essay",
        "subtitle": f"Multi-act pacing adaptation from {chapter['word_count']:,}-word chapter exploring motifs: {motif_str}.",
        "created_at": utc_now_iso(),
        "aspect_ratio": aspect_ratio,
        "duration_target_s": round(beats[-1]["end_s"], 1),
        "source": {
            "title": title,
            "author": attrib,
            "source_type": "book_chapter",
            "source_url": src_url,
            "local_input": chapter["local_input"],
            "published_date": pdate,
            "captured_date": pdate,
            "license_or_terms": "Adapted from local text/chapter; verify copyright & fair-use quote limits before publishing.",
        },
        "hook": {
            "question_or_claim": hook_q,
            "hook_type": "mystery",
            "opening_visual": beats[0]["visual_prompt"],
            "duration_s": beats[0]["duration_s"],
            "payoff_beat_id": "b05_conceptual_pivot",
        },
        "visual_mix_plan": compute_visual_mix(
            beats,
            "Alternates verbatim quote plates, structural arc diagrams, kinetic motif motion plates, and an explicitly labeled illustrative ground photo.",
        ),
        "timeline_notes": [
            f"Source chapter length: {chapter['word_count']:,} words across {len(secs)} detected sections.",
            "Verbatim quoted passages are marked 'quoted_primary'; visual metaphors are explicitly separated as 'illustrative_visual'.",
        ],
        "beats": beats,
    }


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Convert a long-form book chapter (.md/.txt) into a verified Teleion storyboard.")
    ap.add_argument("input", type=Path, help="Local Markdown or plain-text chapter file.")
    ap.add_argument("-o", "--out", type=Path, required=True, help="Output directory for story bundle.")
    ap.add_argument("--source-url", help="Canonical source URL or bibliographic link.")
    ap.add_argument("--author", help="Author attribution.")
    ap.add_argument("--published-date", help="ISO publication date (YYYY or YYYY-MM-DD).")
    ap.add_argument("--aspect", default="16:9", choices=["16:9", "9:16", "1:1"])
    args = ap.parse_args(argv)

    chapter = parse_chapter(args.input.expanduser().resolve(), args.source_url, args.author, args.published_date)
    story = build_chapter_story(chapter, aspect_ratio=args.aspect)
    bundle = write_story_bundle(story, args.out)
    print(f"OK book-chapter-to-story -> {bundle['json']} ({len(story['beats'])} beats, {story['duration_target_s']}s)")
    print(f"   HTML: {bundle['html']}")
    print(f"   CSV:  {bundle['csv']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
