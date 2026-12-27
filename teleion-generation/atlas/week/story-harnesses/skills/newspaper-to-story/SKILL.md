---
name: newspaper-to-story
description: Convert a dated news clipping, agency press release, or wire dispatch into a timeline-verified storyboard with 3D map callouts and strictly date-locked archival and ground B-roll cues.
---

# Skill: `newspaper-to-story`

## Purpose
Turn a dated news dispatch or public-agency release into an ironclad, journalistically accurate mixed-style video storyboard:
- Anchors the story to a verified **dateline & capture date** (e.g., DVIDS `Date Taken` or publication dateline).
- Places the event in space with a **3D US map location callout**.
- Separates archival overhead/satellite context from event-day ground B-roll using mandatory **date-lock labels** and `citation.date_lock_note` explanations.
- Emits a chronological verification strip beat so viewers can inspect the timeline directly.

## Inputs
- Local `.html`, `.md`, or `.txt` news clip / DVIDS page / agency release.
- Optional `--source-url`, `--archival-date`, `--archival-url`, `--aspect`.

## CLI Usage
```bash
python3 /Users/taylor/projects/teleion-generation/atlas/week/story-harnesses/newspaper_to_story.py \
  <dispatch.html> -o <out_dir> \
  [--source-url https://...] [--archival-date 2014-10-28] [--archival-url https://...]

python3 /Users/taylor/projects/teleion-generation/atlas/week/story-harnesses/validate_story.py \
  <out_dir>/story.json
```

## Outputs
- `story.json`, `storyboard.html`, `shot_list.csv`, `captions.en.srt`, `captions.en.vtt`

## Quality & Editorial Guardrails
1. **Zero Date Conflation:** If archival context (e.g., 2014 ISS photo) precedes ground B-roll (e.g., 2026 lock reopening), EVERY shot displays its own capture date and the transition beat includes an explicit `date_lock_note`.
2. Preserve non-endorsement disclaimers when citing DoD / USACE / CBP / DVIDS public-domain visual media.
3. Verify any dates that appear in boilerplate site templates vs the actual `Date Taken` / dateline field.
