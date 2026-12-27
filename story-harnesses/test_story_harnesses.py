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

import any_to_story
import article_to_story
import book_chapter_to_story
import github_project_to_story
import hook_variants
import newspaper_to_story
import style_engine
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


class TestStyleEngine(unittest.TestCase):
    EXPECTED_PACKS = (
        "documentary_atlas",
        "viral_short_hook",
        "technical_explainer",
        "investigative_timeline",
        "cinematic_noir",
        "data_journalism",
        "archival_broadsheet",
        "educational_visual",
    )

    def test_all_8_style_packs_loaded_and_defined(self):
        packs = style_engine.load_style_packs()
        self.assertEqual(tuple(style_engine.list_style_packs()), self.EXPECTED_PACKS)
        for pid in self.EXPECTED_PACKS:
            p = packs[pid]
            self.assertEqual(p["pack_id"], pid)
            for key in ("name", "category", "aspect_ratio", "pacing", "palette", "safe_zone", "act_visual_styles"):
                self.assertIn(key, p, f"Pack {pid} missing {key}")

    def test_apply_all_8_style_packs_strict_valid(self):
        base = _sample_valid_story()
        orig_snapshot = copy.deepcopy(base)

        for pid in self.EXPECTED_PACKS:
            styled = style_engine.apply_style_pack(base, pid)
            self.assertEqual(base, orig_snapshot, "apply_style_pack must not mutate input")
            ok, errs, warns = validate_story(styled)
            self.assertTrue(ok, f"{pid} failed validation: {errs}")
            self.assertEqual(warns, [], f"{pid} emitted strict warnings: {warns}")
            self.assertEqual(styled["style_pack"]["pack_id"], pid)
            self.assertTrue(all(b["style_pack_id"] == pid for b in styled["beats"]))

            if pid == "viral_short_hook":
                self.assertEqual(styled["aspect_ratio"], "9:16")
                self.assertEqual(styled["style_pack"]["safe_zone"]["canvas"], "1080x1920")
                self.assertLessEqual(styled["beats"][0]["duration_s"], 3.8)
            elif pid == "archival_broadsheet":
                self.assertIn("zoom_box", styled["beats"][0]["style_layer"])
            elif pid == "data_journalism":
                self.assertIn("kpi_badge", styled["beats"][0]["style_layer"])
                self.assertIn("source_footer", styled["beats"][0]["style_layer"])
            elif pid == "investigative_timeline":
                self.assertIn("evidence_id", styled["beats"][0]["style_layer"])
                self.assertIn("contradiction_callout", styled["beats"][0]["style_layer"])
            elif pid == "cinematic_noir":
                self.assertEqual(styled["beats"][0]["style_layer"]["letterbox"], "2.39:1 monochrome-amber")
            elif pid == "educational_visual":
                self.assertIn("pedagogy_step", styled["beats"][0]["style_layer"])
            elif pid == "technical_explainer":
                self.assertIn("explainer_stage", styled["beats"][0]["style_layer"])

    def test_insert_beat_between_composition(self):
        base = style_engine.apply_style_pack(_sample_valid_story(), "documentary_atlas")
        n0 = len(base["beats"])

        # Insert in the middle (between beat #2 and #3)
        mid = style_engine.insert_beat_between(
            base,
            after_index=2,
            layer_spec={
                "layer_type": "kpi_counter",
                "title": "Inserted KPI Pulse",
                "narration": "Check the verified 2000 baseline metric before jumping 22 years ahead.",
                "duration_s": 4.5,
            },
            style_id="data_journalism",
        )
        self.assertEqual(len(mid["beats"]), n0 + 1)
        self.assertEqual(mid["beats"][2]["title"], "Inserted KPI Pulse")
        self.assertEqual(mid["beats"][2]["custom_layer"]["layer_type"], "kpi_counter")
        self.assertEqual(mid["beats"][2]["style_pack_id"], "data_journalism")
        ok, errs, warns = validate_story(mid)
        self.assertTrue(ok, errs)
        self.assertEqual(warns, [], warns)

        # Insert at start (after_index=0) and end
        at_start = style_engine.insert_beat_between(
            mid, after_index=0, layer_spec={"layer_type": "transition_bumper", "title": "Cold Bumper"}
        )
        at_end = style_engine.insert_beat_between(
            at_start, after_index=len(at_start["beats"]), layer_spec={"layer_type": "analogy_overlay", "title": "Closing Analogy"}
        )
        self.assertEqual(len(at_end["beats"]), n0 + 3)
        ok2, errs2, warns2 = validate_story(at_end)
        self.assertTrue(ok2, errs2)
        self.assertEqual(warns2, [], warns2)

    def test_mix_styles_multi_pack_transitions_and_insert(self):
        base = _sample_valid_story()
        mixed = style_engine.mix_styles(
            base,
            {
                1: "viral_short_hook",
                2: "documentary_atlas",
                3: "investigative_timeline",
                4: "cinematic_noir",
            },
        )
        self.assertEqual(mixed["style_pack"]["pack_id"], "mixed_custom")
        self.assertEqual(
            [b["style_pack_id"] for b in mixed["beats"]],
            ["viral_short_hook", "documentary_atlas", "investigative_timeline", "cinematic_noir"],
        )
        self.assertEqual(len(mixed["style_transitions"]), 3)
        ok, errs, warns = validate_story(mixed)
        self.assertTrue(ok, errs)
        self.assertEqual(warns, [], warns)

        # Chain insert_beat_between on top of mixed story
        chained = style_engine.insert_beat_between(
            mixed,
            after_index=2,
            layer_spec={"layer_type": "contradiction_callout", "title": "Date Gap Audit"},
            style_id="data_journalism",
        )
        self.assertEqual(len(chained["beats"]), 5)
        self.assertGreaterEqual(len(chained["style_transitions"]), 3)
        ok2, errs2, warns2 = validate_story(chained)
        self.assertTrue(ok2, errs2)
        self.assertEqual(warns2, [], warns2)


