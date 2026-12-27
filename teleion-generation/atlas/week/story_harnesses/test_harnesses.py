#!/usr/bin/env python3
"""Unit and end-to-end test suite for all 4 Teleion Content-to-Story Harnesses."""
from __future__ import annotations

import csv
import json
import re
import tempfile
import unittest
from pathlib import Path

from article_to_story import build_article_story
from book_chapter_to_story import build_chapter_story
from newspaper_to_story import build_newspaper_story
from github_project_to_story import build_github_story

ROOT = Path(__file__).resolve().parent
GEOFILMS_PAGES = ROOT.parent / "geofilms" / "work" / "pages"
FASTNOISE_FORK = ROOT.parents[2] / "forks" / "FastNoiseLite"


def assert_valid_bundle(tc: unittest.TestCase, out_dir: Path, expected_harness: str):
    required = ["story.json", "shot_list.csv", "narration.md", "captions.en.srt", "captions.en.vtt", "storyboard.html"]
    for fn in required:
        p = out_dir / fn
        tc.assertTrue(p.is_file() and p.stat().st_size > 100, f"Missing or empty {p}")

    data = json.loads((out_dir / "story.json").read_text(encoding="utf-8"))
    tc.assertEqual(data["harness"], expected_harness)
    tc.assertEqual(len(data["hooks"]), 3)
    tc.assertGreaterEqual(len(data["beats"]), 5)
    tc.assertGreater(data["duration_s"], 20.0)

    # Verify monotonic beat timings and valid SVG frames on disk
    prior = 0.0
    for idx, b in enumerate(data["beats"], 1):
        tc.assertEqual(b["number"], idx)
        tc.assertGreaterEqual(b["in_s"], prior - 0.001)
        tc.assertGreater(b["out_s"], b["in_s"])
        prior = b["out_s"]
        svg_path = out_dir / b["image"]
        tc.assertTrue(svg_path.is_file(), f"Missing frame {svg_path}")
        svg = svg_path.read_text(encoding="utf-8")
        tc.assertTrue(svg.startswith("<svg ") and svg.strip().endswith("</svg>"))

    # Verify CSV shot count matches beats
    with (out_dir / "shot_list.csv").open("r", encoding="utf-8-sig") as fp:
        rows = list(csv.DictReader(fp))
    tc.assertEqual(len(rows), len(data["beats"]))

    # Verify SRT timestamp ordering
    srt = (out_dir / "captions.en.srt").read_text(encoding="utf-8")
    ts_pairs = re.findall(r"(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})", srt)
    tc.assertEqual(len(ts_pairs), len(data["beats"]))
    prev_end = -1.0
    for a, b in ts_pairs:
        def sec(s):
            h, m, rest = s.split(":")
            return int(h) * 3600 + int(m) * 60 + float(rest.replace(",", "."))
        sa, sb = sec(a), sec(b)
        tc.assertGreaterEqual(sa, prev_end - 0.001)
        tc.assertGreater(sb, sa)
        prev_end = sb

    # Verify VTT header & HTML embeds package cleanly
    vtt = (out_dir / "captions.en.vtt").read_text(encoding="utf-8")
    tc.assertTrue(vtt.startswith("WEBVTT"))
    html_txt = (out_dir / "storyboard.html").read_text(encoding="utf-8")
    tc.assertIn("const PKG =", html_txt)
    tc.assertNotIn("@@DATA@@", html_txt)


class TestStoryHarnesses(unittest.TestCase):
    def test_article_to_story_on_nasa_lake_mead_html(self):
        src = GEOFILMS_PAGES / "lake.html"
        self.assertTrue(src.is_file())
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "article"
            build_article_story(str(src), out, slug="lake_mead_test")
            assert_valid_bundle(self, out, "article-to-story")
            d = json.loads((out / "story.json").read_text())
            self.assertGreaterEqual(len(d["verified_facts"]), 3)
            self.assertTrue(any("27 percent" in f["statement"] or "1937" in f["statement"] for f in d["verified_facts"]))

    def test_book_chapter_to_story_on_synthetic_chapter(self):
        chapter_md = """# Chapter III: Struggle for Existence

In nature, organisms increase at a geometric ratio, so every living species must face a fierce struggle for survival. Darwin compared this intricate balance to a tangled web of complex relations binding plants, insects, and birds across a meadow.

"Nothing is easier than to admit in words the truth of the universal struggle for life," Darwin observed, "yet nothing is more difficult than constantly to bear this conclusion in mind."

Over generations, even tiny variations in beak shape or seed dispersal determine which lineages survive drought, winter storms, and fierce competition.

By the end of the chapter, nature resembles a vast branching tree whose living twigs grow out of ancient stems shaped by time and scarcity.
"""
        with tempfile.TemporaryDirectory() as td:
            ch = Path(td) / "darwin_ch3.md"
            ch.write_text(chapter_md, encoding="utf-8")
            out = Path(td) / "book"
            build_chapter_story(ch, out, slug="darwin_test")
            assert_valid_bundle(self, out, "book-chapter-to-story")
            d = json.loads((out / "story.json").read_text())
            self.assertEqual(len(d["extras"]["tension_curve"]), 6)
            self.assertGreaterEqual(len(d["extras"]["metaphor_sentences"]), 1)
            self.assertGreaterEqual(len(d["quotes"]), 1)

    def test_newspaper_to_story_on_usace_dvids_dispatch(self):
        src = GEOFILMS_PAGES / "lockvid.html"
        self.assertTrue(src.is_file())
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "news"
            build_newspaper_story(str(src), out, masthead="U.S. Army Corps of Engineers · DVIDS", coords="41.8884°N, 87.6064°W", slug="lock_news")
            assert_valid_bundle(self, out, "newspaper-to-story")
            d = json.loads((out / "story.json").read_text())
            self.assertEqual(d["extras"]["masthead"], "U.S. Army Corps of Engineers · DVIDS")
            self.assertIn("map_to_ground_cue_sheet", d["render_manifest"])
            self.assertEqual(d["extras"]["map_to_ground_cue_sheet"]["coords"], "41.8884°N, 87.6064°W")

    def test_github_project_to_story_on_local_fastnoiselite_fork(self):
        self.assertTrue(FASTNOISE_FORK.is_dir())
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "gh"
            build_github_story(str(FASTNOISE_FORK), out, slug="fastnoiselite_test")
            assert_valid_bundle(self, out, "github-project-to-story")
            d = json.loads((out / "story.json").read_text())
            self.assertGreater(len(d["extras"]["languages_bytes"]), 0)
            self.assertIn("MIT", d["extras"]["license"])

    def test_all_four_skill_templates_exist(self):
        for name in ["article-to-story", "book-chapter-to-story", "newspaper-to-story", "github-project-to-story"]:
            sk = ROOT / "skills" / name / "SKILL.md"
            self.assertTrue(sk.is_file(), f"Missing {sk}")
            txt = sk.read_text(encoding="utf-8")
            self.assertIn(f"name: {name}", txt)


if __name__ == "__main__":
    unittest.main()
