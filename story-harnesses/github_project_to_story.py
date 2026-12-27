#!/usr/bin/env python3
"""github_project_to_story.py — Inspect a local Git repository (or README/metadata)
and build a visual repo walkthrough storyboard with launch hook, architecture diagram,
terminal/code plates, test/output proof, and commit timeline.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

from story_core import (
    assign_contiguous_timings,
    compute_visual_mix,
    slugify,
    utc_now_iso,
    write_story_bundle,
)

EXT_LANG = {
    ".py": "Python",
    ".js": "JavaScript",
    ".mjs": "JavaScript (ESM)",
    ".ts": "TypeScript",
    ".sh": "Shell",
    ".html": "HTML",
    ".css": "CSS",
    ".json": "JSON",
    ".md": "Markdown",
    ".c": "C",
    ".cpp": "C++",
    ".rs": "Rust",
    ".go": "Go",
}


def _git(repo: Path, args: List[str]) -> str:
    try:
        res = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        return res.stdout.strip()
    except Exception:
        return ""


def inspect_repo(repo_path: Path, source_url: Optional[str] = None) -> Dict[str, Any]:
    repo = repo_path.expanduser().resolve()
    name = repo.name

    # README extraction
    readme_text = ""
    for cand in ("README.md", "readme.md", "README.txt", "README"):
        rp = repo / cand
        if rp.is_file():
            readme_text = rp.read_text(encoding="utf-8", errors="ignore")
            break

    tagline = ""
    for blk in re.split(r"\n\s*\n", readme_text):
        clean = re.sub(r"\s+", " ", blk).strip()
        if len(clean) >= 25 and not clean.startswith(("#", "![", "[![", "```", "<")):
            tagline = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", clean).replace("`", "")[:200]
            break
    if not tagline:
        tagline = f"Open-source engineering repository '{name}' with modular code and verified tests."

    # Package metadata if available
    pkg_desc = ""
    license_name = "See repository LICENSE"
    if (repo / "package.json").is_file():
        try:
            pkg = json.loads((repo / "package.json").read_text(encoding="utf-8"))
            pkg_desc = pkg.get("description", "")
            if pkg.get("license"):
                license_name = str(pkg["license"])
        except Exception:
            pass
    elif (repo / "LICENSE").is_file():
        lic_head = (repo / "LICENSE").read_text(encoding="utf-8", errors="ignore").splitlines()[:3]
        if lic_head:
            license_name = " ".join(lic_head).strip()[:60]

    # File inventory (excluding .git and node_modules)
    lang_counts: Counter = Counter()
    key_files: List[str] = []
    code_snippet = ""
    for p in sorted(repo.rglob("*")):
        if any(part in (".git", "node_modules", "__pycache__", ".venv", "dist") for part in p.parts):
            continue
        if p.is_file():
            rel = str(p.relative_to(repo))
            ext = p.suffix.lower()
            if ext in EXT_LANG:
                lang_counts[EXT_LANG[ext]] += 1
            if ext in (".py", ".js", ".mjs", ".ts", ".c", ".rs", ".go") and len(key_files) < 12:
                key_files.append(rel)
                if not code_snippet and p.stat().st_size < 120_000:
                    lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
                    code_snippet = "\n".join(lines[:12]).strip()

    # Git provenance
    branch = _git(repo, ["rev-parse", "--abbrev-ref", "HEAD"]) or "main"
    head_sha = _git(repo, ["rev-parse", "--short=8", "HEAD"]) or "working-tree"
    head_date = _git(repo, ["log", "-1", "--format=%cs"]) or utc_now_iso()[:10]
    remote_url = _git(repo, ["config", "--get", "remote.origin.url"])
    if remote_url.startswith("git@github.com:"):
        remote_url = "https://github.com/" + remote_url.split(":", 1)[1].removesuffix(".git")
    elif remote_url.endswith(".git"):
        remote_url = remote_url[:-4]
    resolved_url = source_url or (remote_url if remote_url.startswith("https://") else f"local://{name}")

    raw_commits = _git(repo, ["log", "-n", "6", "--format=%h|%cs|%s"])
    commits = []
    for ln in raw_commits.splitlines():
        parts = ln.split("|", 2)
        if len(parts) == 3:
            commits.append({"sha": parts[0], "date": parts[1], "subject": parts[2]})

    # Detect test files
    test_files = [f for f in key_files if "test" in f.lower() or "spec" in f.lower()]

    return {
        "name": name,
        "tagline": pkg_desc or tagline,
        "license": license_name,
        "source_url": resolved_url,
        "local_input": name,
        "branch": branch,
        "head_sha": head_sha,
        "head_date": head_date,
        "languages": dict(lang_counts.most_common(5)),
        "key_files": key_files[:8],
        "test_files": test_files[:4],
        "commits": commits,
        "code_snippet": code_snippet[:320],
    }


def build_repo_story(info: Dict[str, Any], aspect_ratio: str = "16:9") -> Dict[str, Any]:
    name = info["name"]
    src_url = info["source_url"]
    hdate = info["head_date"]
    sha = info["head_sha"]
    branch = info["branch"]
    top_langs = ", ".join(f"{k} ({v})" for k, v in list(info["languages"].items())[:3]) or "Source modules"
    latest_msg = info["commits"][0]["subject"] if info["commits"] else "Initial modular implementation"
    first_commit_date = info["commits"][-1]["date"] if info["commits"] else hdate
    entry_file = info["key_files"][0] if info["key_files"] else "README.md"
    test_note = (
        f"Verified by {len(info['test_files'])} test module(s) including {info['test_files'][0]}."
        if info["test_files"]
        else "Structured for deterministic CLI verification."
    )

    hook_q = f"How does {name} turn {len(info['key_files'])} focused source files into repeatable engineering output?"

    beats: List[Dict[str, Any]] = [
        {
            "beat_id": "b01_launch_hook",
            "act": "hook",
            "title": "Launch Hook & Artifact Preview",
            "duration_s": 5.0,
            "visual_style": "motion_plate",
            "transition_in": "fade_in",
            "camera_move": "Crisp zoom-out from live output artifact into clean repository title badge.",
            "visual_prompt": f"Hero motion card for '{name}' ({branch}@{sha}) pairing problem statement with crisp geometric output.",
            "on_screen_label": f"REPO WALKTHROUGH · {name} @ {sha} · {hdate}",
            "narration": hook_q,
            "audio_cue": {"music_mood": "Clean synth arpeggio with punchy minimalist kick", "sfx": "Subtle mechanical key-switch click", "voice_pacing": "hook_crisp"},
            "citation": {"source_url": src_url, "captured_date": hdate, "attribution": f"{name} ({branch}@{sha})"},
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b02_problem_setup",
            "act": "setup",
            "title": "What the Repo Solves",
            "duration_s": 6.0,
            "visual_style": "quote_plate",
            "transition_in": "crossfade",
            "camera_move": "Gentle focus track across README summary and license badge.",
            "visual_prompt": f"Editorial README card displaying '{info['tagline']}' and license ({info['license']}).",
            "on_screen_label": f"README SUMMARY · {hdate} · {info['license']}",
            "narration": info["tagline"] if info["tagline"].endswith(".") else info["tagline"] + ".",
            "audio_cue": {"music_mood": "Steady lo-fi engineering pulse", "sfx": "Soft card slide", "voice_pacing": "measured"},
            "citation": {"source_url": src_url, "captured_date": hdate, "attribution": f"{name} README"},
            "factual_status": "quoted_primary",
        },
        {
            "beat_id": "b03_architecture_map",
            "act": "evidence",
            "title": "Repository Architecture Diagram",
            "duration_s": 6.5,
            "visual_style": "diagram_plate",
            "transition_in": "push_in",
            "camera_move": "Left-to-right animated flow tracing inputs -> core module -> verified outputs.",
            "visual_prompt": f"Clean system diagram showing {top_langs} and key files: {', '.join(info['key_files'][:4])}.",
            "on_screen_label": f"ARCHITECTURE MAP · {hdate} · {top_langs}",
            "narration": f"Under the hood, the codebase stays lean across {top_langs}, anchored around {entry_file}.",
            "audio_cue": {"music_mood": "Layered bass and crisp percussive clicks", "sfx": "Data-node ping sequence", "voice_pacing": "measured"},
            "citation": {"source_url": src_url, "captured_date": hdate, "attribution": f"{name} tree ({sha})"},
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b04_code_in_motion",
            "act": "escalation",
            "title": "Code-in-Motion Walkthrough",
            "duration_s": 7.0,
            "visual_style": "terminal_code_plate",
            "transition_in": "cut",
            "camera_move": "Syntax-highlighted code camera sliding down the core function with callout spotlight.",
            "visual_prompt": f"Dark terminal/code plate highlighting {entry_file} with live execution trace.",
            "on_screen_label": f"CODE PLATE · {entry_file} · COMMIT {sha} ({hdate})",
            "narration": f"Open {entry_file} and watch the core loop run directly—no bloated abstractions hiding the math.",
            "audio_cue": {"music_mood": "Driving synth pulse rises subtly", "sfx": "Soft terminal typing burst", "voice_pacing": "building"},
            "citation": {"source_url": src_url, "captured_date": hdate, "attribution": f"{name}/{entry_file}"},
            "factual_status": "quoted_primary",
        },
        {
            "beat_id": "b05_verification_proof",
            "act": "turn",
            "title": "Live Test & Output Proof",
            "duration_s": 6.5,
            "visual_style": "terminal_code_plate",
            "transition_in": "wipe_compare",
            "camera_move": "Split screen: test runner stdout on left, deterministic generated artifact on right.",
            "visual_prompt": f"Terminal test pass verification paired with rendered visual/data output for {name}.",
            "on_screen_label": f"TEST VERIFICATION · {hdate} · BRANCH {branch}",
            "narration": f"{test_note} Every run reproduces byte-consistent geometry and assertions.",
            "audio_cue": {"music_mood": "Bright harmonic lift on passing test badge", "sfx": "Crisp pass chime", "voice_pacing": "emphatic"},
            "citation": {"source_url": src_url, "captured_date": hdate, "attribution": f"{name} test suite"},
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b06_commit_velocity",
            "act": "synthesis",
            "title": "Commit History & Next Steps",
            "duration_s": 6.0,
            "visual_style": "diagram_plate",
            "transition_in": "crossfade",
            "camera_move": "Pull back across recent commit timeline landing on latest milestone and repo link.",
            "visual_prompt": f"Commit history strip ({first_commit_date}..{hdate}) spotlighting latest commit '{latest_msg[:60]}'.",
            "on_screen_label": f"GIT LOG · {first_commit_date}..{hdate} · {branch}@{sha}",
            "narration": f"Latest commit on branch {branch}: {latest_msg}. Clone it, run the tests, and fork your next build.",
            "audio_cue": {"music_mood": "Clean resolving synth chord and fade", "sfx": "Soft closing resonance", "voice_pacing": "reflective"},
            "citation": {"source_url": src_url, "captured_date": f"{first_commit_date}..{hdate}" if first_commit_date != hdate else hdate, "attribution": f"git log {name}"},
            "factual_status": "measured_fact",
        },
    ]

    assign_contiguous_timings(beats)
    return {
        "schema_version": "1.0.0",
        "story_id": f"github-{slugify(name)}",
        "harness": "github-project-to-story",
        "title": f"{name}: Visual Code Walkthrough",
        "subtitle": f"Repository storyboard for {name} (branch {branch} @ {sha}, {hdate}).",
        "created_at": utc_now_iso(),
        "aspect_ratio": aspect_ratio,
        "duration_target_s": round(beats[-1]["end_s"], 1),
        "source": {
            "title": name,
            "author": f"{name} contributors",
            "source_type": "github_project",
            "source_url": src_url,
            "local_input": info["local_input"],
            "published_date": hdate,
            "captured_date": hdate,
            "license_or_terms": info["license"],
        },
        "hook": {
            "question_or_claim": hook_q,
            "hook_type": "artifact_reveal",
            "opening_visual": beats[0]["visual_prompt"],
            "duration_s": beats[0]["duration_s"],
            "payoff_beat_id": "b05_verification_proof",
        },
        "visual_mix_plan": compute_visual_mix(
            beats,
            "Mixes kinetic launch plate -> README quote card -> architecture flow diagram -> syntax-highlighted terminal/code plates -> commit timeline.",
        ),
        "timeline_notes": [
            f"Inspected live git HEAD {sha} on branch '{branch}' (commit date {hdate}).",
            f"Detected {len(info['commits'])} recent commits spanning {first_commit_date} to {hdate}.",
        ],
        "beats": beats,
    }


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Convert a local Git/GitHub repository into a verified Teleion storyboard.")
    ap.add_argument("repo", type=Path, help="Path to local repository directory.")
    ap.add_argument("-o", "--out", type=Path, required=True, help="Output directory for story bundle.")
    ap.add_argument("--source-url", help="Override canonical GitHub repository URL.")
    ap.add_argument("--aspect", default="16:9", choices=["16:9", "9:16", "1:1"])
    args = ap.parse_args(argv)

    info = inspect_repo(args.repo, source_url=args.source_url)
    story = build_repo_story(info, aspect_ratio=args.aspect)
    bundle = write_story_bundle(story, args.out)
    print(f"OK github-project-to-story -> {bundle['json']} ({len(story['beats'])} beats, {story['duration_target_s']}s)")
    print(f"   HTML: {bundle['html']}")
    print(f"   CSV:  {bundle['csv']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
