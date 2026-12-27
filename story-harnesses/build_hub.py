#!/usr/bin/env python3
"""Run all 4 real-input smoke tests, validate every output, and build story-harnesses/index.html."""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import article_to_story
import book_chapter_to_story
import github_project_to_story
import newspaper_to_story
from validate_story import validate_story


def main() -> int:
    examples_root = HERE / "examples"
    runs = [
        (
            "article_lake_mead",
            "skills/article-to-story/SKILL.md",
            lambda out: article_to_story.main([
                str(HERE.parent / "geofilms/work/pages/lake.html"),
                "-o", str(out),
                "--source-url", "https://science.nasa.gov/earth/earth-observatory/lake-mead-keeps-dropping-150111/",
            ]),
        ),
        (
            "book_chapter_workplan",
            "skills/book-chapter-to-story/SKILL.md",
            lambda out: book_chapter_to_story.main([
                str(HERE.parent / "WORKPLAN.md"),
                "-o", str(out),
                "--author", "Teleion Public Data Research",
                "--published-date", "2026-12-27",
                "--source-url", "https://github.com/Amarel-Taylor-Scott/creative-ai-code-and-styles-directory",
            ]),
        ),
        (
            "newspaper_chicago_lock",
            "skills/newspaper-to-story/SKILL.md",
            lambda out: newspaper_to_story.main([
                str(HERE.parent / "geofilms/work/pages/lockvid.html"),
                "-o", str(out),
                "--source-url", "https://www.dvidshub.net/video/1002692/chicago-harbor-lock-opening-day-2026",
                "--archival-date", "2014-10-28",
                "--archival-url", "https://science.nasa.gov/earth/earth-observatory/chicago-and-its-loop-84943/",
            ]),
        ),
        (
            "github_delaunator",
            "skills/github-project-to-story/SKILL.md",
            lambda out: github_project_to_story.main([
                str(HERE.parents[2] / "forks/delaunator"),
                "-o", str(out),
                "--source-url", "https://github.com/mapbox/delaunator",
            ]),
        ),
    ]

    cards = []
    esc = html.escape
    for slug, skill_rel, runner in runs:
        out_dir = examples_root / slug
        rc = runner(out_dir)
        assert rc == 0, f"{slug} failed with exit {rc}"
        story = json.loads((out_dir / "story.json").read_text(encoding="utf-8"))
        ok, errs, warns = validate_story(story)
        assert ok, f"{slug} validation failed: {errs}"
        styles = ", ".join(f"{k} ({v})" for k, v in story["visual_mix_plan"]["counts_by_style"].items())
        cards.append(f"""
        <article class="card">
          <div class="eyebrow">{esc(story['harness'])} · {len(story['beats'])} beats · {story['duration_target_s']}s</div>
          <h2>{esc(story['title'])}</h2>
          <p class="sub">{esc(story['subtitle'])}</p>
          <p class="hook"><strong>Hook:</strong> “{esc(story['hook']['question_or_claim'])}”</p>
          <p class="meta"><strong>Visual mix ({story['visual_mix_plan']['distinct_styles']} styles):</strong> {esc(styles)}</p>
          <p class="meta"><strong>Source date:</strong> <code>{esc(story['source']['captured_date'])}</code></p>
          <div class="actions">
            <a class="btn main" href="examples/{esc(slug)}/storyboard.html">Open Storyboard ↗</a>
            <a class="btn" href="examples/{esc(slug)}/story.json">story.json</a>
            <a class="btn" href="examples/{esc(slug)}/shot_list.csv">CSV</a>
            <a class="btn" href="{esc(skill_rel)}">SKILL.md</a>
          </div>
        </article>""")

    page = f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark">
<title>Teleion Labs · Source-to-Story Harnesses</title>
<style>
:root{{--bg:#0b1014;--card:#11181e;--rule:#2b343c;--text:#faf5e9;--muted:#a3b0b8;--gold:#fac585;--mono:Menlo,ui-monospace,monospace}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--text);font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}}
main{{width:min(1260px,94%);margin:0 auto;padding:28px 0 60px}}
header{{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid var(--rule);padding-bottom:16px;gap:12px;flex-wrap:wrap}}
.logo{{font:700 13px var(--mono);letter-spacing:.14em;text-transform:uppercase}}.logo:before{{content:"";display:inline-block;width:9px;height:9px;background:var(--gold);transform:rotate(45deg);margin-right:10px}}
h1,h2{{font-family:Georgia,serif;font-weight:400;margin:0}}h1{{font-size:clamp(34px,4.5vw,56px);margin-top:20px}}
.lead{{color:var(--muted);max-width:780px;margin:10px 0 24px;font-size:17px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:18px}}
.card{{background:var(--card);border:1px solid var(--rule);border-radius:12px;padding:20px;display:flex;flex-direction:column;gap:10px}}
.eyebrow{{font:11px var(--mono);text-transform:uppercase;color:var(--gold);letter-spacing:.1em}}
.sub{{color:var(--muted);margin:0}}.hook{{margin:0;color:#fff6e2;font-style:italic}}.meta{{margin:0;font-size:13px;color:#b8c7d0}}
.actions{{display:flex;flex-wrap:wrap;gap:8px;margin-top:auto;padding-top:10px}}
.btn{{background:#172028;color:var(--text);border:1px solid var(--rule);border-radius:6px;padding:8px 12px;text-decoration:none;font:13px var(--mono)}}
.btn.main{{background:var(--gold);color:#111;border-color:var(--gold);font-weight:700}}
.links{{display:flex;gap:10px;flex-wrap:wrap}}
</style></head><body><main>
<header>
  <span class="logo">Teleion Labs · Source-to-Story Harnesses</span>
  <div class="links">
    <a class="btn main" href="style_matrix_showcase.html">8-Style &amp; A/B/C Hook Matrix Showcase ↗</a>
    <a class="btn" href="skills/any-to-story/SKILL.md">any-to-story SKILL.md</a>
    <a class="btn" href="style_packs.json">style_packs.json</a>
    <a class="btn" href="story_schema.json">story_schema.json</a>
    <a class="btn" href="README.md">README.md</a>
    <a class="btn" href="../geofilms/index.html">Map-to-Ground Geofilms ↗</a>
    <a class="btn" href="../publish/index.html">Film Publish Hub ↗</a>
  </div>
</header>
<h1>Four Source-to-Story Harnesses</h1>
<p class="lead">Unified schema v1.0.0 with mandatory <code>source_url</code> &amp; <code>captured_date</code> citations, anti-date-conflation locks, mixed visual style planning, and interactive HTML/CSV/SRT exports.</p>
<section class="grid">{''.join(cards)}</section>
</main></body></html>"""
    (HERE / "index.html").write_text(page, encoding="utf-8")
    print(f"OK built hub -> {HERE / 'index.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
