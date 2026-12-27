#!/usr/bin/env python3
"""Unit test suite for Teleion Open Media Lab.

Validates:
  - Live-verified catalog schema, HTTP-200 status, 6 categories, strict license allowlist
  - Per-clip & total download disk cap enforcement + commercial license rejection
  - Frame-level telemetry math (Rec.709 luminance, 3x3 Sobel edge energy, optical motion, RGB/HSV entropy)
  - Pure-Python RGBA PNG encoder, HUD banners, telemetry card, and FFmpeg variation filtergraphs
  - Real rendered outputs (contact sheet PNG, <= 8 MB showcase MP4 with 0 black seconds, < 65 MB disk budget)
  - Cross-lab article-to-story provenance verification
  - Offline Open.html viewer integrity
  - Staged Intel bit drafts non-saving /bits/check scorecard (100% valid, 0 already_exists, avg >= 80)
  - Zero hardcoded local home paths (/Users/<name>/) across all text files
"""

from __future__ import annotations

import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

import media_lab_runner as runner  # noqa: E402
import scout_catalog as scout  # noqa: E402


class TestOpenMediaLab(unittest.TestCase):
    def test_catalog_schema_and_http_200_verification(self) -> None:
        cat_path = REPO_ROOT / "catalog" / "open_video_catalog.json"
        self.assertTrue(cat_path.exists(), "open_video_catalog.json must exist")
        cat = json.loads(cat_path.read_text(encoding="utf-8"))

        entries = cat["entries"]
        self.assertGreaterEqual(len(entries), 35, "Catalog must contain >= 35 verified HTTP-200 sources")
        self.assertEqual(cat["summary"]["verified_http_200_count"], len(entries))
        self.assertEqual(cat["summary"]["dropped_non_200_count"], 0)

        # Verify all 6 categories represented
        for cat_key in scout.VALID_CATEGORIES:
            self.assertGreaterEqual(cat["summary"]["by_category"].get(cat_key, 0), 5, f"Category {cat_key} under-populated")

        ids_seen: set[str] = set()
        for e in entries:
            self.assertNotIn(e["id"], ids_seen, f"Duplicate catalog id: {e['id']}")
            ids_seen.add(e["id"])
            self.assertEqual(e["http_status"], 200, f"Entry {e['id']} not HTTP 200")
            self.assertIn(e["license"], scout.ALLOWED_LICENSES, f"Unapproved license on {e['id']}")
            self.assertIn(e["category"], scout.VALID_CATEGORIES)
            self.assertTrue(e["url"].startswith("https://"))
            self.assertTrue(e["recommended_labs"], f"Missing recommended_labs on {e['id']}")
            self.assertTrue(set(e["recommended_labs"]).issubset(scout.VALID_LABS))
            self.assertTrue(e["learning_objectives"], f"Missing learning_objectives on {e['id']}")

    def test_catalog_markdown_exists_and_complete(self) -> None:
        md_path = REPO_ROOT / "catalog" / "OPEN_MEDIA_CATALOG.md"
        self.assertTrue(md_path.exists())
        text = md_path.read_text(encoding="utf-8")
        for label in scout.VALID_CATEGORIES.values():
            self.assertIn(label, text)
        self.assertNotRegex(text, r"/Users/[A-Za-z0-9._-]+/")

    def test_license_guardrail_blocks_commercial(self) -> None:
        runner.verify_license_allowed("US Federal Government Public Domain (17 U.S.C. § 105)")
        runner.verify_license_allowed("CC0 1.0 Universal")
        runner.verify_license_allowed("CC-BY 4.0")
        with self.assertRaises(ValueError):
            runner.verify_license_allowed("All Rights Reserved (Commercial Stock)")
        with self.assertRaises(ValueError):
            runner.verify_license_allowed("Proprietary")

    def test_download_cap_enforcement_blocks_oversized(self) -> None:
        fake_entry = {
            "id": "oversized-test-clip",
            "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
            "direct_asset_url": "https://example.gov/huge_clip.mp4",
        }

        class _FakeResp:
            headers = {"Content-Length": str(20 * 1024 * 1024)}  # 20 MB > 12 MB cap

            def __enter__(self) -> "_FakeResp":
                return self

            def __exit__(self, *args: object) -> None:
                return None

            def read(self, n: int = -1) -> bytes:
                return b""

        with tempfile.TemporaryDirectory() as td:
            dest = Path(td)
            with mock.patch("urllib.request.urlopen", return_value=_FakeResp()):
                with self.assertRaises(ValueError):
                    runner.download_clip(fake_entry, dest, max_clip_mb=12.0, remaining_budget_mb=25.0)
            self.assertEqual(list(dest.iterdir()), [], "Aborted download must not leave stray files")

        # Streaming overflow check when Content-Length is missing
        class _StreamingHugeResp:
            headers: dict[str, str] = {}

            def __init__(self) -> None:
                self._left = 10

            def __enter__(self) -> "_StreamingHugeResp":
                return self

            def __exit__(self, *args: object) -> None:
                return None

            def read(self, n: int = 65536) -> bytes:
                if self._left <= 0:
                    return b""
                self._left -= 1
                return b"\x00" * 65536

        with tempfile.TemporaryDirectory() as td:
            dest = Path(td)
            with mock.patch("urllib.request.urlopen", return_value=_StreamingHugeResp()):
                with self.assertRaises(ValueError):
                    runner.download_clip(fake_entry, dest, max_clip_mb=0.1, remaining_budget_mb=1.0)
            self.assertEqual(list(dest.iterdir()), [], "Stream-aborted download must clean up .part file")

    def test_frame_visual_metrics_sobel_entropy_and_motion(self) -> None:
        w, h = 24, 16
        # Flat dark frame -> low luma, 0 Sobel, 0 entropy
        flat_rgb = bytes([16, 16, 16] * (w * h))
        m_flat, luma_flat = runner.compute_frame_metrics(flat_rgb, w, h)
        self.assertAlmostEqual(m_flat["mean_luminance"], 16.0, places=1)
        self.assertEqual(m_flat["sobel_edge_energy"], 0.0)
        self.assertEqual(m_flat["rgb_color_entropy_bits"], 0.0)

        # High-contrast colorful gradient + vertical edge bar
        buf = bytearray(w * h * 3)
        buf_shifted = bytearray(w * h * 3)
        for y in range(h):
            for x in range(w):
                idx = (y * w + x) * 3
                r = 230 if (x % 4) < 2 else 30
                g = (y * 16) % 256
                b = (x * 11) % 256
                buf[idx : idx + 3] = bytes((r, g, b))
                # Shift pattern by 1 pixel horizontally for motion test
                sx = (x + 1) % w
                r2 = 230 if (sx % 4) < 2 else 30
                buf_shifted[idx : idx + 3] = bytes((r2, g, b))

        m_rich, luma_rich = runner.compute_frame_metrics(bytes(buf), w, h)
        _, luma_shifted = runner.compute_frame_metrics(bytes(buf_shifted), w, h)

        self.assertGreater(m_rich["mean_luminance"], m_flat["mean_luminance"])
        self.assertGreater(m_rich["sobel_edge_energy"], 50.0)
        self.assertGreater(m_rich["rgb_color_entropy_bits"], 1.5)
        self.assertGreater(m_rich["hsv_color_entropy_bits"], 1.0)

        motion_zero = runner.compute_optical_motion_proxy(luma_rich, luma_rich, w, h)
        motion_pos = runner.compute_optical_motion_proxy(luma_rich, luma_shifted, w, h)
        self.assertEqual(motion_zero, 0.0)
        self.assertGreater(motion_pos, 5.0)

    def test_pure_python_png_and_hud_cards(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            banner = runner.write_banner_png(tdp / "b.png", 320, 48, "TEST TITLE", "SUBTITLE 123")
            data = banner.read_bytes()
            self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertIn(b"IHDR", data)
            self.assertIn(b"IEND", data)

            card = runner.write_telemetry_card_png(
                tdp / "c.png",
                420,
                310,
                {
                    "source_agency": "NASA",
                    "title": "ISS Earth Flyover",
                    "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
                    "recommended_labs": ["geofilms", "omnilayer"],
                },
                {
                    "mean_luminance": 92.4,
                    "luminance_std": 41.2,
                    "sobel_edge_energy": 55.1,
                    "optical_motion_proxy": 12.8,
                    "rgb_color_entropy_bits": 3.8,
                    "hsv_color_entropy_bits": 2.9,
                },
                {"width": 640, "height": 360, "fps": 29.97, "codec": "h264", "file_size_mb": 4.5},
            )
            self.assertTrue(card.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

    def test_variation_filter_builders(self) -> None:
        for var in runner.VARIATIONS:
            expr = runner.build_variation_filter_expr(var["key"], 400, 224)
            self.assertIn("scale=400:224", expr)
        with self.assertRaises(ValueError):
            runner.build_variation_filter_expr("nonexistent_look", 400, 224)

    def test_real_rendered_outputs_and_disk_budget(self) -> None:
        rep_path = REPO_ROOT / "outputs" / "telemetry_report.json"
        sheet_path = REPO_ROOT / "outputs" / "gov_media_variations_contact_sheet.png"
        mp4_path = REPO_ROOT / "outputs" / "Gov-Open-Media-Variations-Showcase.mp4"

        self.assertTrue(rep_path.exists())
        self.assertTrue(sheet_path.exists())
        self.assertTrue(mp4_path.exists())

        self.assertTrue(sheet_path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertLessEqual(mp4_path.stat().st_size, 8 * 1024 * 1024, "Showcase MP4 must be <= 8 MB")

        rep = json.loads(rep_path.read_text(encoding="utf-8"))
        self.assertEqual(len(rep["clips"]), 3, "Must process 3 distinct downloaded public-domain clips")
        self.assertEqual(len(rep["variations"]), 5, "Must compare Original + 4 distinct shader variations")
        self.assertLessEqual(rep["guardrails"]["actual_total_download_mb"], 25.0)
        self.assertLess(rep["guardrails"]["actual_rendered_outputs_mb"], 25.0)
        self.assertTrue(rep["guardrails"]["within_65mb_total_budget"])
        self.assertEqual(rep["outputs"]["showcase_video"]["black_seconds"], 0)
        self.assertTrue(rep["outputs"]["showcase_video"]["within_8mb_cap"])

        # Check total workspace disk size strictly < 65 MB
        total_bytes = sum(p.stat().st_size for p in REPO_ROOT.rglob("*") if p.is_file())
        self.assertLess(total_bytes, 65 * 1024 * 1024, f"Workspace size {total_bytes/1e6:.2f} MB must be < 65 MB")

    def test_cross_lab_story_ingestion_provenance(self) -> None:
        prov_path = REPO_ROOT / "outputs" / "story_ingest_demo" / "provenance.json"
        sb_path = REPO_ROOT / "outputs" / "story_ingest_demo" / "storyboard.html"
        self.assertTrue(prov_path.exists())
        self.assertTrue(sb_path.exists())
        prov = json.loads(prov_path.read_text(encoding="utf-8"))
        self.assertTrue(prov["all_passed"])
        self.assertGreaterEqual(prov["verified_claims"], 5)
        self.assertEqual(prov["verified_claims"], prov["total_claims"])

    def test_offline_open_html_viewer(self) -> None:
        html_path = REPO_ROOT / "Open.html"
        self.assertTrue(html_path.exists())
        content = html_path.read_text(encoding="utf-8")
        self.assertIn("const CATALOG =", content)
        self.assertIn("const TELEMETRY =", content)
        self.assertIn("outputs/gov_media_variations_contact_sheet.png", content)
        self.assertIn("outputs/Gov-Open-Media-Variations-Showcase.mp4", content)
        self.assertNotIn('<script src="http', content)

    def test_staged_intel_bits_quality_and_constraints(self) -> None:
        draft_path = REPO_ROOT / "intel" / "open_media_bits_draft.json"
        self.assertTrue(draft_path.exists())
        doc = json.loads(draft_path.read_text(encoding="utf-8"))
        self.assertTrue(doc.get("staged_only"))

        bits = doc["bits"]
        self.assertGreaterEqual(len(bits), 6)
        self.assertLessEqual(len(bits), 8)

        for bit in bits:
            self.assertLessEqual(len(bit["topic"]), 40)
            self.assertNotIn("(", bit["topic"])
            self.assertNotIn(")", bit["topic"])
            self.assertRegex(bit["at"], r"^\d{4}-\d{2}-\d{2}$")
            self.assertTrue(bit["link"].startswith("https://"))
            for conn in bit.get("connections", []):
                self.assertIsInstance(conn["strength"], int)
                self.assertGreaterEqual(conn["strength"], 1)
                self.assertLessEqual(conn["strength"], 100)
                self.assertLessEqual(len(conn["why"]), 160)
                self.assertNotIn("http://", conn["why"])
                self.assertNotIn("https://", conn["why"])
            if "in_languages" in bit and "es" in bit["in_languages"]:
                self.assertLessEqual(len(bit["in_languages"]["es"]["short"]), 120)

        rep = doc.get("check_report", {})
        self.assertTrue(rep.get("all_passed"), f"Non-saving /bits/check must pass 100%: {rep}")
        self.assertEqual(rep.get("valid_count"), len(bits))
        self.assertEqual(rep.get("already_exists_count"), 0)
        self.assertGreaterEqual(rep.get("avg_value_score", 0.0), 80.0)

    def test_zero_local_home_paths_in_text_files(self) -> None:
        home_re = re.compile(r"/Users/[A-Za-z0-9._-]+/")
        text_exts = {".py", ".md", ".json", ".html", ".csv", ".srt", ".vtt", ".svg", ".txt"}
        violations: list[str] = []
        for p in REPO_ROOT.rglob("*"):
            if not p.is_file() or p.suffix.lower() not in text_exts:
                continue
            if "fetched_sources" in p.parts or "__pycache__" in p.parts:
                continue
            txt = p.read_text(encoding="utf-8", errors="replace")
            if home_re.search(txt):
                violations.append(str(p.relative_to(REPO_ROOT)))
        self.assertEqual(violations, [], f"Found hardcoded local home paths in: {violations}")


if __name__ == "__main__":
    unittest.main()
