---
name: book-chapter-to-story
description: Adapt a fiction or nonfiction book chapter (plain text, Markdown, or PDF) into a dramatic visual episode StoryPackage with scene segmentation, entity/character extraction, metaphor cues, computed tension curve, voice/ambient audio map, timed narration/captions, SVG storyboard frames, and an interactive HTML storyboard viewer.
---

# Book-Chapter-to-Story Harness

## When to Use
Use this skill to transform public-domain eBooks (e.g., Project Gutenberg), nonfiction chapters, or original manuscript chapters into dramatic visual episodes or animatic storyboards.

## Editorial & Adaptation Principles
1. **Preserve textual fidelity**: Strip Gutenberg headers/footers cleanly without altering prose; keep quotes verbatim.
2. **Computed narrative tension curve**: Score dramatic intensity per chapter segment (`0.22–0.96`) and align audio swells & visual pacing to the peak beat.
3. **Visual metaphor over literal illustration**: Surface explicit simile/metaphor lines (`like a`, `web of`, `tree of`, `engine`) as visual anchor beats.
4. **Distinct audio layers**: Separate narrator cadence (`~158 WPM`), character quote treatment, and per-beat ambient soundbeds.

## CLI Workflow
```bash
cd /Users/taylor/projects/teleion-generation/atlas/week/story_harnesses
python3 book_chapter_to_story.py <chapter.txt|md|pdf> --out outputs/<slug> --slug <slug>
```

## Outputs Produced
- `story.json` (including `extras.tension_curve`, `extras.detected_entities`, `extras.metaphor_sentences`, and `audio_plan.ambient_map`)
- `shot_list.csv`, `narration.md`, `captions.en.srt`, `captions.en.vtt`
- `frames/shot-01.svg`..`shot-06.svg` & `storyboard.html`
