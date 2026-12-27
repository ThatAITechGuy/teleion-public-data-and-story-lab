#!/usr/bin/env python3
"""Article-to-Story Harness (URL / HTML / Markdown / Plain Text -> Verified StoryPackage).

Usage:
    python3 article_to_story.py <input_path_or_url> --out <output_dir> [--slug <name>] [--title <override>]
"""
from __future__ import annotations

import argparse
import re
import urllib.request
from pathlib import Path

from core import (
    ShotBeat,
    StoryPackage,
    clean_html_to_text,
    extract_dated_facts,
    extract_quotes,
    split_sentences,
    truncate_words,
    utc_now,
    write_story_package,
)


def load_article_input(src: str) -> tuple[str, dict[str, str], list[str], str]:
    """Load HTML, Markdown, plain text, or live HTTPS URL into (title, meta, paragraphs, source_ref)."""
    if src.startswith("https://") or src.startswith("http://"):
        req = urllib.request.Request(src, headers={"User-Agent": "TeleionStoryHarness/1.0"})
        with urllib.request.urlopen(req, timeout=25) as r:
            raw = r.read().decode("utf-8", errors="replace")
        title, meta, paras = clean_html_to_text(raw)
        return title, meta, paras, src

    path = Path(src).expanduser().resolve()
    raw = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() in (".html", ".htm"):
        title, meta, paras = clean_html_to_text(raw)
        return title, meta, paras, str(path)

    # Markdown or plain text
    lines = raw.splitlines()
    title = ""
    paras: list[str] = []
    buf: list[str] = []
    for ln in lines:
        s = ln.strip()
        if not title and s.startswith("# "):
            title = s[2:].strip()
            continue
        if not s:
            if buf:
                joined = re.sub(r"[`*_#>]", "", " ".join(buf)).strip()
                if len(joined) >= 30:
                    paras.append(joined)
                buf = []
        else:
            buf.append(s)
    if buf:
        joined = re.sub(r"[`*_#>]", "", " ".join(buf)).strip()
        if len(joined) >= 30:
            paras.append(joined)
    return title or path.stem.replace("_", " ").title(), {}, paras, str(path)


