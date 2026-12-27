---
name: article-to-story
description: Convert a web article URL, HTML page, or Markdown essay into a verified, date-locked mixed-style visual storyboard (story.json, interactive HTML storyboard, CSV shot list, and SRT/VTT captions).
---

# Skill: `article-to-story`

## Purpose
Transform a reported web article, scientific feature, or Markdown brief into a tight 35–60 second mixed-style video storyboard with:
- A curiosity-driven **question or contrast hook** (3–6s) with an explicit payoff beat.
- Verified quantitative facts extracted from the primary text.
- A mixed visual plan blending **3D locator map → dated satellite/imagery comparison → USGS terrain mosaic → ground photo → citation diagram**.
- Strict **anti-date-conflation** enforcement (`source_url`, `captured_date`, `on_screen_label`, and `date_lock_note` whenever shots span years or use composite services).

## Inputs
- Local `.html`, `.md`, or `.txt` article file, OR live `https://` article URL.
- Optional `--source-url` override when ingesting locally cached HTML.
- Optional `--aspect` (`16:9`, `9:16`, `1:1`).

## CLI Usage
```bash
python3 /Users/taylor/projects/teleion-generation/atlas/week/story-harnesses/article_to_story.py \
  <article.html|url> -o <out_dir> [--source-url https://...] [--aspect 16:9]

python3 /Users/taylor/projects/teleion-generation/atlas/week/story-harnesses/validate_story.py \
  <out_dir>/story.json
```

## Outputs
- `story.json` (conforms to `story_schema.json` v1.0.0)
- `storyboard.html` (interactive dark-editorial preview with style filter pills & copyable VO)
- `shot_list.csv` (production shot sheet with timecodes, camera moves, dates, audio cues)
- `captions.en.srt` & `captions.en.vtt`

## Quality & Editorial Guardrails
1. Never conflate article publication date with satellite/photo capture dates — label each beat with its exact `captured_date`.
2. Explicitly mark multi-date basemaps (such as USGS National Map) as `composite-service-no-single-capture-date`.
3. Keep narration concise (~2.5 words/sec) so visuals and ambient audio have room to breathe.
4. Separate `measured_fact`, `quoted_primary`, and `illustrative_visual` on every beat.
