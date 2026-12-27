# Teleion Content-to-Story Harnesses & Reusable Agent Skills

Deterministic, zero-dependency Python 3 pipelines that transform four primary content formats into source-verified video storyboards, 3-variant hook decks, beat sheets, shot lists (`JSON`/`CSV`), timed narration scripts with SFX cues, `SRT`/`VTT` captions, deterministic SVG storyboard plates, and interactive HTML viewers.

## Architecture

- **`core/`** — Shared pipeline engine:
  - `schema.py` — Strongly typed `StoryPackage` schema + structural validator
  - `provenance.py` — SHA-256 input digesting, exact character-span source anchors, numeric & quote claim verification
  - `hooks.py` — 3-strategy hook generator (`contrarian_metric`, `curiosity_gap`, `visual_immersion`)
  - `storyboard.py` — Continuous shot timecode allocator, narrative beat sheets, and medium-styled 16:9 SVG plates
  - `narration.py` — Broadcast WPM timing calibration, script + SFX cue markdown, monotonic `.en.srt`/`.en.vtt` captions
  - `exporter.py` — Deterministic bundle exporter + standalone interactive `storyboard.html` viewer
- **`harnesses/`** — 4 dedicated executable CLI pipelines (`story_cli.py <harness>`):
  1. `article-to-story` — Web HTML / Markdown / Text → Documentary storyboard (**validated on NASA Earth Observatory "Lake Mead Keeps Dropping"**)
  2. `book-chapter-to-story` — Plain text / Project Gutenberg book chapter → Scene/character/tension adaptation (**validated on H.G. Wells *The Time Machine* Ch. 1**)
  3. `newspaper-to-story` — Digitized newspaper OCR / Chronicling America JSON → Archival Ken Burns storyboard with dated lower-thirds (**validated on Library of Congress Chronicling America *New-York Tribune*, October 23, 1909**)
  4. `github-project-to-story` — Local repo checkout / GitHub JSON → Problem → Architecture → Measured Benchmark → Live Demo explainer (**validated on `/Users/taylor/projects/teleion-generation` & `FastNoiseLite`**)
- **`skills/`** — 4 standards-compliant Agent Skills (`SKILL.md` + `scripts/run.sh`), also installed globally in `~/.gemini/config/skills/` and `~/.gemini/antigravity/skills/`.
- **`index.html`** — Master showcase gallery across all 4 validated storyboards.

## Quick Start & Tests

```bash
python3 story_cli.py --help
python3 -m unittest discover -s tests -v
```
