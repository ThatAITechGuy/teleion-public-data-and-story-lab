---
name: github-project-to-story
description: Convert a local git checkout or public GitHub repository into a verified developer explainer StoryPackage structured as Problem -> Architecture -> Measured Code Footprint -> Core Design -> Live Demo Shot Plan -> Provenance, with real language-byte charts, file-tree callouts, commit history, and an interactive storyboard.
---

# GitHub-Project-to-Story Harness

## When to Use
Use this skill to produce crisp technical explainer videos, release demos, or architectural walkthroughs from open-source repositories or local forks.

## Engineering Honesty Rules
1. **Direct filesystem / API inspection only**: Measure real file counts, lines of code, language byte shares, license type, tests, and recent `git log` commits—never guess benchmark speeds or fake stars.
2. **Four-act developer structure**: Always progress cleanly through `Problem` → `Architecture` → `Measured Breakdown` → `Core Design` → `Live Demo Shot Plan` → `Provenance & License`.
3. **Reproducible demo checklist**: Point directly to existing test, benchmark, or example files discovered in the repo.

## CLI Workflow
```bash
cd /Users/taylor/projects/teleion-generation/atlas/week/story_harnesses
python3 github_project_to_story.py <local_repo_dir_or_https_github_url> --out outputs/<slug> --slug <slug>
```

## Outputs Produced
- `story.json` (including measured `languages_bytes`, `recent_commits`, `test_files`, `bench_demo_files`, `license`)
- `shot_list.csv`, `narration.md`, `captions.en.srt`, `captions.en.vtt`
- `frames/shot-01.svg`..`shot-06.svg` & `storyboard.html`
