"""Comprehensive unit & end-to-end integration tests for Teleion Content-to-Story harnesses."""

from __future__ import annotations

import csv
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.exporter import export_story_package
from core.hooks import generate_hooks
from core.narration import build_srt, build_vtt
from core.provenance import audit_package_provenance, locate_anchor, verify_claim_against_source
from core.schema import SourceAnchor, VerifiedClaim
from harnesses.article_to_story import build_article_story
from harnesses.book_chapter_to_story import build_book_chapter_story
from harnesses.github_project_to_story import build_github_project_story
from harnesses.newspaper_to_story import build_newspaper_story


def _parse_srt_timestamps(srt_text: str) -> list[tuple[float, float]]:
    pairs = []
    for line in srt_text.splitlines():
        if " --> " in line:
            a, b = line.split(" --> ")
            def to_s(tc: str) -> float:
                h, m, s = tc.replace(",", ".").split(":")
                return int(h) * 3600 + int(m) * 60 + float(s)
            pairs.append((to_s(a), to_s(b)))
    return pairs


class TestCoreAndProvenance(unittest.TestCase):
    def test_provenance_detects_ungrounded_and_hallucinated_numbers(self) -> None:
        source = "As of July 18, 2022, Lake Mead was filled to just 27 percent of capacity, its lowest level since April 1937."
        anchor = locate_anchor(source, "filled to just 27 percent of capacity", "mead", "¶1")
        self.assertGreaterEqual(anchor.char_start, 0)

        good = VerifiedClaim(
            claim_id="C-01",
            text="Lake Mead was filled to just 27 percent of capacity.",
            category="metric",
            anchor=anchor,
            numeric_values=["27%"],
        )
        self.assertTrue(verify_claim_against_source(good, source))

        # Hallucinated number should FAIL verification
        bad_num = VerifiedClaim(
            claim_id="C-02",
            text="Lake Mead was filled to 99 percent of capacity.",
            category="metric",
            anchor=anchor,
            numeric_values=["99%"],
        )
        self.assertFalse(verify_claim_against_source(bad_num, source))

        # Hallucinated quote excerpt should FAIL verification
        bad_quote = VerifiedClaim(
            claim_id="C-03",
            text="Totally fabricated sentence not in source.",
            category="fact",
            anchor=SourceAnchor("mead", "¶99", "Totally fabricated sentence not in source."),
        )
        self.assertFalse(verify_claim_against_source(bad_quote, source))

    def test_hooks_always_three_distinct_strategies_and_copy(self) -> None:
        claims = [
            VerifiedClaim("C-01", "Water levels stood at 27 percent in July 2022.", "metric", SourceAnchor("s", "¶1", "Water levels stood at 27 percent in July 2022."), ["27", "2022"]),
            VerifiedClaim("C-02", "The reservoir supplies water to seven states and northern Mexico.", "fact", SourceAnchor("s", "¶2", "The reservoir supplies water to seven states and northern Mexico.")),
            VerifiedClaim("C-03", "Landsat satellites imaged the shrinking shoreline from orbit.", "fact", SourceAnchor("s", "¶3", "Landsat satellites imaged the shrinking shoreline from orbit.")),
        ]
        for medium in ("article", "book", "newspaper", "github"):
            hooks = generate_hooks("Test Subject", claims, medium=medium)
            self.assertEqual(len(hooks), 3)
            self.assertEqual(len({h.strategy for h in hooks}), 3)
            self.assertEqual(len({h.spoken_line for h in hooks}), 3, f"duplicate hook copy in {medium}")


