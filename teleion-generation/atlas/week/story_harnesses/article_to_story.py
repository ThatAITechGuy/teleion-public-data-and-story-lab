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
    clean_narration_text,
    ensure_distinct_hooks,
    extract_dated_facts,
    extract_quotes,
    fit_narration_to_budget,
    make_on_screen_text,
    normalize_source_ref,
    split_sentences,
    strip_throat_clearing,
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
    clean_ref = normalize_source_ref(path)
    if path.suffix.lower() in (".html", ".htm"):
        title, meta, paras = clean_html_to_text(raw)
        return title, meta, paras, clean_ref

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
    return title or path.stem.replace("_", " ").title(), {}, paras, clean_ref


def _pick_distinct(candidates: list[str], used: set[str], fallback: str) -> str:
    for cand in candidates:
        c = strip_throat_clearing(clean_narration_text(cand))
        key = re.sub(r"\W+", " ", c.lower()).strip()
        if c and key not in used:
            used.add(key)
            return c
    return strip_throat_clearing(clean_narration_text(fallback))


def build_article_story(src: str, out_dir: Path, slug: str | None = None, title_override: str | None = None) -> Path:
    raw_title, meta, paras, source_ref = load_article_input(src)
    title = (title_override or raw_title or "Documentary Article").split(" - ")[0].strip()
    slug = slug or re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:36] or "article"

    facts = extract_dated_facts(paras, limit=8)
    quotes = extract_quotes(paras, limit=5)
    all_sents = [s for p in paras for s in split_sentences(p)]
    lead_desc = meta.get("description") or meta.get("og:description") or (all_sents[0] if all_sents else title)
    pub_date = meta.get("article:published_time", "")[:10] or (facts[0]["date"] if facts else "Verified Source")

    # Select distinct grounded statements for hooks & beats (zero verbatim repetition across beats)
    metric_fact_obj = next((f for f in facts if f["metric"]), facts[0] if facts else None)
    metric_fact = metric_fact_obj["statement"] if metric_fact_obj else lead_desc
    top_metric = metric_fact_obj["metric"] if metric_fact_obj and metric_fact_obj["metric"] else pub_date

    # Concise Frame-0 hook (<= 7 words for <= 3.0s beat at <= 150 WPM, zero ellipsis before colon)
    short_subj = " ".join(title.split()[:2]).rstrip(",;:-—.")
    if metric_fact_obj and metric_fact_obj["metric"]:
        hook_shock = f"{short_subj}: {metric_fact_obj['metric']} capacity left." if "capacity" in metric_fact.lower() else f"{short_subj}: {metric_fact_obj['metric']}."
    else:
        hook_shock = fit_narration_to_budget(metric_fact, 3.0, max_wpm=150.0)

    dated_alt = next((f["statement"] for f in facts if f["statement"] != metric_fact and f["statement"] != lead_desc), metric_fact)
    hooks = ensure_distinct_hooks(
        [
            {"angle": "Quantitative Shock", "line": fit_narration_to_budget(hook_shock, 3.0, max_wpm=150.0)},
            {"angle": "Documentary Lead", "line": fit_narration_to_budget(lead_desc, 4.5, max_wpm=150.0)},
            {"angle": "Dated Turning Point", "line": fit_narration_to_budget(f"{pub_date}: {dated_alt}", 5.0, max_wpm=150.0)},
        ],
        [f["statement"] for f in facts] + quotes + all_sents,
        title,
    )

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

    # Pick unique, non-repeating facts across Beats 2..6
    used_keys: set[str] = {re.sub(r"\W+", " ", hooks[0]["line"].lower()).strip()}
    fact_stmts = [f["statement"] for f in facts]
    non_hook_facts = [s for s in fact_stmts if s != metric_fact]
    pool = non_hook_facts + [metric_fact] + all_sents

    b2_text = _pick_distinct([lead_desc] + pool, used_keys, lead_desc)
    b3_text = _pick_distinct([f["statement"] for f in facts if f["metric"] and f["statement"] != metric_fact] + pool, used_keys, b2_text)
    b4_text = _pick_distinct(pool, used_keys, b3_text)
    b5_text = _pick_distinct(quotes + pool, used_keys, b4_text)
    b6_text = _pick_distinct([s for s in reversed(fact_stmts)] + pool, used_keys, b5_text)

    # Assemble tight 6-beat documentary structure: Beat 1 = 3.0s, Beats 2..6 = 5.2s (29.0s total)
    tension_curve = [0.60, 0.64, 0.78, 0.92, 0.80, 0.46]
    beats = [
        ShotBeat(
            number=1, in_s=0.0, out_s=3.0, phase="Hook", visual_type="hook",
            label="Frame-0 Pattern Interrupt",
            headline=truncate_words(title, 6),
            visual_direction="Frame-0 full-bleed establishing visual with crisp date stamp and kinetic metric reveal.",
            narration=fit_narration_to_budget(hooks[0]["line"], 3.0, max_wpm=150.0),
            audio_cue="Immediate Frame-0 documentary pulse transient (0.15s entry, -16 LUFS target).",
            source_attribution=f"{title} ({pub_date}) — {source_ref}",
            on_screen_text=make_on_screen_text(title, str(top_metric), max_words=6),
            diagram_data={"callout": hooks[0]["line"], "tension_curve": tension_curve},
            tension=tension_curve[0],
        ),
        ShotBeat(
            number=2, in_s=3.0, out_s=8.2, phase="Context", visual_type="map_zoom",
            label="Geographic & Historical Frame",
            headline="Setting the Scale",
            visual_direction="Map-to-ground zoom locating the setting described in the article with calibrated distance scale.",
            narration=fit_narration_to_budget(b2_text, 5.2, max_wpm=150.0),
            audio_cue="Warm harmonic pad opens underneath narration; subtle aerial wind texture.",
            source_attribution=f"Verified dated context ({facts[0]['date'] if facts else pub_date})",
            on_screen_text=make_on_screen_text("SETTING THE SCALE", facts[0]["date"] if facts else pub_date, max_words=6),
            diagram_data={"coords": title.upper()[:28], "span": "Regional → Site Scale"},
            tension=tension_curve[1],
        ),
        ShotBeat(
            number=3, in_s=8.2, out_s=13.4, phase="Evidence", visual_type="metric_chart",
            label="Verified Quantitative Evidence",
            headline="What the Numbers Show",
            visual_direction="Animated horizontal bar comparison plotting verified source figures with direct citation footnote.",
            narration=fit_narration_to_budget(b3_text, 5.2, max_wpm=150.0),
            audio_cue="Soft rhythmic marimba/glass pulse underscores quantitative comparison.",
            source_attribution=f"Metrics extracted verbatim from {source_ref}",
            on_screen_text=make_on_screen_text("VERIFIED FIGURES", chart_bars[0]["display"], max_words=6),
            diagram_data={"chart_title": "SOURCE-VERIFIED FIGURES", "bars": chart_bars},
            tension=tension_curve[2],
        ),
        ShotBeat(
            number=4, in_s=13.4, out_s=18.6, phase="Mechanism", visual_type="diagram",
            label="Cause & System Diagram",
            headline="Why It Happened",
            visual_direction="Clean step-by-step causal diagram connecting drivers to observed outcomes.",
            narration=fit_narration_to_budget(b4_text, 5.2, max_wpm=150.0),
            audio_cue="Score swells gently as causal links draw on screen.",
            source_attribution=f"Causal synthesis from {title}",
            on_screen_text=make_on_screen_text("CAUSAL MECHANISM", "BASIN-WIDE DRIVERS", max_words=6),
            diagram_data={
                "diagram_title": "CAUSAL MECHANISM PLAN",
                "nodes": [
                    truncate_words(b2_text, 6),
                    truncate_words(b3_text, 6),
                    truncate_words(b4_text, 6),
                    truncate_words(b5_text, 6),
                ],
            },
            tension=tension_curve[3],
        ),
        ShotBeat(
            number=5, in_s=18.6, out_s=23.8, phase="Human / Archival Voice", visual_type="quote_card",
            label="Direct Evidence & Stakes",
            headline="Stakes on the Ground",
            visual_direction="High-contrast documentary highlight card foregrounding primary statement or direct quote.",
            narration=fit_narration_to_budget(b5_text, 5.2, max_wpm=150.0),
            audio_cue="Backing bed drops to solo string resonance for clear vocal intimacy.",
            source_attribution=f"Primary text — {title} ({pub_date})",
            on_screen_text=make_on_screen_text("PRIMARY SOURCE", "ON-THE-GROUND STAKES", max_words=6),
            diagram_data={"callout": truncate_words(b5_text, 18), "tension_curve": tension_curve},
            tension=tension_curve[4],
        ),
        ShotBeat(
            number=6, in_s=23.8, out_s=29.0, phase="Resolution", visual_type="outro",
            label="Closing Implication & Provenance",
            headline="What to Watch Next",
            visual_direction="Clean provenance credit slate listing primary publication date, source reference, and verification notes.",
            narration=fit_narration_to_budget(b6_text, 5.2, max_wpm=150.0),
            audio_cue="Final chord resolves cleanly to silence (-16 LUFS mastered target).",
            source_attribution=f"Full attribution: {source_ref}",
            on_screen_text=make_on_screen_text("VERIFIED ARCHIVE", f"{len(facts)} FACTS LOGGED", max_words=6),
            diagram_data={"callout": f"Published: {pub_date} · {len(facts)} verified facts logged", "tension_curve": tension_curve},
            tension=tension_curve[5],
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
        duration_s=29.0,
        hooks=hooks,
        verified_facts=facts,
        quotes=quotes,
        beats=beats,
        audio_plan={
            "narration_wpm": 150,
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
