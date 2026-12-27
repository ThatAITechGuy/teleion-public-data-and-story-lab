# Teleion Source-to-Story Harnesses & Skills (`S04 #23`)

Unified mixed-style storyboard generation engine supporting four modular source ingest harnesses plus Map-to-Ground Geofilm integration.

## Components
- **`story_schema.json`** — Formal JSON Schema v1.0.0 defining hooks, contiguous beats, mixed visual styles (`3d_map`, `usgs_zoom`, `satellite`, `photo`, `b_roll`, `motion_plate`, `terminal_code_plate`, `diagram_plate`, `quote_plate`, `archival_clip`), audio cues, and mandatory `source_url` + `captured_date` citation fields.
- **`validate_story.py`** — Zero-dependency validator enforcing structural compliance, monotonic beat timings, visual mix consistency, and **anti-date-conflation** rules (every on-screen label must carry the beat's capture year or composite caveat; year jumps between documentary media beats require an explicit `date_lock_note`).
- **`story_core.py`** — Shared parser, timing engine, CSV shot-list exporter, SRT/VTT caption exporter, and interactive dark-editorial HTML storyboard renderer.
- **4 Runnable CLI Harnesses & Skills**:
  1. `article_to_story.py` + `skills/article-to-story/SKILL.md`
  2. `book_chapter_to_story.py` + `skills/book-chapter-to-story/SKILL.md`
  3. `newspaper_to_story.py` + `skills/newspaper-to-story/SKILL.md`
  4. `github_project_to_story.py` + `skills/github-project-to-story/SKILL.md`
- **`test_story_harnesses.py`** — Unit & end-to-end CLI verification suite (`python3 -m unittest test_story_harnesses.py`).

## Quick Test
```bash
cd /Users/taylor/projects/teleion-generation/atlas/week/story-harnesses
python3 -m unittest -v test_story_harnesses.py
```