class TestHookVariants(unittest.TestCase):
    def test_generates_3_distinct_source_grounded_hooks(self):
        base = _sample_valid_story()
        variants = hook_variants.generate_hook_variants(base)
        self.assertEqual([v["variant_id"] for v in variants], ["curiosity_gap", "contrarian_data", "visual_cold_open"])
        self.assertEqual([v["slot"] for v in variants], ["A", "B", "C"])
        claims = [v["question_or_claim"] for v in variants]
        self.assertEqual(len(set(claims)), 3, f"Hook variants must be distinct: {claims}")
        for v in variants:
            self.assertTrue(2.0 <= v["duration_s"] <= 12.0)
            self.assertGreaterEqual(len(v["visual_cue"]), 10)
            self.assertGreaterEqual(len(v["retention_rationale"]), 15)
            self.assertTrue(v["source_anchors"])

    def test_select_hook_variant_updates_beat0_strict_valid(self):
        base = style_engine.apply_style_pack(_sample_valid_story(), "viral_short_hook")
        for vid in ("curiosity_gap", "contrarian_data", "visual_cold_open"):
            attached = hook_variants.attach_hook_variants(base, active_variant=vid, style_pack_id="viral_short_hook")
            chosen = next(v for v in attached["hook_variants"] if v["variant_id"] == vid)
            self.assertEqual(attached["hook"]["question_or_claim"], chosen["question_or_claim"])
            self.assertEqual(attached["beats"][0]["narration"], chosen["question_or_claim"])
            ok, errs, warns = validate_story(attached)
            self.assertTrue(ok, f"{vid} errors: {errs}")
            self.assertEqual(warns, [], f"{vid} warnings: {warns}")


