#!/usr/bin/env python3
"""Unit and end-to-end CLI test suite for all 4 Teleion source-to-story harnesses
and the story_schema.json / validate_story.py anti-date-conflation validator.
"""
from __future__ import annotations

import copy
import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import article_to_story
import book_chapter_to_story
import github_project_to_story
import newspaper_to_story
from validate_story import validate_story


def _sample_valid_story() -> dict:
    return {
        "schema_version": "1.0.0",
        "story_id": "sample-verified-story",
        "harness": "article-to-story",
        "title": "Sample Verified Story",
        "subtitle": "Testing schema compliance and anti-date-conflation locks.",
        "created_at": "2026-12-27T17:00:00+00:00",
        "aspect_ratio": "16:9",
        "duration_target_s": 20.0,
        "source": {
            "title": "Sample Article",
            "author": "Teleion Test Suite",
            "source_type": "article",
            "source_url": "https://example.org/sample",
            "published_date": "2022-07-22",
            "captured_date": "2022-07-03",
            "license_or_terms": "Public domain test fixture",
        },
        "hook": {
            "question_or_claim": "What changed between July 2000 and July 2022?",
            "hook_type": "question",
            "opening_visual": "High-contrast title plate over reservoir shoreline.",
            "duration_s": 5.0,
            "payoff_beat_id": "b03_compare",
        },
        "visual_mix_plan": {
            "distinct_styles": 3,
            "counts_by_style": {"motion_plate": 1, "satellite": 2, "diagram_plate": 1},
            "style_rationale": "Hook plate into two date-separated satellite frames and a closing citation card.",
        },
        "beats": [
            {
                "beat_id": "b01_hook",
                "index": 1,
                "act": "hook",
                "title": "Hook",
                "start_s": 0.0,
                "end_s": 5.0,
                "duration_s": 5.0,
                "visual_style": "motion_plate",
                "transition_in": "fade_in",
                "camera_move": "Slow push-in on title card.",
                "visual_prompt": "Opening question card over dark slate backdrop.",
                "on_screen_label": "ARTICLE · 2022-07-22 · Teleion Test Suite",
                "narration": "What changed between July 2000 and July 2022?",
                "audio_cue": {"music_mood": "Sparse pulse", "sfx": "Soft sub hit", "voice_pacing": "hook_crisp"},
                "citation": {"source_url": "https://example.org/sample", "captured_date": "2022-07-22", "attribution": "Teleion Test Suite"},
                "factual_status": "quoted_primary",
            },
            {
                "beat_id": "b02_baseline",
                "index": 2,
                "act": "evidence",
                "title": "2000 Baseline",
                "start_s": 5.0,
                "end_s": 10.0,
                "duration_s": 5.0,
                "visual_style": "satellite",
                "transition_in": "push_in",
                "camera_move": "Slow orthographic pan.",
                "visual_prompt": "Landsat 7 baseline acquired July 6, 2000.",
                "on_screen_label": "SATELLITE · 2000-07-06 · NASA/USGS",
                "narration": "In July 2000, the reservoir sat near capacity.",
                "audio_cue": {"music_mood": "Warm strings", "sfx": "Shutter tick", "voice_pacing": "measured"},
                "citation": {"source_url": "https://example.org/2000", "captured_date": "2000-07-06", "attribution": "NASA/USGS"},
                "factual_status": "measured_fact",
            },
            {
                "beat_id": "b03_compare",
                "index": 3,
                "act": "turn",
                "title": "2022 Comparison",
                "start_s": 10.0,
                "end_s": 15.0,
                "duration_s": 5.0,
                "visual_style": "satellite",
                "transition_in": "wipe_compare",
                "camera_move": "Horizontal comparison wipe.",
                "visual_prompt": "Landsat 9 image acquired July 3, 2022.",
                "on_screen_label": "SATELLITE · 2022-07-03 · NASA/USGS",
                "narration": "Twenty-two years later, exposed mineral rings mark the drop.",
                "audio_cue": {"music_mood": "Building pulse", "sfx": "Wipe sweep", "voice_pacing": "building"},
                "citation": {
                    "source_url": "https://example.org/2022",
                    "captured_date": "2022-07-03",
                    "attribution": "NASA/USGS",
                    "date_lock_note": "2022 frame is explicitly separated from the 2000 baseline by 22 years.",
                },
                "factual_status": "measured_fact",
            },
            {
                "beat_id": "b04_outro",
                "index": 4,
                "act": "synthesis",
                "title": "Summary",
                "start_s": 15.0,
                "end_s": 20.0,
                "duration_s": 5.0,
                "visual_style": "diagram_plate",
                "transition_in": "crossfade",
                "camera_move": "Static closing card.",
                "visual_prompt": "Summary metrics and source URLs.",
                "on_screen_label": "CREDITS · 2022-07-22 · Teleion Test Suite",
                "narration": "Every image carries its exact capture date.",
                "audio_cue": {"music_mood": "Resolving chord", "sfx": "Soft bell", "voice_pacing": "emphatic"},
                "citation": {"source_url": "https://example.org/sample", "captured_date": "2022-07-22", "attribution": "Teleion Test Suite"},
                "factual_status": "quoted_primary",
            },
        ],
    }


