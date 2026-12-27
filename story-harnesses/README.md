# Teleion Source-to-Story Harnesses & Universal `any-to-story` Studio (`S04 #23` + Pillar 3)

Unified mixed-style storyboard generation engine supporting four modular source ingest harnesses, the **Universal `any-to-story` Auto-Router**, **8 Pluggable Visual & Narrative Style Packs**, **Dynamic Insert-Between-Beat Composition**, and the **Multi-Hook A/B/C Variation Engine**.

## Components
- **`story_schema.json`** — Formal JSON Schema v1.0.0 defining hooks, multi-hook variants, contiguous beats, mixed visual styles (`3d_map`, `usgs_zoom`, `satellite`, `photo`, `b_roll`, `motion_plate`, `terminal_code_plate`, `diagram_plate`, `quote_plate`, `archival_clip`), style packs, cross-style transitions, audio cues, and mandatory `source_url` + `captured_date` citation fields.
- **`validate_story.py`** — Zero-dependency validator enforcing structural compliance, monotonic beat timings, visual mix consistency, and **anti-date-conflation** rules (`--strict-warnings` supported).
- **`story_core.py`** — Shared parser, timing engine, CSV shot-list exporter, SRT/VTT caption exporter, and interactive dark-editorial HTML storyboard renderer.
- **`style_packs.json` + `style_engine.py`** — 8 pluggable style packs (`documentary_atlas`, `viral_short_hook`, `technical_explainer`, `investigative_timeline`, `cinematic_noir`, `data_journalism`, `archival_broadsheet`, `educational_visual`) plus `apply_style_pack()`, `insert_beat_between()`, and `mix_styles()`.
- **`hook_variants.py`** — Generates 3 source-grounded A/B/C opening hook variants (`curiosity_gap`, `contrarian_data`, `visual_cold_open`) with duration, visual cue, and retention rationale.
- **`any_to_story.py` + `skills/any-to-story/SKILL.md`** — Universal auto-router accepting ANY local file, directory (GitHub repo), HTML, Markdown, JSON, CSV, or URL with `--style-pack`, `--mix-styles`, and `--all-styles` interactive comparison storyboard output (`style_matrix_showcase.html`).
- **4 Runnable CLI Harnesses & Skills**:
  1. `article_to_story.py` + `skills/article-to-story/SKILL.md`
  2. `book_chapter_to_story.py` + `skills/book-chapter-to-story/SKILL.md`
  3. `newspaper_to_story.py` + `skills/newspaper-to-story/SKILL.md`
  4. `github_project_to_story.py` + `skills/github-project-to-story/SKILL.md`
- **`test_story_harnesses.py`** — Comprehensive unit & end-to-end CLI verification suite (`python3 -m unittest -v test_story_harnesses.py`).

## Quick Test
```bash
cd <WORKSPACE>/projects/teleion-generation/atlas/week/story-harnesses
python3 -m unittest -v test_story_harnesses.py
```
