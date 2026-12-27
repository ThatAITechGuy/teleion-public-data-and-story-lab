#!/usr/bin/env python3
"""book-chapter-to-story: Convert a book chapter (plain text / Project Gutenberg) into an episode storyboard."""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.exporter import export_story_package
from core.hooks import generate_hooks
from core.narration import estimate_spoken_seconds
from core.provenance import (
    extract_dates,
    extract_numbers,
    locate_anchor,
    make_provenance,
    normalize_ws,
    utc_now_iso,
)
from core.schema import (
    AudioCue,
    Beat,
    LowerThird,
    Shot,
    StoryPackage,
    VerifiedClaim,
    VisualAsset,
)
from core.storyboard import allocate_shot_timings

_STOP_NAMES = {
    "The", "And", "But", "For", "That", "This", "With", "From", "Then", "There", "Here",
    "When", "What", "Which", "Where", "Why", "How", "Now", "You", "Your", "His", "Her",
    "Our", "Their", "One", "Two", "Three", "Four", "Chapter", "Project", "Gutenberg",
    "Well", "Yes", "No", "Sir", "Wait", "Look", "Suppose", "Because", "Indeed", "Perhaps",
    "Really", "Certainly", "Surely", "Still", "Yet", "After", "Before", "About", "Into",
    "Over", "Under", "Again", "First", "Second", "Third", "Fourth", "Time", "Space",
}

_SENSORY_LEXICON: Dict[str, Tuple[str, str, str]] = {
    "fire|flame|glow|bright|lamp|light|candle|incandescent|glitter|shone|spark": (
        "Warm tungsten candlelight and specular brass highlights",
        "Low fireplace crackle and subtle glass resonance",
        "Warm Chiaroscuro",
    ),
    "dark|shadow|night|black|gloom|mist|fog|dim|blind|void": (
        "Deep silhouette framing with narrow rim light cutting the gloom",
        "Hushed low cello drone with distant room echo",
        "Noir Suspense",
    ),
    "machine|brass|ivory|nickel|quartz|clock|wheel|lever|crystal|metal|glass": (
        "Macro tabletop tracking shot gliding across brushed metal and crystal lenses",
        "Delicate mechanical ticking, brass click, and crystalline hum",
        "Tactile Precision",
    ),
    "dimension|geometry|cube|line|plane|space|fourth|future|past|century|years|speed": (
        "Abstract graphic-match overlay blending physical room with luminous geometric axes",
        "Harmonic synth shimmer expanding gently into stereo space",
        "Conceptual Wonder",
    ),
    "sea|ocean|wave|water|ship|deep|storm|wind|rain|thunder|coast": (
        "Sweeping kinetic horizon move with misty atmospheric depth",
        "Rolling swell, wind shear, and hull timber creak",
        "Elemental Scale",
    ),
}

_TENSION_WORDS = re.compile(
    r"\b(sudden|suddenly|impossible|absurd|strange|vanished|disappeared|cry|cried|shout|shock|"
    r"fear|dread|dark|danger|secret|mystery|experiment|argue|objected|contradict|never|dead|ghost|"
    r"fire|explode|crash|storm|monster|abyss|machine|dimension|paradox|startled|silence)\b",
    re.I,
)


def _strip_gutenberg(text: str) -> Tuple[str, Dict[str, str]]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    meta: Dict[str, str] = {}
    head = text[:5000]
    m_title = re.search(r"(?im)^Title:\s*(.+)$", head)
    m_author = re.search(r"(?im)^Author:\s*(.+)$", head)
    m_rel = re.search(r"(?im)^Release date:\s*([^\[\n]+)", head)
    if m_title:
        meta["book_title"] = m_title.group(1).strip()
    if m_author:
        meta["author"] = m_author.group(1).strip()
    if m_rel:
        meta["release_date"] = m_rel.group(1).strip()

    start_m = re.search(r"\*\*\*\s*START OF (?:THE|THIS) PROJECT GUTENBERG EBOOK.*?\*\*\*", text, re.I)
    end_m = re.search(r"\*\*\*\s*END OF (?:THE|THIS) PROJECT GUTENBERG EBOOK", text, re.I)
    body = text[start_m.end():end_m.start() if end_m else len(text)] if start_m else text
    return body.strip(), meta