class TestEndToEndHarnesses(unittest.TestCase):
    def _assert_valid_bundle(self, out_dir: Path, expected_harness: str) -> None:
        required = [
            "story.json",
            "provenance.json",
            "hooks.md",
            "beat-sheet.md",
            "shot-list.json",
            "shot-list.csv",
            "narration.md",
            "captions.en.srt",
            "captions.en.vtt",
            "storyboard.html",
        ]
        for fname in required:
            fp = out_dir / fname
            self.assertTrue(fp.exists(), f"missing {fname} in {out_dir}")
            self.assertGreater(fp.stat().st_size, 50, f"empty {fname} in {out_dir}")

        story = json.loads((out_dir / "story.json").read_text(encoding="utf-8"))
        prov = json.loads((out_dir / "provenance.json").read_text(encoding="utf-8"))
        self.assertEqual(story["harness"], expected_harness)
        self.assertTrue(prov["all_passed"], f"provenance audit failed: {prov}")
        self.assertGreaterEqual(prov["verified_claims"], 4)
        self.assertEqual(len(story["hooks"]), 3)
        self.assertEqual(len({h["spoken_line"] for h in story["hooks"]}), 3)

        # Verify every SVG frame exists and is valid XML-ish SVG
        for shot in story["shots"]:
            svg_path = out_dir / shot["frame_svg"]
            self.assertTrue(svg_path.exists(), f"missing frame {svg_path}")
            svg_txt = svg_path.read_text(encoding="utf-8")
            self.assertIn("<svg", svg_txt)
            self.assertIn("</svg>", svg_txt)

        # Verify CSV rows match shots count
        with (out_dir / "shot-list.csv").open(encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        self.assertEqual(len(rows), len(story["shots"]))

        # Verify SRT timestamps are strictly monotonic and within total_duration_s
        srt_pairs = _parse_srt_timestamps((out_dir / "captions.en.srt").read_text(encoding="utf-8"))
        self.assertGreater(len(srt_pairs), 0)
        prior = -1.0
        for a, b in srt_pairs:
            self.assertGreaterEqual(a, prior)
            self.assertGreater(b, a)
            self.assertLessEqual(b, story["total_duration_s"] + 0.1)
            prior = b

        # Verify HTML viewer embeds payload cleanly
        html_txt = (out_dir / "storyboard.html").read_text(encoding="utf-8")
        self.assertIn("const STORY =", html_txt)
        self.assertIn("Teleion Story Harnesses", html_txt)

    def test_01_article_to_story_real_nasa_lake_mead(self) -> None:
        src = ROOT / "examples/inputs/nasa_lake_mead.html"
        self.assertTrue(src.exists())
        with tempfile.TemporaryDirectory() as td:
            pkg, body = build_article_story(
                src.read_bytes(),
                str(src),
                source_url="https://science.nasa.gov/earth/earth-observatory/lake-mead-keeps-dropping-150111/",
                source_license="Public Domain (NASA Earth Observatory)",
            )
            export_story_package(pkg, Path(td), source_text=body)
            self._assert_valid_bundle(Path(td), "article-to-story")
            self.assertIn("Lake Mead", pkg.title)
            self.assertTrue(any("27" in c.text or "1937" in c.text for c in pkg.claims))

    def test_02_book_chapter_to_story_real_gutenberg_time_machine(self) -> None:
        src = ROOT / "examples/inputs/gutenberg_time_machine_pg35.txt"
        self.assertTrue(src.exists())
        with tempfile.TemporaryDirectory() as td:
            pkg, body = build_book_chapter_story(
                src.read_bytes(),
                str(src),
                chapter_num=1,
                source_url="https://www.gutenberg.org/ebooks/35",
            )
            export_story_package(pkg, Path(td), source_text=body)
            self._assert_valid_bundle(Path(td), "book-chapter-to-story")
            self.assertIn("Time Machine", pkg.title)
            self.assertIn("Introduction", pkg.title)
            self.assertIn("Time Traveller", pkg.metadata["characters"])

    def test_03_newspaper_to_story_real_loc_ny_tribune_1909(self) -> None:
        src = ROOT / "examples/inputs/loc_ny_tribune_1909_10_23.json"
        self.assertTrue(src.exists())
        with tempfile.TemporaryDirectory() as td:
            pkg, body = build_newspaper_story(
                src.read_bytes(),
                str(src),
                source_url="https://chroniclingamerica.loc.gov/lccn/sn83030214/1909-10-23/ed-1/seq-2/",
            )
            export_story_package(pkg, Path(td), source_text=body)
            self._assert_valid_bundle(Path(td), "newspaper-to-story")
            self.assertEqual(pkg.metadata["issue_date"], "October 23, 1909")
            self.assertTrue(all(s.lower_third is not None for s in pkg.shots))
            self.assertTrue(all("zoom_box" in s.metadata for s in pkg.shots))

    def test_04_github_project_to_story_teleion_generation_and_fastnoiselite(self) -> None:
        teleion = Path("/Users/taylor/projects/teleion-generation")
        self.assertTrue(teleion.exists())
        with tempfile.TemporaryDirectory() as td:
            pkg, corpus = build_github_project_story(teleion)
            export_story_package(pkg, Path(td), source_text=corpus)
            self._assert_valid_bundle(Path(td), "github-project-to-story")
            self.assertGreater(pkg.metadata["total_files"], 10)
            self.assertTrue(any("216" in c.text or "964" in c.text or "deterministic" in c.text.lower() for c in pkg.claims))

        fnl = teleion / "forks/FastNoiseLite"
        if fnl.exists():
            with tempfile.TemporaryDirectory() as td2:
                pkg2, corpus2 = build_github_project_story(fnl)
                export_story_package(pkg2, Path(td2), source_text=corpus2)
                self._assert_valid_bundle(Path(td2), "github-project-to-story")

    def test_05_unified_cli_and_skills_compliance(self) -> None:
        # Check unified CLI help
        res = subprocess.run([sys.executable, str(ROOT / "story_cli.py"), "--help"], capture_output=True, text=True, check=True)
        for name in ("article-to-story", "book-chapter-to-story", "newspaper-to-story", "github-project-to-story"):
            self.assertIn(name, res.stdout)
            skill_md = ROOT / "skills" / name / "SKILL.md"
            run_sh = ROOT / "skills" / name / "scripts" / "run.sh"
            self.assertTrue(skill_md.exists(), f"missing {skill_md}")
            self.assertTrue(run_sh.exists(), f"missing {run_sh}")
            content = skill_md.read_text(encoding="utf-8")
            self.assertTrue(content.startswith("---\n"), f"{skill_md} missing YAML frontmatter")
            self.assertIn(f"name: {name}", content)
            self.assertIn("description:", content)

    def test_06_persisted_validated_outputs_and_showcase(self) -> None:
        self.assertTrue((ROOT / "index.html").exists())
        expected = {
            "article-lake-mead": "article-to-story",
            "book-time-machine": "book-chapter-to-story",
            "newspaper-ny-tribune-1909": "newspaper-to-story",
            "github-teleion-generation": "github-project-to-story",
        }
        for folder, harness in expected.items():
            self._assert_valid_bundle(ROOT / "outputs" / folder, harness)


if __name__ == "__main__":
    unittest.main(verbosity=2)
