---
name: book-chapter-to-story
description: Convert a long-form book chapter or essay (.md/.txt) into a multi-act visual storyboard with pacing arcs, recurring motif plates, verbatim pull-quotes, voiceover beats, and HTML/CSV/SRT exports.
---

# Skill: `book-chapter-to-story`

## Purpose
Distill long-form prose into an editorial visual essay without flattening its rhythm or misrepresenting illustrative metaphors as documentary evidence:
- Mines section headings, recurring conceptual motifs, and verbatim anchor passages.
- Structures a **5-stage literary pacing arc**: Inciting Motif → Primary Quote Anchor → Chapter Arc Diagram → Rising Tension → Conceptual Pivot → Grounding Visual Echo → Synthesis.
- Explicitly distinguishes verbatim quotes (`quoted_primary`) from visual metaphors (`illustrative_visual`).

## Inputs
- Local `.md` or `.txt` chapter manuscript.
- Optional `--author`, `--published-date`, `--source-url`, `--aspect`.

## CLI Usage
```bash
python3 /Users/taylor/projects/teleion-generation/atlas/week/story-harnesses/book_chapter_to_story.py \
  <chapter.md> -o <out_dir> [--author "Name"] [--published-date YYYY-MM-DD]

python3 /Users/taylor/projects/teleion-generation/atlas/week/story-harnesses/validate_story.py \
  <out_dir>/story.json
```

## Outputs
- `story.json`, `storyboard.html`, `shot_list.csv`, `captions.en.srt`, `captions.en.vtt`

## Quality & Editorial Guardrails
1. Preserve verbatim fidelity on every `quote_plate` beat and check copyright/fair-use excerpt limits prior to public distribution.
2. Mark every illustrative photograph or abstract motif animation as `illustrative_visual` with explicit on-screen context.
3. Reserve deliberate sonic space (pause/silence break) around the conceptual pivot beat.