class TestAnyToStoryRouter(unittest.TestCase):
    def test_auto_detects_all_source_types_and_formats(self):
        self.assertEqual(
            any_to_story.detect_source_type(str(HERE.parents[2] / "forks/delaunator"))["detected_type"],
            "github_project",
        )
        self.assertEqual(
            any_to_story.detect_source_type(str(HERE.parent / "geofilms/work/pages/lake.html"))["detected_type"],
            "article",
        )
        self.assertEqual(
            any_to_story.detect_source_type(str(HERE.parent / "geofilms/work/pages/lockvid.html"))["detected_type"],
            "newspaper",
        )
        self.assertEqual(
            any_to_story.detect_source_type(str(HERE.parent / "WORKPLAN.md"))["detected_type"],
            "book_chapter",
        )

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            csv_p = tdir / "reservoir_levels.csv"
            csv_p.write_text("date,elevation_ft,capacity_pct\n2000-07-06,1199.97,95\n2022-07-18,1041.30,27\n", encoding="utf-8")
            det_csv = any_to_story.detect_source_type(str(csv_p))
            self.assertEqual(det_csv["detected_type"], "article")
            self.assertEqual(det_csv["input_format"], "csv")

            gh_json = tdir / "repo_meta.json"
            gh_json.write_text(json.dumps({
                "full_name": "mapbox/delaunator",
                "description": "Fast 2D Delaunay triangulation library",
                "stargazers_count": 3200,
                "forks_count": 320,
                "default_branch": "main",
                "pushed_at": "2026-12-27T00:00:00Z",
                "language": "JavaScript",
            }), encoding="utf-8")
            self.assertEqual(any_to_story.detect_source_type(str(gh_json))["detected_type"], "github_project")

            news_json = tdir / "archive_clip.json"
            news_json.write_text(json.dumps({
                "lccn": "sn83030214",
                "newspaper": "Chicago Archival Tribune",
                "headline": "Harbor Lock Opens for Spring Traffic",
                "dateline": "Chicago, IL",
                "date": "2026-04-15",
                "body": "CHICAGO — Commercial and recreational vessels transited the lock following winter maintenance.",
            }), encoding="utf-8")
            self.assertEqual(any_to_story.detect_source_type(str(news_json))["detected_type"], "newspaper")

    def test_any_to_story_csv_and_json_cli_strict(self):
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            csv_p = tdir / "basin_metrics.csv"
            csv_p.write_text(
                "date,basin,elevation_ft,capacity_pct\n"
                "2000-07-06,Lake Mead,1199.97,95\n"
                "2010-07-06,Lake Mead,1084.20,42\n"
                "2022-07-18,Lake Mead,1041.30,27\n",
                encoding="utf-8",
            )
            out_csv = tdir / "csv_out"
            rc = any_to_story.main([
                str(csv_p),
                "-o", str(out_csv),
                "--style-pack", "data_journalism",
                "--hook", "contrarian_data",
            ])
            self.assertEqual(rc, 0)
            story = json.loads((out_csv / "story.json").read_text(encoding="utf-8"))
            self.assertEqual(story["style_pack"]["pack_id"], "data_journalism")
            self.assertEqual(len(story["hook_variants"]), 3)
            self.assertTrue((out_csv / "comparison_storyboard.html").is_file())

            # Structured JSON report
            rpt_p = tdir / "metrics_report.json"
            rpt_p.write_text(json.dumps({
                "title": "Public Grid Reliability Snapshot",
                "published_date": "2026-06-10",
                "summary": "Verified regional grid metrics covering 48 substations across 12 counties.",
                "substations": 48,
                "counties": 12,
                "uptime_percent": 99.94,
            }), encoding="utf-8")
            out_json = tdir / "json_out"
            rc2 = any_to_story.main([
                str(rpt_p),
                "-o", str(out_json),
                "--mix-styles", "1:viral_short_hook,3:data_journalism,5:educational_visual",
            ])
            self.assertEqual(rc2, 0)
            story2 = json.loads((out_json / "story.json").read_text(encoding="utf-8"))
            self.assertEqual(story2["style_pack"]["pack_id"], "mixed_custom")
            self.assertGreaterEqual(len(story2["style_transitions"]), 2)

    def test_any_to_story_all_styles_cli_real_sources(self):
        lake = HERE.parent / "geofilms/work/pages/lake.html"
        repo = HERE.parents[2] / "forks/delaunator"
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "matrix"
            showcase = out_dir / "test_showcase.html"
            rc = any_to_story.main([
                str(lake),
                str(repo),
                "--source-url", "https://science.nasa.gov/earth/earth-observatory/lake-mead-keeps-dropping-150111/",
                "--source-url", "https://github.com/mapbox/delaunator",
                "--all-styles",
                "-o", str(out_dir),
                "--showcase-html", str(showcase),
            ])
            self.assertEqual(rc, 0)
            self.assertTrue(showcase.is_file())
            self.assertLess(showcase.stat().st_size, 1_500_000)
            html_txt = showcase.read_text(encoding="utf-8")
            self.assertIn("Lake Mead Keeps Dropping", html_txt)
            self.assertIn("delaunator", html_txt)
            self.assertNotIn("/Users/" + "taylor", html_txt)
            for pid in TestStyleEngine.EXPECTED_PACKS:
                self.assertIn(pid, html_txt)

    def test_showcase_and_skill_deliverables_present_and_clean(self):
        showcase = HERE / "style_matrix_showcase.html"
        skill = HERE / "skills/any-to-story/SKILL.md"
        self.assertTrue(showcase.is_file(), "Missing style_matrix_showcase.html")
        self.assertTrue(skill.is_file(), "Missing skills/any-to-story/SKILL.md")
        self.assertLess(showcase.stat().st_size, 1_500_000)
        txt = showcase.read_text(encoding="utf-8")
        self.assertNotIn("/Users/" + "taylor", txt)
        self.assertNotIn("drive." + "google.com", txt)
        self.assertNotIn("@" + "gmail.com", txt)


if __name__ == "__main__":
    unittest.main()