class TestValidator(unittest.TestCase):
    def test_schema_file_is_valid_json(self):
        schema = json.loads((HERE / "story_schema.json").read_text(encoding="utf-8"))
        self.assertEqual(schema["properties"]["schema_version"]["const"], "1.0.0")
        self.assertIn("beats", schema["required"])

    def test_valid_story_passes(self):
        ok, errs, _ = validate_story(_sample_valid_story())
        self.assertTrue(ok, errs)

    def test_rejects_date_conflation_without_date_lock_note(self):
        bad = _sample_valid_story()
        del bad["beats"][2]["citation"]["date_lock_note"]
        ok, errs, _ = validate_story(bad)
        self.assertFalse(ok)
        self.assertTrue(any("date_lock_note" in e for e in errs), errs)

    def test_rejects_missing_year_in_on_screen_label(self):
        bad = _sample_valid_story()
        bad["beats"][1]["on_screen_label"] = "SATELLITE · NASA/USGS"
        ok, errs, _ = validate_story(bad)
        self.assertFalse(ok)
        self.assertTrue(any("must include capture year" in e for e in errs), errs)

    def test_rejects_composite_without_caveat(self):
        bad = _sample_valid_story()
        bad["beats"][1]["citation"]["captured_date"] = "composite-service-no-single-capture-date"
        bad["beats"][1]["on_screen_label"] = "USGS IMAGERY · 2026"
        ok, errs, _ = validate_story(bad)
        self.assertFalse(ok)
        self.assertTrue(any("composite" in e.lower() for e in errs), errs)

    def test_rejects_non_contiguous_timings(self):
        bad = _sample_valid_story()
        bad["beats"][2]["start_s"] = 11.5
        ok, errs, _ = validate_story(bad)
        self.assertFalse(ok)
        self.assertTrue(any("non-contiguous" in e for e in errs), errs)

    def test_rejects_mismatched_visual_mix_plan(self):
        bad = _sample_valid_story()
        bad["visual_mix_plan"]["distinct_styles"] = 5
        ok, errs, _ = validate_story(bad)
        self.assertFalse(ok)
        self.assertTrue(any("distinct_styles" in e for e in errs), errs)


class TestFourHarnessesEndToEnd(unittest.TestCase):
    def _assert_bundle_outputs(self, out_dir: Path, expected_harness: str):
        story_p = out_dir / "story.json"
        html_p = out_dir / "storyboard.html"
        csv_p = out_dir / "shot_list.csv"
        srt_p = out_dir / "captions.en.srt"
        vtt_p = out_dir / "captions.en.vtt"
        for p in (story_p, html_p, csv_p, srt_p, vtt_p):
            self.assertTrue(p.is_file() and p.stat().st_size > 100, f"Missing or tiny output: {p}")

        story = json.loads(story_p.read_text(encoding="utf-8"))
        self.assertEqual(story["harness"], expected_harness)
        ok, errs, _ = validate_story(story)
        self.assertTrue(ok, errs)

        with csv_p.open(encoding="utf-8") as fp:
            rows = list(csv.DictReader(fp))
        self.assertEqual(len(rows), len(story["beats"]))
        html_text = html_p.read_text(encoding="utf-8")
        self.assertIn(story["title"], html_text)
        self.assertIn("Teleion Labs", html_text)
        self.assertIn("-->", srt_p.read_text(encoding="utf-8"))

        # Validate via CLI entrypoint too
        proc = subprocess.run(
            [sys.executable, str(HERE / "validate_story.py"), str(story_p)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("PASS", proc.stdout)

    def test_article_to_story_cli(self):
        lake_html = HERE.parent / "geofilms/work/pages/lake.html"
        self.assertTrue(lake_html.is_file())
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "article_out"
            rc = article_to_story.main([
                str(lake_html),
                "-o", str(out),
                "--source-url", "https://science.nasa.gov/earth/earth-observatory/lake-mead-keeps-dropping-150111/",
            ])
            self.assertEqual(rc, 0)
            self._assert_bundle_outputs(out, "article-to-story")

    def test_book_chapter_to_story_cli(self):
        workplan_md = HERE.parent / "WORKPLAN.md"
        self.assertTrue(workplan_md.is_file())
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "chapter_out"
            rc = book_chapter_to_story.main([
                str(workplan_md),
                "-o", str(out),
                "--author", "Teleion Public Data Research",
                "--published-date", "2026-12-27",
                "--source-url", "https://github.com/Amarel-Taylor-Scott/creative-ai-code-and-styles-directory",
            ])
            self.assertEqual(rc, 0)
            self._assert_bundle_outputs(out, "book-chapter-to-story")

    def test_newspaper_to_story_cli(self):
        lock_html = HERE.parent / "geofilms/work/pages/lockvid.html"
        self.assertTrue(lock_html.is_file())
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "news_out"
            rc = newspaper_to_story.main([
                str(lock_html),
                "-o", str(out),
                "--source-url", "https://www.dvidshub.net/video/1002692/chicago-harbor-lock-opening-day-2026",
                "--archival-date", "2014-10-28",
                "--archival-url", "https://science.nasa.gov/earth/earth-observatory/chicago-and-its-loop-84943/",
            ])
            self.assertEqual(rc, 0)
            self._assert_bundle_outputs(out, "newspaper-to-story")
            story = json.loads((out / "story.json").read_text(encoding="utf-8"))
            self.assertEqual(story["source"]["captured_date"], "2026-04-15")
            # Confirm 2014 archival frame and 2026 ground B-roll both exist with date-lock notes
            dates = [b["citation"]["captured_date"] for b in story["beats"]]
            self.assertIn("2014-10-28", dates)
            self.assertIn("2026-04-15", dates)

    def test_github_project_to_story_cli(self):
        repo_dir = HERE.parents[2] / "forks/delaunator"
        self.assertTrue(repo_dir.is_dir())
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "repo_out"
            rc = github_project_to_story.main([
                str(repo_dir),
                "-o", str(out),
                "--source-url", "https://github.com/mapbox/delaunator",
            ])
            self.assertEqual(rc, 0)
            self._assert_bundle_outputs(out, "github-project-to-story")


if __name__ == "__main__":
    unittest.main()
