---
name: article-to-story
description: Convert a web article, NASA/science essay, HTML page, or Markdown document into a provenance-verified documentary StoryPackage with 3 hook variants, dated facts/metrics, visual/diagram plan, timed shot list CSV/JSON, SRT/VTT captions, 16:9 SVG storyboard frames, and an interactive HTML storyboard viewer.
---

# Article-to-Story Harness

## When to Use
Use this skill whenever converting journalism, scientific releases, essays, or technical blog posts into short documentary films, animatics, or reviewable storyboards.

## Ground-Truth Provenance Rules
1. **Zero invented numbers or dates**: Every figure, percentage, or date placed in `verified_facts` or `narration` must trace verbatim to the source text.
2. **Distinguish publication date from observation date**: Record both when present.
3. **Explicit source attribution per beat**: Every shot carries its exact `source_attribution` string.

## CLI Workflow
```bash
cd /Users/taylor/projects/teleion-generation/atlas/week/story_harnesses
python3 article_to_story.py <url_or_html_or_md> --out outputs/<slug> --slug <slug>
```

## Outputs Produced
- `story.json` — Complete StoryPackage schema (3 hooks, dated facts, quotes, 6 timed beats, audio plan, render manifest)
- `shot_list.csv` — UTF-8 BOM spreadsheet-ready shot list
- `narration.md` — Timed narration script with visual & audio cues
- `captions.en.srt` & `captions.en.vtt` — Monotonic timed subtitle tracks
- `frames/shot-01.svg`..`shot-06.svg` — 1280×720 vector storyboard frames
- `storyboard.html` — Self-contained dark-mode interactive reviewer (hook switcher, beat strip, timed preview, director notes JSON export, print view)

## Downstream Rendering & Broadcast QA
Hand `render_manifest` to `geofilms/src/render_geofilms.py` (for map-to-ground visuals) or your FFmpeg/Playwright render pipeline, then validate the rendered MP4 with `../publish/src/check.py`.
