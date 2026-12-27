---
name: github-project-to-story
description: Convert a local Git repository or GitHub project (README, code tree, tests, git commit log) into a visual walkthrough storyboard with launch hook, architecture diagram, and terminal/code plates.
---

# Skill: `github-project-to-story`

## Purpose
Create crisp technical walkthrough storyboards directly from real repository state — never fabricated metrics:
- Inspects `README.md`, `package.json`/`LICENSE`, language file counts, entrypoints, test modules, and live `git log` commit hashes/dates.
- Structures a **6-beat technical launch arc**: Launch Hook → Problem/README Summary → Architecture Flow Diagram → Code-in-Motion Terminal Plate → Live Test & Output Proof → Commit Velocity & Next Steps.
- Stamps real `branch@sha` and commit date onto every plate so viewers know the exact verified snapshot.

## Inputs
- Path to a local Git repository directory.
- Optional `--source-url` (for local forks/repos without a public origin remote) and `--aspect`.

## CLI Usage
```bash
python3 /Users/taylor/projects/teleion-generation/atlas/week/story-harnesses/github_project_to_story.py \
  <path/to/repo> -o <out_dir> [--source-url https://github.com/...]

python3 /Users/taylor/projects/teleion-generation/atlas/week/story-harnesses/validate_story.py \
  <out_dir>/story.json
```

## Outputs
- `story.json`, `storyboard.html`, `shot_list.csv`, `captions.en.srt`, `captions.en.vtt`

## Quality & Editorial Guardrails
1. Anchor citations to the actual `git rev-parse --short HEAD` commit hash and commit date (`%cs`).
2. Exclude `.git/`, `node_modules/`, credentials, and private config files from all inspection and generated plates.
3. Verify test claims only against real test modules discovered in the repository.