def build_article_story(src: str, out_dir: Path, slug: str | None = None, title_override: str | None = None) -> Path:
    raw_title, meta, paras, source_ref = load_article_input(src)
    title = (title_override or raw_title or "Documentary Article").split(" - ")[0].strip()
    slug = slug or re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:36] or "article"

    facts = extract_dated_facts(paras, limit=8)
    quotes = extract_quotes(paras, limit=5)
    all_sents = [s for p in paras for s in split_sentences(p)]
    lead_desc = meta.get("description") or meta.get("og:description") or (all_sents[0] if all_sents else title)
    pub_date = meta.get("article:published_time", "")[:10] or (facts[0]["date"] if facts else "Verified Source")

    # Build 3 distinct editorial hook variants grounded exclusively in extracted text
    top_fact = facts[0]["statement"] if facts else lead_desc
    metric_fact = next((f["statement"] for f in facts if f["metric"]), top_fact)
    hooks = [
        {
            "angle": "Quantitative Shock",
            "line": truncate_words(metric_fact, 26),
        },
        {
            "angle": "Documentary Lead",
            "line": truncate_words(lead_desc, 26),
        },
        {
            "angle": "Dated Turning Point",
            "line": f"By {pub_date}, the evidence became unmistakable: {truncate_words(top_fact, 20)}",
        },
    ]

    # Pick numeric bars for SVG chart from extracted metrics if available
    chart_bars = []
    for f in facts:
        if f["metric"]:
            num_m = re.search(r"(\d[\d,\.]*)", f["metric"])
            if num_m:
                val = float(num_m.group(1).replace(",", ""))
                chart_bars.append({
                    "label": truncate_words(f["statement"], 5),
                    "value": min(val, 10000.0) if val > 0 else 1.0,
                    "display": f["metric"],
                })
        if len(chart_bars) >= 4:
            break
    if not chart_bars:
        chart_bars = [
            {"label": "Paragraphs Analyzed", "value": max(1, len(paras)), "display": f"{len(paras)} paras"},
            {"label": "Verified Facts", "value": max(1, len(facts)), "display": f"{len(facts)} dated/metric"},
            {"label": "Direct Quotes", "value": max(1, len(quotes)), "display": f"{len(quotes)} quotes"},
        ]

    # Assemble 6-beat documentary narrative structure (42 seconds total)
    f0 = facts[0]["statement"] if len(facts) > 0 else lead_desc
    f1 = facts[1]["statement"] if len(facts) > 1 else (all_sents[min(2, len(all_sents) - 1)] if all_sents else f0)
    f2 = facts[2]["statement"] if len(facts) > 2 else (all_sents[min(4, len(all_sents) - 1)] if all_sents else f1)
    f3 = facts[3]["statement"] if len(facts) > 3 else (all_sents[min(6, len(all_sents) - 1)] if all_sents else f2)
    q0 = quotes[0] if quotes else f2

    beats = [
        ShotBeat(
            number=1, in_s=0.0, out_s=6.5, phase="Hook", visual_type="hook",
            label="Cold Open · Primary Claim",
            headline=truncate_words(title, 7),
            visual_direction="Full-bleed editorial establishing shot with clean date stamp and kinetic lower-third metric reveal.",
            narration=hooks[0]["line"],
            audio_cue="Subtle low documentary pulse enters (-18 dB), crisp transition breath at 00:06.2.",
            source_attribution=f"{title} ({pub_date}) — {source_ref}",
            diagram_data={"callout": hooks[0]["line"], "tension_curve": [0.45, 0.62, 0.78, 0.90, 0.72, 0.55]},
            tension=0.68,
        ),
        ShotBeat(
            number=2, in_s=6.5, out_s=13.5, phase="Context", visual_type="map_zoom",
            label="Geographic & Historical Frame",
            headline="Setting the Scale",
            visual_direction="Map-to-ground zoom locating the setting described in the article with calibrated distance scale.",
            narration=truncate_words(f0, 28),
            audio_cue="Warm harmonic pad opens underneath narration; subtle aerial wind texture.",
            source_attribution=f"Verified dated context ({facts[0]['date'] if facts else pub_date})",
            diagram_data={"coords": title.upper()[:28], "span": "Regional → Site Scale"},
            tension=0.58,
        ),
        ShotBeat(
            number=3, in_s=13.5, out_s=21.0, phase="Evidence", visual_type="metric_chart",
            label="Verified Quantitative Evidence",
            headline="What the Numbers Show",
            visual_direction="Animated horizontal bar comparison plotting verified source figures with direct citation footnote.",
            narration=truncate_words(f1, 28),
            audio_cue="Soft rhythmic marimba/glass pulse underscores quantitative comparison.",
            source_attribution=f"Metrics extracted verbatim from {source_ref}",
            diagram_data={"chart_title": "SOURCE-VERIFIED FIGURES", "bars": chart_bars},
            tension=0.78,
        ),
        ShotBeat(
            number=4, in_s=21.0, out_s=28.5, phase="Mechanism", visual_type="diagram",
            label="Cause & System Diagram",
            headline="Why It Happened",
            visual_direction="Clean step-by-step causal diagram connecting drivers to observed outcomes.",
            narration=truncate_words(f2, 28),
            audio_cue="Score swells gently as causal links draw on screen.",
            source_attribution=f"Causal synthesis from {title}",
            diagram_data={
                "diagram_title": "CAUSAL MECHANISM PLAN",
                "nodes": [
                    truncate_words(lead_desc, 6),
                    truncate_words(f0, 6),
                    truncate_words(f1, 6),
                    truncate_words(f2, 6),
                ],
            },
            tension=0.88,
        ),
        ShotBeat(
            number=5, in_s=28.5, out_s=35.5, phase="Human / Archival Voice", visual_type="quote_card",
            label="Direct Evidence & Stakes",
            headline="Stakes on the Ground",
            visual_direction="High-contrast documentary highlight card foregrounding primary statement or direct quote.",
            narration=truncate_words(q0, 28),
            audio_cue="Backing bed drops to solo string resonance for clear vocal intimacy.",
            source_attribution=f"Primary text — {title} ({pub_date})",
            diagram_data={"callout": truncate_words(q0, 22), "tension_curve": [0.55, 0.70, 0.85, 0.94, 0.78, 0.50]},
            tension=0.82,
        ),
        ShotBeat(
            number=6, in_s=35.5, out_s=42.0, phase="Resolution", visual_type="outro",
            label="Closing Implication & Provenance",
            headline="What to Watch Next",
            visual_direction="Clean provenance credit slate listing primary publication date, URL, and verification notes.",
            narration=truncate_words(f3, 25),
            audio_cue="Final chord resolves cleanly to silence (-16 LUFS mastered target).",
            source_attribution=f"Full attribution: {source_ref}",
            diagram_data={"callout": f"Published: {pub_date} · {len(facts)} verified facts logged", "tension_curve": [0.45, 0.62, 0.78, 0.90, 0.72, 0.42]},
            tension=0.45,
        ),
    ]

    pkg = StoryPackage(
        harness="article-to-story",
        slug=slug,
        title=title,
        subtitle=truncate_words(lead_desc, 34),
        source_ref=source_ref,
        source_type="Article / Essay",
        accent_hex="#f5b041",
        created_utc=utc_now(),
        duration_s=42.0,
        hooks=hooks,
        verified_facts=facts,
        quotes=quotes,
        beats=beats,
        audio_plan={
            "narration_wpm": 165,
            "backing_mood": "Documentary editorial pulse (minor/modal)",
            "target_lufs": -16.0,
            "true_peak_dbtp_max": -1.5,
        },
        render_manifest={
            "resolution": [1920, 1080],
            "fps": 24,
            "codec": "H.264 High / yuv420p / bt709 / AAC-LC 48kHz stereo",
            "qa_validator": "../publish/src/check.py",
            "visual_pipeline": "Hybrid 3D map-to-ground + SVG/PIL motion graphics + archival stills",
        },
        extras={"published_date": pub_date, "paragraph_count": len(paras)},
    )
    return write_story_package(pkg, out_dir)


def main():
    ap = argparse.ArgumentParser(description="Convert a web article, HTML, or Markdown file into a verified StoryPackage.")
    ap.add_argument("input", help="Path to local HTML/MD/TXT file or live HTTPS URL")
    ap.add_argument("--out", required=True, type=Path, help="Output directory for StoryPackage bundle")
    ap.add_argument("--slug", help="Optional output slug")
    ap.add_argument("--title", help="Optional title override")
    args = ap.parse_args()
    board = build_article_story(args.input, args.out, slug=args.slug, title_override=args.title)
    print(f"[article-to-story] Built interactive storyboard -> {board}")


if __name__ == "__main__":
    main()