def _roman(n: int) -> str:
    vals = [(10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
    out = ""
    for v, s in vals:
        while n >= v:
            out += s
            n -= v
    return out


def _extract_chapter(body: str, chapter_num: int) -> Tuple[str, str]:
    """Extract a requested chapter cleanly, skipping short Table of Contents listings."""
    rom = _roman(chapter_num)
    next_rom = _roman(chapter_num + 1)

    # Match standalone chapter heading lines (e.g. 'I.', 'CHAPTER I', 'Chapter 1', 'I.\nIntroduction')
    heading_re = re.compile(
        rf"(?m)^[ \t]*(?:(?:CHAPTER|PART)\s+(?:{chapter_num}|{rom})\b[^\n]*|(?:{rom})\.(?:[ \t]+[^\n]+)?)[ \t]*$"
    )
    matches = list(heading_re.finditer(body))
    if not matches:
        first_line = next((ln.strip() for ln in body.splitlines() if ln.strip()), f"Chapter {chapter_num}")
        return first_line[:80], body[:18000].strip()

    next_re = re.compile(
        rf"(?m)^[ \t]*(?:(?:CHAPTER|PART)\s+(?:{chapter_num + 1}|{next_rom})\b[^\n]*|(?:{next_rom})\.(?:[ \t]+[^\n]+)?)[ \t]*$"
    )
    best_title = f"Chapter {chapter_num}"
    best_text = ""
    for m in matches:
        after = body[m.end():]
        nm = next_re.search(after)
        chunk = after[:nm.start()].strip() if nm else after[:20000].strip()
        if len(chunk) > len(best_text):
            head_str = normalize_ws(m.group(0))
            # Check if the first short line of chunk is a chapter subtitle (e.g. "Introduction")
            chunk_lines = chunk.splitlines()
            if chunk_lines and 3 <= len(chunk_lines[0].strip()) <= 50 and not chunk_lines[0].strip().endswith("."):
                sub = chunk_lines[0].strip()
                head_str = f"Chapter {rom} — {sub}" if head_str == f"{rom}." else f"{head_str} {sub}"
                chunk = "\n".join(chunk_lines[1:]).strip()
            best_title = head_str
            best_text = chunk
    return best_title, best_text


def _extract_characters(text: str) -> List[str]:
    counts: Counter[str] = Counter()
    # Multi-word capitalized epithets (e.g. "Time Traveller", "Medical Man", "Provincial Mayor")
    for m in re.finditer(r"\b([A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,}){1,2})\b", text):
        cand = m.group(1)
        words = cand.split()
        if words[0] in (_STOP_NAMES - {"Time", "Space"}):
            continue
        counts[cand] += 2
    # Single capitalized proper nouns inside text (excluding sentence starts heuristically)
    for m in re.finditer(r"(?<=[a-z,;:]\s)([A-Z][a-z]{3,})\b", text):
        w = m.group(1)
        if w not in _STOP_NAMES and not any(w in k for k in counts):
            counts[w] += 1
    return [name for name, c in counts.most_common(6) if c >= 2] or ["Narrator"]


def _scene_visual_and_audio(text: str) -> Tuple[str, str, str]:
    low = text.lower()
    for pattern, (vis, aud, mood) in _SENSORY_LEXICON.items():
        if re.search(pattern, low):
            return vis, aud, mood
    return (
        "Measured dolly tracking shot framing speaker reactions in warm natural light",
        "Intimate room tone with understated chamber strings",
        "Reflective Drama",
    )


def _compute_tension(text: str) -> float:
    words = re.findall(r"\b\w+\b", text)
    wc = max(1, len(words))
    exclam = text.count("!") + text.count("?") * 0.7
    quotes = text.count("“") + text.count('"') / 2.0
    lex = len(_TENSION_WORDS.findall(text))
    raw = 0.28 + min(0.28, (exclam / (wc / 50.0)) * 0.08) + min(0.22, (lex / (wc / 60.0)) * 0.09) + min(0.18, (quotes / 6.0) * 0.14)
    return round(min(0.96, max(0.25, raw)), 2)


def _best_quote_or_sentence(text: str) -> str:
    # Prefer vivid quoted dialogue if present
    quotes = re.findall(r"[“\"]([^”\"]{32,180})[”\"]", text)
    if quotes:
        return normalize_ws(quotes[0])
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", normalize_ws(text)) if 40 <= len(s.strip()) <= 200]
    return sents[0] if sents else normalize_ws(text)[:180]


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:48] or "book-chapter"


def build_book_chapter_story(
    raw_bytes: bytes,
    source_path: str,
    chapter_num: int = 1,
    source_url: str = "",
    source_license: str = "Public Domain (Project Gutenberg)",
) -> Tuple[StoryPackage, str]:
    raw_text = raw_bytes.decode("utf-8", errors="replace")
    body, meta = _strip_gutenberg(raw_text)
    book_title = meta.get("book_title") or Path(source_path).stem.replace("_", " ").title()
    author = meta.get("author") or "Public Domain Author"
    chapter_heading, chapter_text = _extract_chapter(body, chapter_num)

    # Split chapter into clean paragraphs
    raw_paras = [normalize_ws(p) for p in re.split(r"\n\s*\n+", chapter_text) if len(normalize_ws(p)) >= 30]
    if not raw_paras:
        raw_paras = [normalize_ws(chapter_text)[:500]]

    canonical_body = "\n\n".join(raw_paras)
    cast = _extract_characters(canonical_body)

    # Partition chapter paragraphs into 6–8 sequential narrative scenes
    num_scenes = min(7, max(4, len(raw_paras) // 3)) if len(raw_paras) >= 8 else max(4, min(6, len(raw_paras)))
    scenes: List[Tuple[int, int, str]] = []
    for i in range(num_scenes):
        lo = (i * len(raw_paras)) // num_scenes
        hi = ((i + 1) * len(raw_paras)) // num_scenes
        if hi <= lo:
            hi = min(len(raw_paras), lo + 1)
        seg = "\n\n".join(raw_paras[lo:hi])
        scenes.append((lo + 1, hi, seg))

    phases = ["hook", "setup", "escalation", "pivot", "proof", "climax", "resolution"]
    scene_labels = [
        "Opening Atmosphere",
        "Introducing the Cast",
        "The Premise Unfolds",
        "Rising Skepticism",
        "Demonstration & Proof",
        "Turning Point",
        "Episode Cliffhanger",
    ]

    claims: List[VerifiedClaim] = []
    beats: List[Beat] = []
    shots: List[Shot] = []

    for idx, (p_lo, p_hi, seg) in enumerate(scenes):
        cid = f"C-{idx + 1:02d}"
        bid = f"B-{idx + 1:02d}"
        excerpt = _best_quote_or_sentence(seg)
        anchor = locate_anchor(
            canonical_body,
            excerpt,
            source_id=_slug(book_title),
            locator=f"Ch. {chapter_num}, ¶{p_lo}–{p_hi}",
            url=source_url,
        )
        is_dialogue = any(q in seg for q in ('"', "“")) and excerpt in seg
        claims.append(
            VerifiedClaim(
                claim_id=cid,
                text=excerpt,
                category="quote" if is_dialogue else "scene",
                anchor=anchor,
                numeric_values=extract_numbers(excerpt),
                date_mentions=extract_dates(excerpt),
                verified=True,
            )
        )

        tension = _compute_tension(seg)
        vis_meta, aud_meta, mood = _scene_visual_and_audio(seg)
        scene_chars = [c for c in cast if c in seg][:3] or cast[:2]
        phase = phases[min(idx, len(phases) - 1)]
        label = scene_labels[min(idx, len(scene_labels) - 1)]

        beats.append(
            Beat(
                beat_id=bid,
                phase=phase,
                title=label,
                summary=f"{mood}: {excerpt[:120]}",
                target_duration_s=6.5,
                tension_score=tension,
                claim_ids=[cid],
            )
        )

        cam_moves = [
            "Slow atmospheric crane-in",
            "Over-the-shoulder two-shot",
            "Tabletop macro glide",
            "Tight reaction push-in",
            "360° reveal around focal prop",
            "Handheld tension drift",
            "Slow pull-back to silhouette",
        ]
        lt = (
            LowerThird(
                line1=f"{book_title} — {chapter_heading}",
                line2=f"By {author} · Cast: {', '.join(scene_chars)}",
                date_label=f"Ch. {chapter_num} · Scene {idx + 1}",
                source_credit=f"{author} ({source_license})",
                style="literary",
            )
            if idx in (0, 3, len(scenes) - 1)
            else None
        )
        shots.append(
            Shot(
                shot_number=idx + 1,
                beat_id=bid,
                label=label,
                in_s=0.0,
                out_s=0.0,
                duration_s=estimate_spoken_seconds(excerpt, wpm=138.0, pad_s=1.4),
                camera_move=cam_moves[idx % len(cam_moves)],
                visual_treatment=vis_meta,
                action=f"Stage {', '.join(scene_chars)} in {mood.lower()} lighting; mirror pacing tension ({int(tension * 100)}%).",
                narration=excerpt,
                sound_cues=[
                    f"Ambience: {aud_meta}",
                    f"Voice direction: {'dramatic character read' if is_dialogue else 'measured literary narrator'}",
                ],
                lower_third=lt,
                claim_ids=[cid],
                metadata={"tension": tension, "mood": mood, "characters": scene_chars},
            )
        )

    hooks = generate_hooks(f"{book_title} ({chapter_heading})", claims, medium="book")
    # Update shot 1 opener metadata without breaking claim anchor
    total_dur = allocate_shot_timings(shots, wpm=138.0)

    audio_map = [
        AudioCue("ambience", 0.0, total_dur, f"Continuous chapter room-tone bed matched to {book_title}", -24.0),
        AudioCue("music", 0.0, shots[min(2, len(shots) - 1)].out_s, "Chamber strings motif establishing literary world", -18.0),
        AudioCue(
            "music",
            shots[len(shots) // 2].in_s,
            max(4.0, total_dur - shots[len(shots) // 2].in_s),
            "Rising harmonic tension into chapter turning point",
            -16.0,
        ),
    ]

    prov = make_provenance(
        source_path=source_path,
        source_url=source_url,
        source_bytes=raw_bytes,
        source_license=source_license,
        attribution=f"{book_title} by {author} ({chapter_heading})",
    )

    package = StoryPackage(
        harness="book-chapter-to-story",
        story_id=f"book-{_slug(book_title)}-ch{chapter_num}",
        title=f"{book_title}: {chapter_heading}",
        subtitle=f"Chapter-to-Episode Storyboard · Cast: {', '.join(cast[:4])}",
        logline=f"Screen adaptation blueprint for {book_title} ({chapter_heading}) by {author}, extracting {len(scenes)} dramatic scenes, tension curve, visual metaphors, and voice/ambient map.",
        source_title=f"{book_title} by {author}",
        generated_at=utc_now_iso(),
        total_duration_s=total_dur,
        hooks=hooks,
        beats=beats,
        claims=claims,
        shots=shots,
        audio_map=audio_map,
        assets=[
            VisualAsset(
                asset_id="A-01",
                kind="svg_frame",
                path_or_url=source_url or source_path,
                caption=f"Public-domain source text: {book_title}",
                credit=author,
                license=source_license,
            )
        ],
        provenance=prov,
        metadata={"author": author, "chapter": chapter_num, "chapter_heading": chapter_heading, "characters": cast},
    )
    return package, canonical_body


def run_cli(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Convert a book chapter (TXT / Project Gutenberg) into a StoryPackage.")
    ap.add_argument("--input", required=True, help="Path to local book/chapter text file")
    ap.add_argument("--out", required=True, help="Output directory")
    ap.add_argument("--chapter", type=int, default=1, help="Chapter number to extract (default: 1)")
    ap.add_argument("--source-url", default="", help="Canonical public-domain source URL")
    ap.add_argument("--license", default="Public Domain (Project Gutenberg)", help="Source license")
    args = ap.parse_args(argv)

    p = Path(args.input).resolve()
    pkg, canonical_body = build_book_chapter_story(
        raw_bytes=p.read_bytes(),
        source_path=str(p),
        chapter_num=args.chapter,
        source_url=args.source_url,
        source_license=args.license,
    )
    summary = export_story_package(pkg, Path(args.out), source_text=canonical_body)
    print(
        f"[book-chapter-to-story] {summary['story_id']} -> {summary['out_dir']} "
        f"({summary['shots']} shots, {summary['duration_s']}s, "
        f"{summary['provenance']['verified_claims']}/{summary['provenance']['total_claims']} verified)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(run_cli())
