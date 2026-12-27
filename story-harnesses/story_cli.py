#!/usr/bin/env python3
"""Unified CLI entrypoint for all 4 Teleion Content-to-Story harnesses."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harnesses import (
    article_to_story,
    book_chapter_to_story,
    github_project_to_story,
    newspaper_to_story,
)

DISPATCH = {
    "article-to-story": article_to_story.run_cli,
    "book-chapter-to-story": book_chapter_to_story.run_cli,
    "newspaper-to-story": newspaper_to_story.run_cli,
    "github-project-to-story": github_project_to_story.run_cli,
}


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        print("Usage: story_cli.py <harness> [harness-args...]")
        print("Available harnesses:", ", ".join(DISPATCH))
        return 0
    cmd, rest = args[0], args[1:]
    if cmd not in DISPATCH:
        print(f"Unknown harness '{cmd}'. Choose from: {', '.join(DISPATCH)}", file=sys.stderr)
        return 2
    return DISPATCH[cmd](rest)


if __name__ == "__main__":
    raise SystemExit(main())
