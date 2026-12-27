#!/usr/bin/env python3
"""Build unified browseable story_harnesses/index.html linking all generated StoryPackages and SKILL templates."""
from pathlib import Path
import json, html

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "outputs"
INDEX_HTML = ROOT / "index.html"

TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="dark">
<title>Teleion Labs · Generalized Content-to-Story Harnesses</title>
<style>
:root{--bg:#090d14;--panel:#121926;--rule:#273447;--ink:#faf6ea;--soft:#a7b5c6;--gold:#f5b041;--mint:#48d1b5;--mono:Menlo,"SF Mono",monospace}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.52 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
main{width:min(1440px,95%);margin:auto;padding:26px 6px 56px}
header,.row,.actions,footer{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
header,.row,footer{justify-content:space-between}
header{border-bottom:1px solid var(--rule);padding-bottom:16px;margin-bottom:24px}
.brand,.tag{font:12px/1.4 var(--mono);text-transform:uppercase;letter-spacing:.09em}
.brand{font:700 14px -apple-system,sans-serif;letter-spacing:.14em}
.brand:before{content:'';display:inline-block;width:10px;height:10px;background:var(--gold);transform:rotate(45deg);margin:0 12px 1px 2px}
.tag{color:var(--soft)}a{color:var(--gold);text-underline-offset:4px}
h1,h2,h3,p{margin:0}h1,h2{font-family:Georgia,serif;font-weight:400;letter-spacing:-.035em;line-height:1.1}
h1{font-size:clamp(36px,4.5vw,62px)}h2{font-size:clamp(24px,3vw,36px)}
.btn{border:1px solid var(--rule);background:var(--panel);color:var(--ink);padding:8px 13px;border-radius:7px;font:14px/1.3 inherit;text-decoration:none}
.btn:hover{border-color:var(--gold)}.btn.primary{background:var(--gold);border-color:var(--gold);color:#141008;font-weight:650}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:18px;margin-top:20px}
.card{background:var(--panel);border:1px solid var(--rule);border-radius:11px;overflow:hidden;display:flex;flex-direction:column}
.card img{width:100%;aspect-ratio:16/9;object-fit:cover;display:block;border-bottom:1px solid var(--rule);background:#070b12}
.card .body{padding:18px;display:flex;flex-direction:column;gap:10px;flex:1}
.card h3{font:600 22px/1.2 Georgia,serif}
.card p{font-size:14.5px;color:#c3d0dd}
.pill{display:inline-block;padding:3px 9px;border-radius:99px;font:11.5px var(--mono);border:1px solid var(--rule);background:#0b111b}
.skills{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px;margin-top:16px}
.skill{background:#0d1420;border:1px solid var(--rule);border-radius:9px;padding:16px}
.skill code{display:block;margin-top:9px;padding:9px;border-radius:6px;background:#070b12;font:12px/1.45 var(--mono);color:#90d8ce;overflow-x:auto}
section{margin-top:34px;padding-top:24px;border-top:1px solid var(--rule)}
footer{margin-top:38px;padding-top:18px;border-top:1px solid var(--rule);color:var(--soft);font-size:14px}
</style>
</head>
<body>
<main>
<header>
  <span class="brand">Teleion Labs · Story Harnesses</span>
  <div class="actions">
    <a class="btn" href="../geofilms/index.html">← GeoFilms 3D Series</a>
    <a class="btn" href="../stories/index.html">Original Storyboards</a>
    <a class="btn" href="../publish/index.html">Film Showcase</a>
    <a class="btn" href="README.md">README</a>
  </div>
</header>

<span class="tag">S02 Prompt #23 · Unified Source-Verified Storytelling Architecture</span>
<h1>Content-to-Story Harnesses</h1>
<p style="color:#c4d0dd;max-width:80ch;margin-top:10px">
  Four modular CLI pipelines sharing one zero-hallucination <code>StoryPackage</code> core: deterministic fact/date/quote extraction,
  computed pacing curves, 16:9 vector storyboard frames, broadcast SRT/VTT captions, CSV shot lists, render manifests, and self-contained interactive HTML reviewers.
</p>

<section style="margin-top:24px">
  <div class="row"><h2>End-to-End Verified Storyboards</h2><span class="tag">@@COUNT@@ live runs on real public &amp; local inputs</span></div>
  <div class="grid">@@CARDS@@</div>
</section>

<section>
  <div class="row"><h2>Reusable CLI Pipelines &amp; Agent Skills</h2><span class="tag">Drop-in SKILL.md templates + Python CLIs</span></div>
  <div class="skills">
    <div class="skill">
      <div class="row"><span class="tag" style="color:#f5b041">article-to-story</span><a href="skills/article-to-story/SKILL.md">SKILL.md ↗</a></div>
      <p style="font-size:14px;color:#c2cfdc;margin-top:6px">URL, HTML, or Markdown → 3 hook variants, dated facts, quantitative bar charts, causal diagram, narration, SRT/VTT, storyboard.</p>
      <code>python3 article_to_story.py &lt;input&gt; --out outputs/&lt;slug&gt;</code>
    </div>
    <div class="skill">
      <div class="row"><span class="tag" style="color:#c68ef7">book-chapter-to-story</span><a href="skills/book-chapter-to-story/SKILL.md">SKILL.md ↗</a></div>
      <p style="font-size:14px;color:#c2cfdc;margin-top:6px">TXT, Markdown, or PDF chapter → narrative arc, entity/character graph, visual metaphors, computed tension curve, voice &amp; ambient map.</p>
      <code>python3 book_chapter_to_story.py &lt;chapter&gt; --out outputs/&lt;slug&gt;</code>
    </div>
    <div class="skill">
      <div class="row"><span class="tag" style="color:#5dade2">newspaper-to-story</span><a href="skills/newspaper-to-story/SKILL.md">SKILL.md ↗</a></div>
      <p style="font-size:14px;color:#c2cfdc;margin-top:6px">News clipping or archival dispatch → masthead/dateline/byline separation, chronological timeline, map-to-ground cue sheet, attribution cards.</p>
      <code>python3 newspaper_to_story.py &lt;clipping&gt; --out outputs/&lt;slug&gt;</code>
    </div>
    <div class="skill">
      <div class="row"><span class="tag" style="color:#48d1b5">github-project-to-story</span><a href="skills/github-project-to-story/SKILL.md">SKILL.md ↗</a></div>
      <p style="font-size:14px;color:#c2cfdc;margin-top:6px">Local repo or GitHub URL → Problem → Architecture → Measured language footprint → Core design → Live demo shot plan.</p>
      <code>python3 github_project_to_story.py &lt;repo&gt; --out outputs/&lt;slug&gt;</code>
    </div>
  </div>
</section>

<footer>
  <span>Teleion Labs · Generalized Content-to-Story Architecture (core.py + 4 CLI Harnesses + 4 SKILL.md Templates)</span>
  <span>Validated by test_harnesses.py</span>
</footer>
</main>
</body>
</html>
"""

def build():
    cards = []
    for story_json in sorted(OUT_DIR.glob("*/story.json")):
        d = json.loads(story_json.read_text(encoding="utf-8"))
        rel_dir = story_json.parent.relative_to(ROOT)
        thumb = f"{rel_dir}/{d['beats'][0]['image']}"
        board = f"{rel_dir}/storyboard.html"
        acc = d.get("accent_hex", "#f5b041")
        cards.append(f"""
        <article class="card">
          <a href="{html.escape(board)}"><img src="{html.escape(thumb)}" alt="{html.escape(d['title'])}"></a>
          <div class="body">
            <div class="row">
              <span class="pill" style="color:{acc};border-color:{acc}55">{html.escape(d['harness'])}</span>
              <span class="tag">{len(d['beats'])} shots · {d['duration_s']}s</span>
            </div>
            <h3>{html.escape(d['title'])}</h3>
            <p>{html.escape(d['subtitle'])}</p>
            <div class="tag" style="margin-top:auto">{len(d['verified_facts'])} verified facts · {len(d['hooks'])} hooks</div>
            <div class="actions" style="margin-top:6px">
              <a class="btn primary" href="{html.escape(board)}">Open Storyboard ↗</a>
              <a class="btn" href="{html.escape(str(rel_dir))}/story.json" target="_blank">JSON</a>
              <a class="btn" href="{html.escape(str(rel_dir))}/shot_list.csv" target="_blank">CSV</a>
              <a class="btn" href="{html.escape(str(rel_dir))}/narration.md" target="_blank">Script</a>
            </div>
          </div>
        </article>""")
    out_html = TEMPLATE.replace("@@COUNT@@", str(len(cards))).replace("@@CARDS@@", "\n".join(cards))
    INDEX_HTML.write_text(out_html, encoding="utf-8")
    print(f"Built {INDEX_HTML} linking {len(cards)} interactive storyboards")

if __name__ == "__main__":
    build()
