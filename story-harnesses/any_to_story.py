#!/usr/bin/env python3
"""any_to_story.py — Universal Auto-Router, 8-Style Matrix Generator,
Multi-Hook A/B/C Engine & Interactive Comparison Storyboard Builder.

Accepts ANY local file, directory (GitHub repo), Markdown, HTML, JSON, CSV, or URL:
  1. Auto-detects source type (`article`, `book_chapter`, `newspaper`, `github_project`).
  2. Builds a verified base story (using the appropriate Teleion harness or structured
     JSON/CSV ingestor).
  3. Applies a requested `--style-pack`, a cross-style `--mix-styles` map, OR
     `--all-styles` to generate the full 8-style comparison matrix plus a live
     multi-style + inserted-layer demo sequence.
  4. Attaches 3 source-grounded A/B/C hook variants (`curiosity_gap`,
     `contrarian_data`, `visual_cold_open`) via `hook_variants.py`.
  5. Strictly validates every generated story via `validate_story.py --strict-warnings`.
  6. Exports full bundles (`story.json`, `shot_list.csv`, `captions.en.srt`,
     `captions.en.vtt`, `storyboard.html`) AND an interactive Multi-Style &
     Multi-Hook Comparison Storyboard HTML!
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import re
import statistics
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import article_to_story
import book_chapter_to_story
import github_project_to_story
import newspaper_to_story
from hook_variants import VARIANT_ORDER, attach_hook_variants
from story_core import (
    STYLE_META,
    extract_iso_dates,
    slugify,
    utc_now_iso,
    write_story_bundle,
)
from style_engine import (
    apply_style_pack,
    get_style_pack,
    insert_beat_between,
    list_style_packs,
    load_style_packs,
    mix_styles,
)
from validate_story import validate_story

SOURCE_TYPE_TO_HARNESS = {
    "article": "article-to-story",
    "book_chapter": "book-chapter-to-story",
    "newspaper": "newspaper-to-story",
    "github_project": "github-project-to-story",
}

NEWS_KEYWORDS = (
    "dvidshub.net",
    "date taken:",
    "chroniclingamerica",
    "dateline",
    "for immediate release",
    "press release",
    "associated press",
    "army corps of engineers",
    "public-agency",
    "broadsheet",
)


def detect_source_type(input_ref: str) -> Dict[str, Any]:
    """Auto-detect source type (`article`, `book_chapter`, `newspaper`, `github_project`)
    from any local file, directory, Markdown, HTML, JSON, CSV, or URL."""
    signals: List[str] = []

    if input_ref.startswith(("http://", "https://")):
        low = input_ref.lower()
        if any(k in low for k in ("dvidshub.net", "chroniclingamerica", "press-release", "newspapers")):
            signals.append("url matches news/dispatch domain")
            st = "newspaper"
        else:
            signals.append("live http(s) editorial URL")
            st = "article"
        return {
            "detected_type": st,
            "routed_harness": SOURCE_TYPE_TO_HARNESS[st],
            "input_format": "url",
            "confidence": 0.90,
            "signals": signals,
        }

    path = Path(input_ref).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"Input path does not exist: {input_ref}")

    # 1. Directory -> GitHub / code repository
    if path.is_dir():
        if (path / ".git").exists():
            signals.append(".git directory detected")
        for marker in ("package.json", "pyproject.toml", "Cargo.toml", "go.mod", "README.md", "Makefile"):
            if (path / marker).is_file():
                signals.append(f"{marker} present")
        if not signals:
            signals.append("directory workspace routed to repository inspector")
        return {
            "detected_type": "github_project",
            "routed_harness": SOURCE_TYPE_TO_HARNESS["github_project"],
            "input_format": "directory",
            "confidence": 0.98 if ".git directory detected" in signals else 0.90,
            "signals": signals[:5],
        }

    ext = path.suffix.lower()

    # 2. JSON input
    if ext == ".json":
        raw_obj = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
        if isinstance(raw_obj, dict):
            if "schema_version" in raw_obj and "beats" in raw_obj:
                orig_type = str(raw_obj.get("source", {}).get("source_type", "article"))
                st = orig_type if orig_type in SOURCE_TYPE_TO_HARNESS else "article"
                signals.append("existing Teleion story.json spec")
                return {
                    "detected_type": st,
                    "routed_harness": SOURCE_TYPE_TO_HARNESS[st],
                    "input_format": "story_json",
                    "confidence": 0.99,
                    "signals": signals,
                }
            if any(k in raw_obj for k in ("full_name", "stargazers_count", "default_branch", "forks_count")):
                signals.append("GitHub API repository metadata keys")
                return {
                    "detected_type": "github_project",
                    "routed_harness": SOURCE_TYPE_TO_HARNESS["github_project"],
                    "input_format": "json",
                    "confidence": 0.96,
                    "signals": signals,
                }
            if any(k in raw_obj for k in ("lccn", "dateline", "newspaper", "edition", "masthead")):
                signals.append("newspaper/archival press metadata keys")
                return {
                    "detected_type": "newspaper",
                    "routed_harness": SOURCE_TYPE_TO_HARNESS["newspaper"],
                    "input_format": "json",
                    "confidence": 0.95,
                    "signals": signals,
                }
        signals.append("structured JSON dataset/report -> quantitative article synthesis")
        return {
            "detected_type": "article",
            "routed_harness": SOURCE_TYPE_TO_HARNESS["article"],
            "input_format": "json",
            "confidence": 0.88,
            "signals": signals,
        }

    # 3. CSV / TSV tabular data
    if ext in (".csv", ".tsv"):
        signals.append(f"tabular {ext.lstrip('.').upper()} dataset -> quantitative article synthesis")
        return {
            "detected_type": "article",
            "routed_harness": SOURCE_TYPE_TO_HARNESS["article"],
            "input_format": ext.lstrip("."),
            "confidence": 0.92,
            "signals": signals,
        }

    # 4. HTML / Markdown / Plain Text inspection
    raw = path.read_text(encoding="utf-8", errors="ignore")
    head_sample = raw[:35000]
    low = head_sample.lower()

    if ext in (".html", ".htm") or "<html" in low or "<p>" in low:
        news_hits = [kw for kw in NEWS_KEYWORDS if kw in low]
        if news_hits:
            signals.append(f"HTML dispatch cues: {', '.join(news_hits[:3])}")
            return {
                "detected_type": "newspaper",
                "routed_harness": SOURCE_TYPE_TO_HARNESS["newspaper"],
                "input_format": "html",
                "confidence": 0.93,
                "signals": signals,
            }
        signals.append("HTML editorial document")
        return {
            "detected_type": "article",
            "routed_harness": SOURCE_TYPE_TO_HARNESS["article"],
            "input_format": "html",
            "confidence": 0.94,
            "signals": signals,
        }

    # Markdown / plain text
    news_hits = [kw for kw in NEWS_KEYWORDS if kw in low]
    if news_hits or re.search(r"^[A-Z]{3,}(?:,\s*[A-Z.]{2,})?\s+[—–-]{1,2}\s+", raw[:400], re.M):
        signals.append(f"news/dateline cues: {', '.join(news_hits[:2]) or 'uppercase city dateline'}")
        return {
            "detected_type": "newspaper",
            "routed_harness": SOURCE_TYPE_TO_HARNESS["newspaper"],
            "input_format": ext.lstrip(".") or "text",
            "confidence": 0.89,
            "signals": signals,
        }

    h2_count = len(re.findall(r"^#{2,3}\s+", raw, re.M))
    word_count = len(raw.split())
    chapter_cue = bool(re.search(r"(?im)^(?:#+\s*)?(?:chapter|part|book|prologue|epilogue)\b|project gutenberg", raw[:2500]))
    if chapter_cue or (h2_count >= 3 and word_count >= 350) or word_count >= 900:
        if chapter_cue:
            signals.append("explicit chapter/manuscript header")
        if h2_count >= 3:
            signals.append(f"{h2_count} multi-section headings")
        signals.append(f"long-form prose ({word_count:,} words)")
        return {
            "detected_type": "book_chapter",
            "routed_harness": SOURCE_TYPE_TO_HARNESS["book_chapter"],
            "input_format": ext.lstrip(".") or "markdown",
            "confidence": 0.91 if chapter_cue else 0.85,
            "signals": signals[:4],
        }

    signals.append(f"short editorial text/markdown ({word_count} words)")
    return {
        "detected_type": "article",
        "routed_harness": SOURCE_TYPE_TO_HARNESS["article"],
        "input_format": ext.lstrip(".") or "text",
        "confidence": 0.84,
        "signals": signals,
    }


def _ingest_csv_as_article(path: Path, source_url: Optional[str] = None) -> Dict[str, Any]:
    """Parse a CSV/TSV file into strictly verified quantitative facts (zero fabrication)."""
    delim = "\t" if path.suffix.lower() == ".tsv" else ","
    with path.open("r", encoding="utf-8", errors="ignore", newline="") as fp:
        reader = csv.DictReader(fp, delimiter=delim)
        headers = [h.strip() for h in (reader.fieldnames or []) if h]
        rows = list(reader)

    row_count = len(rows)
    col_count = len(headers)
    title = path.stem.replace("_", " ").replace("-", " ").title()
    resolved_url = source_url or f"local://{path.name}"

    all_dates: List[str] = []
    numeric_facts: List[str] = []
    categorical_facts: List[str] = []

    for col in headers[:12]:
        vals = [str(r.get(col, "")).strip() for r in rows if str(r.get(col, "")).strip()]
        if not vals:
            continue
        for v in vals[:40]:
            all_dates.extend(extract_iso_dates(v))
        nums: List[float] = []
        for v in vals:
            cleaned = v.replace(",", "").replace("$", "").replace("%", "")
            try:
                nums.append(float(cleaned))
            except ValueError:
                pass
        if len(nums) >= max(2, int(len(vals) * 0.6)):
            lo, hi = min(nums), max(nums)
            avg = statistics.mean(nums)
            numeric_facts.append(
                f"Column '{col}' spans {lo:,.2f} to {hi:,.2f} across {len(nums):,} entries (mean {avg:,.2f})."
            )
        else:
            top = Counter(vals).most_common(2)
            if top:
                categorical_facts.append(
                    f"In '{col}', the top value is '{top[0][0]}' appearing in {top[0][1]:,} of {len(vals):,} rows."
                )

    uniq_dates = sorted(set(all_dates))
    pub_date = uniq_dates[-1] if uniq_dates else "undated-verified"
    early_date = uniq_dates[0] if uniq_dates else pub_date

    summary = f"Structured tabular dataset '{path.name}' containing {row_count:,} verified rows across {col_count} columns."
    paragraphs = [
        summary,
        f"Tracked schema fields include {', '.join(headers[:6])}.",
        *numeric_facts[:4],
        *categorical_facts[:2],
    ]
    quant_facts = [summary, *numeric_facts[:4], *categorical_facts[:2]]

    return {
        "title": f"{title} Dataset",
        "summary": summary,
        "author": f"CSV Dataset ({path.name})",
        "source_url": resolved_url,
        "local_input": path.name,
        "published_date": pub_date,
        "captured_date": pub_date,
        "body_dates": [early_date, pub_date] if early_date != pub_date else [pub_date],
        "paragraphs": paragraphs,
        "quant_facts": quant_facts[:6],
        "media_urls": [],
        "location": "Tabular dataset coverage",
    }


def _ingest_json_source(path: Path, detected_type: str, source_url: Optional[str] = None) -> Dict[str, Any]:
    """Ingest a JSON file into a verified Teleion base story according to detected_type."""
    payload = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
    resolved_url = source_url or f"local://{path.name}"

    # Case A: Already a Teleion story.json
    if isinstance(payload, dict) and "schema_version" in payload and "beats" in payload:
        return payload

    # Case B: GitHub API repo metadata JSON
    if detected_type == "github_project" and isinstance(payload, dict):
        name = str(payload.get("name") or payload.get("full_name") or path.stem).split("/")[-1]
        tagline = str(payload.get("description") or f"Open-source repository '{name}' inspected via metadata JSON.")
        pushed = extract_iso_dates(str(payload.get("pushed_at") or payload.get("updated_at") or ""))
        hdate = pushed[0] if pushed else utc_now_iso()[:10]
        lic = payload.get("license")
        license_name = lic.get("spdx_id") or lic.get("name") if isinstance(lic, dict) else (str(lic) if lic else "See repository LICENSE")
        lang = str(payload.get("language") or "Source")
        stars = payload.get("stargazers_count")
        forks = payload.get("forks_count")
        metric_note = f"{stars:,} stars and {forks:,} forks" if isinstance(stars, int) and isinstance(forks, int) else "verified repository metadata"
        info = {
            "name": name,
            "tagline": f"{tagline} ({metric_note})." if metric_note not in tagline else tagline,
            "license": license_name,
            "source_url": source_url or str(payload.get("html_url") or resolved_url),
            "local_input": path.name,
            "branch": str(payload.get("default_branch") or "main"),
            "head_sha": "metadata",
            "head_date": hdate,
            "languages": {lang: 1},
            "key_files": ["README.md"],
            "test_files": [],
            "commits": [{"sha": "meta", "date": hdate, "subject": f"Snapshot with {metric_note}"}],
            "code_snippet": "",
        }
        return github_project_to_story.build_repo_story(info)

    # Case C: Newspaper/archive metadata JSON
    if detected_type == "newspaper" and isinstance(payload, dict):
        title = str(payload.get("headline") or payload.get("title") or path.stem)
        raw_dates = extract_iso_dates(json.dumps(payload))
        edate = raw_dates[0] if raw_dates else "undated-verified"
        body = str(payload.get("body") or payload.get("ocr_text") or payload.get("summary") or title)
        paras = [p.strip() for p in re.split(r"\n\s*\n", body) if len(p.strip()) >= 25] or [body]
        dispatch = {
            "title": title,
            "summary": str(payload.get("summary") or paras[0][:190]),
            "author": str(payload.get("newspaper") or payload.get("masthead") or payload.get("author") or "Archival Press"),
            "source_url": source_url or str(payload.get("source_url") or payload.get("url") or resolved_url),
            "local_input": path.name,
            "event_date": edate,
            "body_dates": raw_dates or [edate],
            "archival_date": str(payload.get("archival_date") or ""),
            "archival_url": str(payload.get("archival_url") or ""),
            "location": str(payload.get("dateline") or payload.get("location") or "Archival press edition"),
            "paragraphs": paras,
            "facts": [p[:200] for p in paras[:4]],
        }
        return newspaper_to_story.build_newspaper_story(dispatch)

    # Case D: Structured dataset / report JSON -> quantitative article
    raw_dump = json.dumps(payload, ensure_ascii=False)
    dates = sorted(set(extract_iso_dates(raw_dump)))
    pub_date = dates[-1] if dates else "undated-verified"
    early_date = dates[0] if dates else pub_date

    facts: List[str] = []
    if isinstance(payload, list):
        title = path.stem.replace("_", " ").replace("-", " ").title()
        summary = f"JSON collection '{path.name}' containing {len(payload):,} structured records."
        facts.append(summary)
        if payload and isinstance(payload[0], dict):
            keys = list(payload[0].keys())
            facts.append(f"Each record tracks {len(keys)} fields including {', '.join(keys[:6])}.")
            for k in keys[:5]:
                nums = [float(r[k]) for r in payload if isinstance(r, dict) and isinstance(r.get(k), (int, float))]
                if len(nums) >= 2:
                    facts.append(f"Field '{k}' ranges from {min(nums):,.2f} to {max(nums):,.2f} (mean {statistics.mean(nums):,.2f}).")
        author = f"Structured JSON ({path.name})"
        src_u = resolved_url
    elif isinstance(payload, dict):
        title = str(payload.get("title") or payload.get("name") or path.stem.replace("_", " ").replace("-", " ").title())
        summary = str(payload.get("summary") or payload.get("description") or f"Structured JSON dossier '{title}' with {len(payload)} top-level fields.")
        author = str(payload.get("author") or payload.get("source") or f"JSON Dossier ({path.name})")
        src_u = source_url or str(payload.get("source_url") or payload.get("url") or resolved_url)
        facts.append(summary)
        for k, v in list(payload.items())[:10]:
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                facts.append(f"Verified metric '{k}' equals {v:,}.")
            elif isinstance(v, list):
                facts.append(f"Collection '{k}' contains {len(v):,} entries.")
            elif isinstance(v, str) and 25 <= len(v) <= 180 and k not in ("title", "summary", "description", "source_url", "url"):
                facts.append(f"{k.replace('_', ' ').title()}: {v}")
    else:
        title = path.stem.title()
        summary = f"JSON value document '{path.name}'."
        facts = [summary]
        author = f"JSON Source ({path.name})"
        src_u = resolved_url

    article = {
        "title": title,
        "summary": summary[:210],
        "author": author,
        "source_url": src_u,
        "local_input": path.name,
        "published_date": pub_date,
        "captured_date": pub_date,
        "body_dates": [early_date, pub_date] if early_date != pub_date else [pub_date],
        "paragraphs": facts,
        "quant_facts": facts[:6],
        "media_urls": [],
        "location": "Structured dataset domain",
    }
    return article_to_story.build_article_story(article)


def build_base_story(
    input_ref: str,
    *,
    source_type_override: str = "auto",
    source_url: Optional[str] = None,
    aspect_ratio: str = "16:9",
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Auto-detect and convert any supported input into a base Teleion story + detection telemetry."""
    detection = detect_source_type(input_ref)
    if source_type_override != "auto":
        detection["detected_type"] = source_type_override
        detection["routed_harness"] = SOURCE_TYPE_TO_HARNESS[source_type_override]
        detection["signals"].append(f"explicit CLI override --source-type {source_type_override}")

    st = detection["detected_type"]
    fmt = detection["input_format"]

    if fmt == "story_json":
        story = json.loads(Path(input_ref).expanduser().resolve().read_text(encoding="utf-8"))
    elif fmt == "json":
        story = _ingest_json_source(Path(input_ref).expanduser().resolve(), st, source_url=source_url)
    elif fmt in ("csv", "tsv"):
        art = _ingest_csv_as_article(Path(input_ref).expanduser().resolve(), source_url=source_url)
        story = article_to_story.build_article_story(art, aspect_ratio=aspect_ratio)
    elif st == "github_project":
        info = github_project_to_story.inspect_repo(Path(input_ref), source_url=source_url)
        story = github_project_to_story.build_repo_story(info, aspect_ratio=aspect_ratio)
    elif st == "newspaper":
        disp = newspaper_to_story.parse_dispatch(Path(input_ref).expanduser().resolve(), source_url=source_url)
        story = newspaper_to_story.build_newspaper_story(disp, aspect_ratio=aspect_ratio)
    elif st == "book_chapter":
        chap = book_chapter_to_story.parse_chapter(Path(input_ref).expanduser().resolve(), source_url=source_url)
        story = book_chapter_to_story.build_chapter_story(chap, aspect_ratio=aspect_ratio)
    else:
        art = article_to_story.load_article(input_ref, source_url=source_url)
        story = article_to_story.build_article_story(art, aspect_ratio=aspect_ratio)

    story["source_detection"] = detection
    return story, detection


def _parse_mix_spec(spec: str) -> Dict[int, str]:
    """Parse CLI --mix-styles syntax like '1:viral_short_hook,3:investigative_timeline,5:data_journalism'."""
    mapping: Dict[int, str] = {}
    for chunk in spec.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if ":" not in chunk:
            raise ValueError(f"Invalid --mix-styles segment '{chunk}'. Expected INDEX:STYLE_PACK_ID.")
        k, v = chunk.split(":", 1)
        mapping[int(k.strip())] = v.strip()
    if not mapping:
        raise ValueError("--mix-styles must contain at least one INDEX:STYLE_PACK_ID entry.")
    return mapping


def _build_mixed_showcase_story(base_story: Dict[str, Any], active_hook: str) -> Dict[str, Any]:
    """Build a signature Multi-Style + Inserted Custom Layer sequence demonstrating
    seamless style transitions and dynamic insert_beat_between()."""
    n = len(base_story["beats"])
    beat_map: Dict[int, str] = {1: "viral_short_hook"}
    if n >= 2:
        beat_map[2] = "documentary_atlas"
    if n >= 4:
        beat_map[4] = "data_journalism"
    if n >= 5:
        beat_map[5] = "investigative_timeline"
    if n >= 6:
        beat_map[n] = "cinematic_noir"

    mixed = mix_styles(base_story, beat_map)
    # Dynamically insert a verified custom KPI / evidence layer right after beat #2
    src_title = base_story["source"]["title"]
    c_date = base_story["source"]["captured_date"]
    mixed = insert_beat_between(
        mixed,
        after_index=min(2, len(mixed["beats"]) - 1),
        layer_spec={
            "layer_type": "kpi_counter",
            "title": "Inserted Verification Pulse",
            "narration": f"Pause for a date-locked verification check anchored directly to {src_title} ({c_date}).",
            "visual_prompt": f"Dynamic custom KPI verification card inserted cleanly between Beat 2 and Beat 3 for '{src_title}'.",
            "purpose": "Demonstrates dynamic insert-between-beat custom layer composition across style transitions.",
            "overlay_data": {"badge": "DYNAMIC INSERT LAYER", "verified_date": c_date},
            "duration_s": 4.8,
        },
        style_id="data_journalism",
    )
    mixed = attach_hook_variants(mixed, active_variant=active_hook, source_story=base_story)
    return mixed


def _verify_strict_cli(json_paths: List[Path]) -> Tuple[bool, str]:
    """Run validate_story.py --strict-warnings as a subprocess to guarantee 100% CLI pass."""
    proc = subprocess.run(
        [sys.executable, str(HERE / "validate_story.py"), "--strict-warnings", *[str(p) for p in json_paths]],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode == 0, (proc.stdout + proc.stderr).strip()


def generate_source_matrix(
    input_ref: str,
    out_dir: Path,
    *,
    source_type_override: str = "auto",
    source_url: Optional[str] = None,
    active_hook: str = "curiosity_gap",
    strict_warnings: bool = True,
) -> Dict[str, Any]:
    """Generate all 8 style packs + 1 mixed-style showcase sequence for a single source,
    attach 3 A/B/C hook variants to each, validate strictly, and write bundles."""
    base_story, detection = build_base_story(
        input_ref,
        source_type_override=source_type_override,
        source_url=source_url,
    )
    packs = load_style_packs()
    out_dir.mkdir(parents=True, exist_ok=True)
    styles_dir = out_dir / "styles"
    styles_dir.mkdir(parents=True, exist_ok=True)

    stories_by_style: Dict[str, Dict[str, Any]] = {}
    validation_summary: Dict[str, Dict[str, Any]] = {}
    written_jsons: List[Path] = []

    for pack_id in list_style_packs():
        styled = apply_style_pack(base_story, pack_id)
        styled = attach_hook_variants(styled, active_variant=active_hook, style_pack_id=pack_id, source_story=base_story)
        ok, errs, warns = validate_story(styled)
        if not ok or (strict_warnings and warns):
            raise ValueError(
                f"Style '{pack_id}' failed strict validation: errors={errs}, warnings={warns}"
            )
        bundle = write_story_bundle(styled, styles_dir / pack_id)
        written_jsons.append(bundle["json"])
        stories_by_style[pack_id] = styled
        validation_summary[pack_id] = {
            "ok": ok,
            "errors": len(errs),
            "warnings": len(warns),
            "beats": len(styled["beats"]),
            "duration_s": styled["duration_target_s"],
            "distinct_styles": styled["visual_mix_plan"]["distinct_styles"],
            "aspect_ratio": styled["aspect_ratio"],
        }

    # Build the mixed-style + inserted-layer signature sequence
    mixed_story = _build_mixed_showcase_story(base_story, active_hook)
    ok_m, errs_m, warns_m = validate_story(mixed_story)
    if not ok_m or (strict_warnings and warns_m):
        raise ValueError(
            f"Mixed-style sequence failed strict validation: errors={errs_m}, warnings={warns_m}"
        )
    mixed_bundle = write_story_bundle(mixed_story, styles_dir / "mixed_custom")
    written_jsons.append(mixed_bundle["json"])
    stories_by_style["mixed_custom"] = mixed_story
    validation_summary["mixed_custom"] = {
        "ok": ok_m,
        "errors": len(errs_m),
        "warnings": len(warns_m),
        "beats": len(mixed_story["beats"]),
        "duration_s": mixed_story["duration_target_s"],
        "distinct_styles": mixed_story["visual_mix_plan"]["distinct_styles"],
        "aspect_ratio": mixed_story["aspect_ratio"],
    }

    cli_ok, cli_out = _verify_strict_cli(written_jsons)
    if strict_warnings and not cli_ok:
        raise RuntimeError(f"validate_story.py --strict-warnings failed:\n{cli_out}")

    return {
        "source_key": slugify(base_story["source"]["title"], 32),
        "title": base_story["title"],
        "source_title": base_story["source"]["title"],
        "subtitle": base_story["subtitle"],
        "detection": detection,
        "source": base_story["source"],
        "stories": stories_by_style,
        "validation": validation_summary,
        "cli_validation_ok": cli_ok,
        "pack_order": list_style_packs(),
        "packs_meta": {
            pid: {
                "pack_id": pid,
                "name": packs[pid]["name"],
                "category": packs[pid]["category"],
                "tagline": packs[pid]["tagline"],
                "aspect_ratio": packs[pid]["aspect_ratio"],
                "cut_rhythm": packs[pid]["cut_rhythm"],
                "lower_third_style": packs[pid]["lower_third_style"],
                "caption_style": packs[pid]["caption_style"],
                "palette": packs[pid]["palette"],
                "safe_zone": packs[pid]["safe_zone"],
            }
            for pid in list_style_packs()
        },
    }


def render_comparison_html(
    source_entries: List[Dict[str, Any]],
    out_path: Path,
    *,
    page_title: str = "Teleion Labs · Universal Multi-Style & Multi-Hook Storyboard Studio",
) -> Path:
    """Render a self-contained, zero-CDN interactive Multi-Style & Multi-Hook Comparison
    Storyboard HTML supporting 1 or more sources, all 8 style packs, Mixed-Style +
    Inserted Layer sequence, live A/B/C hook switcher, and interactive beat inserter."""
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Compact payload keeping HTML lean (< 350 KB) and 100% credential/local-path free
    available_packs = (
        [pid for pid in list_style_packs() if pid in source_entries[0]["stories"]]
        if source_entries
        else list_style_packs()
    )
    payload = {
        "generated_at": utc_now_iso(),
        "style_meta": {k: {"label": v[0], "color": v[1]} for k, v in STYLE_META.items()},
        "pack_order": available_packs,
        "packs": source_entries[0]["packs_meta"] if source_entries else {},
        "sources": [
            {
                "source_key": e["source_key"],
                "title": e["title"],
                "source_title": e["source_title"],
                "subtitle": e["subtitle"],
                "detection": e["detection"],
                "source": {
                    "title": e["source"]["title"],
                    "author": e["source"]["author"],
                    "source_type": e["source"]["source_type"],
                    "source_url": e["source"]["source_url"],
                    "published_date": e["source"]["published_date"],
                    "captured_date": e["source"]["captured_date"],
                    "license_or_terms": e["source"]["license_or_terms"],
                },
                "validation": e["validation"],
                "stories": e["stories"],
            }
            for e in source_entries
        ],
    }

    safe_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    esc = html.escape

    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark">
<title>{esc(page_title)}</title>
<style>
:root {{
  --bg: #0b1014;
  --surface: #121a21;
  --surface-2: #0e151b;
  --border: #2b3842;
  --text: #faf5e9;
  --muted: #a3b0b8;
  --accent: #61c9a8;
  --secondary: #fac585;
  --mono: Menlo, ui-monospace, SFMono-Regular, monospace;
  --serif: Georgia, 'Times New Roman', serif;
  --sans: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font: 15px/1.55 var(--sans);
  transition: background .25s ease, color .25s ease;
}}
main {{ width: min(1380px, 95%); margin: 0 auto; padding: 26px 0 72px; }}
header.top {{
  display: flex; justify-content: space-between; align-items: center;
  gap: 14px; flex-wrap: wrap; border-bottom: 1px solid var(--border); padding-bottom: 16px;
}}
.brand {{
  font: 700 13px var(--mono); letter-spacing: .14em; text-transform: uppercase;
  display: inline-flex; align-items: center; gap: 10px;
}}
.brand::before {{
  content: ""; width: 10px; height: 10px; background: var(--accent);
  transform: rotate(45deg); display: inline-block; transition: background .2s ease;
}}
.top-badges {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
.chip {{
  font: 11px var(--mono); padding: 4px 10px; border-radius: 999px;
  border: 1px solid var(--border); background: var(--surface); color: var(--secondary);
}}
.chip.pass {{ border-color: #2c6e49; background: #10261b; color: #7ae582; }}
h1, h2, h3 {{ font-family: var(--serif); font-weight: 400; margin: 0; }}
h1 {{ font-size: clamp(30px, 3.8vw, 48px); line-height: 1.12; margin-top: 18px; }}
.lead {{ color: var(--muted); font-size: 16px; margin: 8px 0 18px; max-width: 900px; }}

/* Source Switcher */
.source-bar {{ display: flex; flex-wrap: wrap; gap: 10px; margin: 16px 0 14px; }}
.source-tab {{
  background: var(--surface); border: 1px solid var(--border); color: var(--text);
  border-radius: 10px; padding: 10px 16px; cursor: pointer; text-align: left;
  display: flex; flex-direction: column; gap: 3px; min-width: 240px;
  transition: border-color .18s ease, transform .15s ease;
}}
.source-tab:hover {{ border-color: var(--accent); transform: translateY(-1px); }}
.source-tab.active {{
  border-color: var(--accent);
  background: linear-gradient(135deg, var(--surface), rgba(97,201,168,0.12));
  box-shadow: 0 0 0 1px var(--accent) inset;
}}
.source-tab small {{ font: 11px var(--mono); color: var(--secondary); text-transform: uppercase; }}
.source-tab strong {{ font-size: 15px; }}

/* Telemetry Row */
.meta-grid {{
  display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 12px; margin: 14px 0 22px;
}}
.meta-card, .panel {{
  background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 16px;
}}
.meta-card small {{
  display: block; font: 11px var(--mono); text-transform: uppercase;
  color: var(--muted); letter-spacing: .08em;
}}
.meta-card strong {{ display: block; margin-top: 4px; font-size: 14px; color: var(--text); }}
.meta-card .sub-meta {{ font: 11px var(--mono); color: var(--secondary); margin-top: 4px; }}

/* Style Pack Grid */
.section-head {{
  display: flex; justify-content: space-between; align-items: baseline;
  gap: 12px; flex-wrap: wrap; margin-bottom: 12px;
}}
.section-head h2 {{ font-size: 23px; }}
.section-head .hint {{ font: 12px var(--mono); color: var(--muted); }}
.style-grid {{
  display: grid; grid-template-columns: repeat(auto-fill, minmax(225px, 1fr));
  gap: 10px; margin-bottom: 18px;
}}
.style-card {{
  background: var(--surface-2); border: 1px solid var(--border); border-radius: 10px;
  padding: 12px 13px; cursor: pointer; text-align: left; color: var(--text);
  display: flex; flex-direction: column; gap: 6px; position: relative;
  transition: border-color .18s ease, transform .15s ease;
}}
.style-card:hover {{ border-color: var(--accent); transform: translateY(-1px); }}
.style-card.active {{
  border-color: var(--accent);
  box-shadow: 0 0 0 1px var(--accent) inset;
  background: var(--surface);
}}
.style-card.mixed-card {{ border-style: dashed; }}
.swatch-row {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; }}
.swatches {{ display: inline-flex; gap: 4px; }}
.sw {{ width: 10px; height: 10px; border-radius: 50%; border: 1px solid rgba(255,255,255,.25); }}
.aspect-tag {{ font: 700 10px var(--mono); padding: 2px 6px; border-radius: 4px; background: rgba(255,255,255,.07); color: var(--secondary); }}
.style-name {{ font-weight: 700; font-size: 14px; }}
.style-cat {{ font: 11px var(--mono); color: var(--muted); }}
.style-stats {{ font: 11px var(--mono); color: var(--accent); margin-top: auto; }}

/* Hook A/B/C Switcher */
.hook-panel {{
  background: linear-gradient(135deg, var(--surface), rgba(250,197,133,0.07));
  border: 1px solid var(--accent); border-radius: 14px; padding: 18px 20px; margin: 18px 0;
}}
.hook-tabs {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 10px 0 14px; }}
.hook-btn {{
  background: var(--surface-2); color: var(--text); border: 1px solid var(--border);
  border-radius: 999px; padding: 8px 14px; font: 12px var(--mono); cursor: pointer;
  display: inline-flex; align-items: center; gap: 8px;
}}
.hook-btn .slot {{
  background: rgba(255,255,255,.1); color: var(--secondary); font-weight: 700;
  padding: 1px 6px; border-radius: 4px;
}}
.hook-btn.active {{ border-color: var(--accent); background: var(--accent); color: #0b0f12; font-weight: 700; }}
.hook-btn.active .slot {{ background: rgba(0,0,0,.22); color: #0b0f12; }}
.hook-quote {{ font: italic clamp(20px, 2.3vw, 27px)/1.32 var(--serif); margin: 8px 0 12px; color: #fffaf0; }}
.hook-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 12px; font-size: 13px; }}
.hook-kv {{ background: rgba(0,0,0,.26); border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; }}
.hook-kv small {{ display: block; font: 10px var(--mono); text-transform: uppercase; color: var(--secondary); margin-bottom: 4px; }}
.anchor-pills {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }}
.anchor-pill {{ font: 11px var(--mono); padding: 3px 8px; border-radius: 4px; background: rgba(255,255,255,.07); border: 1px solid var(--border); color: var(--text); }}

/* Timeline & Mix Bar */
.mix-bar {{ display: flex; height: 10px; border-radius: 6px; overflow: hidden; background: #1d252c; margin: 10px 0; }}
.pills {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 0; }}
.pill {{
  background: var(--surface-2); color: var(--text); border: 1px solid var(--border);
  border-radius: 999px; padding: 6px 12px; font: 12px var(--mono); cursor: pointer;
  display: inline-flex; align-items: center; gap: 6px;
}}
.pill.active {{ border-color: var(--accent); color: var(--accent); background: rgba(255,255,255,.05); }}
.dot {{ width: 8px; height: 8px; border-radius: 50%; display: inline-block; }}
.timeline {{ display: flex; gap: 5px; margin: 12px 0 6px; overflow-x: auto; padding-bottom: 4px; }}
.tblock {{
  background: var(--surface-2); border: 1px solid var(--border); border-radius: 7px;
  padding: 8px 7px; text-decoration: none; color: var(--text); min-width: 78px;
  display: flex; flex-direction: column; gap: 2px;
}}
.tblock.custom-layer-block {{ border-style: dashed; background: #1c1926; }}
.tblock span {{ font: 700 12px var(--mono); }}
.tblock small {{ font: 10px var(--mono); color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}

/* Insert-Between-Beat Live Simulator */
.composer-bar {{
  display: flex; flex-wrap: wrap; gap: 10px; align-items: center;
  margin-top: 14px; padding-top: 14px; border-top: 1px solid var(--border);
}}
.composer-bar label {{ font: 12px var(--mono); color: var(--secondary); }}
.composer-bar select, .composer-bar input {{
  background: var(--surface-2); color: var(--text); border: 1px solid var(--border);
  border-radius: 6px; padding: 7px 10px; font: 12px var(--mono);
}}
.btn {{
  background: var(--accent); color: #0a0e12; border: none; border-radius: 6px;
  padding: 8px 14px; font: 700 12px var(--mono); cursor: pointer;
}}
.btn.ghost {{ background: var(--surface-2); color: var(--text); border: 1px solid var(--border); }}

/* Style Transition Banner */
.transition-divider {{
  display: flex; align-items: center; gap: 10px; margin: 10px 0;
  font: 700 11px var(--mono); color: var(--secondary); text-transform: uppercase;
}}
.transition-divider::before, .transition-divider::after {{
  content: ""; flex: 1; height: 1px; background: linear-gradient(90deg, transparent, var(--accent), transparent);
}}

/* Beat Cards */
.beat {{
  background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
  padding: 16px 18px; margin-bottom: 13px;
}}
.beat.hidden {{ display: none; }}
.beat.is-custom {{ border-style: dashed; border-color: var(--secondary); }}
.beat-top {{ display: flex; flex-wrap: wrap; gap: 9px; align-items: center; font: 12px var(--mono); margin-bottom: 8px; }}
.num {{ color: var(--accent); font-weight: 700; }}
.tc {{ color: #bad6d8; }}
.badge {{ border: 1px solid; padding: 2px 8px; border-radius: 4px; font-size: 11px; }}
.pack-pill {{ background: rgba(255,255,255,.07); border: 1px solid var(--border); padding: 2px 8px; border-radius: 4px; font-size: 11px; color: var(--secondary); }}
.custom-tag {{ background: #2c2138; border: 1px solid #c77dff; color: #e9c9ff; padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: 700; }}
.status {{ color: var(--muted); margin-left: auto; text-transform: uppercase; font-size: 11px; }}
.beat h3 {{ font-size: 22px; margin-bottom: 11px; }}
.beat-grid {{ display: grid; grid-template-columns: minmax(250px, 340px) 1fr; gap: 18px; align-items: start; }}

/* Adaptive Plate Preview (16:9 & 9:16 Safe-Zone & Noir Letterbox & Ken Burns Box) */
.plate-wrap {{ display: flex; flex-direction: column; align-items: center; }}
.plate-preview {{
  width: 100%; aspect-ratio: 16/9; border: 1px solid; border-radius: 8px;
  background: radial-gradient(circle at 25% 20%, #1c2834, #090d11);
  padding: 13px; display: flex; flex-direction: column; justify-content: space-between;
  position: relative; overflow: hidden;
}}
.plate-preview.vertical {{ width: 205px; aspect-ratio: 9/16; }}
.plate-preview.noir::before, .plate-preview.noir::after {{
  content: ""; position: absolute; left: 0; right: 0; height: 13%; background: #000; z-index: 1;
}}
.plate-preview.noir::before {{ top: 0; }}
.plate-preview.noir::after {{ bottom: 0; }}
.plate-preview.noir > * {{ position: relative; z-index: 2; }}
.safe-box {{
  position: absolute; top: 9%; bottom: 18%; left: 6%; right: 13%;
  border: 1px dashed rgba(255,209,102,.65); border-radius: 4px; pointer-events: none;
}}
.safe-tag {{
  position: absolute; top: 2px; right: 4px; font: 700 8px var(--mono);
  color: #ffd166; background: rgba(0,0,0,.6); padding: 1px 4px; border-radius: 3px;
}}
.kb-box {{
  position: absolute; border: 1.5px solid #e9c46a; background: rgba(233,196,106,.08);
  pointer-events: none; border-radius: 2px;
}}
.plate-style {{ font: 700 10px var(--mono); text-transform: uppercase; letter-spacing: .07em; }}
.plate-cam {{ font-size: 12px; color: #dbe4ea; }}
.plate-extra {{ font: 700 11px var(--mono); color: var(--secondary); background: rgba(0,0,0,.45); padding: 4px 7px; border-radius: 4px; display: inline-block; align-self: flex-start; }}
.plate-label {{
  font: 10px var(--mono); background: rgba(0,0,0,.68);
  border: 1px solid rgba(255,255,255,.16); padding: 5px 7px; border-radius: 4px; color: #f6ecd5;
}}
.watermark {{
  width: 100%; font: 11px var(--mono); color: #d7cbb2; margin-top: 8px;
  background: var(--surface-2); padding: 8px; border-radius: 6px; border: 1px solid var(--border);
}}
.vo-label {{ font: 11px var(--mono); color: var(--accent); text-transform: uppercase; letter-spacing: .09em; }}
.vo {{ font: 18px/1.44 var(--serif); margin: 6px 0 10px; color: #fff; }}
.prompt {{ color: #c7d3da; margin: 0 0 9px; font-size: 14px; }}
.audio-row {{ display: flex; flex-wrap: wrap; gap: 16px; font-size: 12px; color: var(--muted); margin-bottom: 9px; }}
.cite-box {{ font: 11px var(--mono); background: var(--surface-2); border: 1px solid var(--border); border-radius: 6px; padding: 9px; color: #b8cbd4; }}
.cite-box a {{ color: var(--secondary); }}
.dlock {{ margin-top: 6px; color: #ffd28e; background: #2a2011; padding: 6px 8px; border-radius: 4px; border-left: 3px solid #f4a261; }}

/* Comparison Table */
.table-wrap {{ overflow-x: auto; margin-top: 12px; }}
table.matrix {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
table.matrix th, table.matrix td {{
  text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--border);
}}
table.matrix th {{ font: 700 11px var(--mono); text-transform: uppercase; color: var(--muted); }}
table.matrix tbody tr {{ cursor: pointer; }}
table.matrix tbody tr:hover {{ background: rgba(255,255,255,.04); }}
table.matrix tbody tr.active-row {{ background: rgba(97,201,168,.12); }}
textarea {{
  width: 100%; height: 210px; background: var(--surface-2); color: var(--text);
  border: 1px solid var(--border); border-radius: 8px; padding: 12px; font: 12px/1.5 var(--mono); margin-top: 10px;
}}
@media (max-width: 860px) {{ .beat-grid {{ grid-template-columns: 1fr; }} }}
</style>
</head>
<body>
<main>
  <header class="top">
    <span class="brand">Teleion Labs · Universal any-to-story Studio</span>
    <div class="top-badges">
      <span class="chip">8 Style Packs + Mix Engine</span>
      <span class="chip">A/B/C Multi-Hook</span>
      <span class="chip pass" id="strictBadge">STRICT VALIDATED · 0 ERR · 0 WARN</span>
    </div>
  </header>

  <h1 id="pageTitle">Universal Multi-Style &amp; Multi-Hook Storyboard</h1>
  <p class="lead" id="pageSub">Auto-routed source stories transformed across 8 pluggable visual &amp; narrative style packs, dynamic cross-style mixing, insert-between-beat layers, and 3 source-grounded A/B/C hooks.</p>

  <section class="source-bar" id="sourceBar"></section>
  <section class="meta-grid" id="metaGrid"></section>

  <section class="panel" style="margin-bottom:18px">
    <div class="section-head">
      <h2>1. Pluggable Visual &amp; Narrative Style Packs (8 + Mixed Sequence)</h2>
      <span class="hint">Click any style pack to re-theme pacing, palette, safe-zone, lower-thirds &amp; beats live</span>
    </div>
    <div class="style-grid" id="styleGrid"></div>
  </section>

  <section class="hook-panel" id="hookPanel">
    <div class="section-head" style="margin-bottom:6px">
      <h2>2. Multi-Hook A/B/C Variation Engine</h2>
      <span class="hint" id="hookMeta">Source-grounded · Zero hallucinated metrics</span>
    </div>
    <div class="hook-tabs" id="hookTabs"></div>
    <div class="hook-quote" id="hookQuote"></div>
    <div class="hook-grid" id="hookGrid"></div>
    <div class="anchor-pills" id="hookAnchors"></div>
  </section>

  <section class="panel" style="margin-bottom:18px">
    <div class="section-head">
      <h2>3. Visual Mix, Timeline &amp; Dynamic Insert-Between-Beat Composer</h2>
      <span class="hint" id="timelineSummary"></span>
    </div>
    <div class="mix-bar" id="mixBar"></div>
    <div class="pills" id="filterPills"></div>
    <div class="timeline" id="timelineBar"></div>

    <div class="composer-bar">
      <label for="insertAfter">Insert Custom Layer:</label>
      <select id="insertAfter"></select>
      <select id="insertLayerType">
        <option value="kpi_counter">KPI Counter Card</option>
        <option value="contradiction_callout">Contradiction / Date Audit Callout</option>
        <option value="ken_burns_pullquote">Ken Burns Archival Pull-Quote</option>
        <option value="analogy_overlay">Educational Analogy Overlay</option>
        <option value="code_benchmark">Terminal Benchmark Plate</option>
        <option value="transition_bumper">Cross-Style Transition Bumper</option>
      </select>
      <button class="btn" id="insertBeatBtn" type="button">+ Insert Between Beats</button>
      <button class="btn ghost" id="resetInsertedBtn" type="button">Reset Custom Inserts</button>
    </div>
  </section>

  <section id="beatsContainer"></section>

  <section class="panel" style="margin-top:22px">
    <div class="section-head">
      <h2>4. 8-Style Comparison Matrix</h2>
      <span class="hint">Click any row to inspect that pack in detail</span>
    </div>
    <div class="table-wrap">
      <table class="matrix">
        <thead>
          <tr>
            <th>Style Pack</th>
            <th>Aspect / Safe Zone</th>
            <th>Cut Rhythm</th>
            <th>Beats &amp; Duration</th>
            <th>Visual Styles</th>
            <th>Lower-Third</th>
            <th>Strict Validator</th>
          </tr>
        </thead>
        <tbody id="matrixBody"></tbody>
      </table>
    </div>
  </section>

  <section class="panel" style="margin-top:18px">
    <div class="section-head">
      <h2>5. Complete Voiceover Script (Live Style + Active Hook)</h2>
      <button class="btn" id="copyVoBtn" type="button">Copy VO Script</button>
    </div>
    <textarea id="voText" readonly></textarea>
  </section>
</main>

<script id="studio-data" type="application/json">{safe_json}</script>
<script>
(() => {{
  const DATA = JSON.parse(document.getElementById('studio-data').textContent);
  const state = {{
    sourceIdx: 0,
    packId: DATA.pack_order[0] || Object.keys(DATA.sources[0].stories)[0] || 'documentary_atlas',
    hookId: 'curiosity_gap',
    visualFilter: 'all',
    insertedBeats: [],
  }};

  const esc = (s) => String(s ?? '')
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');

  const fmtTc = (sec) => {{
    const total = Math.max(0, Number(sec) || 0);
    const m = Math.floor(total / 60);
    const s = Math.floor(total % 60);
    const cs = Math.round((total - Math.floor(total)) * 10);
    return `${{String(m).padStart(2,'0')}}:${{String(s).padStart(2,'0')}}.${{cs}}`;
  }};

  const currentSource = () => DATA.sources[state.sourceIdx];
  const baseStory = () => currentSource().stories[state.packId];

  function buildActiveStory() {{
    const story = JSON.parse(JSON.stringify(baseStory()));
    const variants = story.hook_variants || [];
    const activeHook = variants.find(v => v.variant_id === state.hookId) || variants[0];

    if (activeHook && story.beats.length > 0) {{
      story.hook = {{
        question_or_claim: activeHook.question_or_claim,
        hook_type: activeHook.hook_type,
        opening_visual: activeHook.opening_visual,
        duration_s: activeHook.duration_s,
        payoff_beat_id: activeHook.payoff_beat_id,
      }};
      story.beats[0].narration = activeHook.question_or_claim;
      story.beats[0].visual_prompt = activeHook.opening_visual;
      const w = Math.max(1, activeHook.question_or_claim.trim().split(/\\s+/).length);
      story.beats[0].duration_s = Number(Math.max(activeHook.duration_s, w / 3.6 + 0.3, 2.4).toFixed(1));
    }}

    // Apply any user-simulated dynamic beat insertions
    for (const ins of state.insertedBeats) {{
      const pos = Math.max(0, Math.min(story.beats.length, ins.afterIndex));
      const ref = story.beats[Math.max(0, pos - 1)] || story.beats[0];
      story.beats.splice(pos, 0, {{
        beat_id: `b${{String(pos + 1).padStart(2,'0')}}_sim_${{ins.id}}`,
        index: pos + 1,
        act: 'evidence',
        title: ins.title,
        start_s: 0,
        end_s: 4.5,
        duration_s: 4.5,
        visual_style: ins.visualStyle,
        transition_in: 'match_cut',
        camera_move: ins.cameraMove,
        visual_prompt: ins.visualPrompt,
        on_screen_label: `INSERTED LAYER · ${{ref.citation.captured_date}} · ${{ref.citation.attribution}}`,
        narration: ins.narration,
        audio_cue: {{ music_mood: 'Focused bridge pulse', sfx: 'Layer-insert chime', voice_pacing: 'emphatic' }},
        citation: Object.assign({{}}, ref.citation),
        factual_status: 'measured_fact',
        style_pack_id: ref.style_pack_id || state.packId,
        style_layer: ref.style_layer || {{}},
        custom_layer: {{ layer_type: ins.layerType, inserted_after_index: pos, purpose: 'Interactive preview insertion' }},
      }});
    }}

    // Recompute contiguous timings
    let t = 0;
    story.beats.forEach((b, idx) => {{
      b.index = idx + 1;
      b.start_s = Number(t.toFixed(2));
      b.end_s = Number((t + Number(b.duration_s)).toFixed(2));
      t = b.end_s;
    }});
    story.duration_target_s = story.beats.length ? Number(story.beats[story.beats.length - 1].end_s.toFixed(1)) : 0;
    return {{ story, activeHook }};
  }}

  function applyThemePalette() {{
    const p = DATA.packs[state.packId] || DATA.packs.documentary_atlas;
    const pal = p.palette;
    const root = document.documentElement.style;
    root.setProperty('--bg', pal.bg);
    root.setProperty('--surface', pal.surface);
    root.setProperty('--border', pal.border);
    root.setProperty('--accent', pal.accent);
    root.setProperty('--secondary', pal.secondary);
    root.setProperty('--text', pal.text);
    root.setProperty('--muted', pal.muted);
  }}

  function renderSourceBar() {{
    const bar = document.getElementById('sourceBar');
    if (DATA.sources.length <= 1) {{
      bar.style.display = 'none';
      return;
    }}
    bar.style.display = 'flex';
    bar.innerHTML = DATA.sources.map((src, i) => `
      <button type="button" class="source-tab ${{i === state.sourceIdx ? 'active' : ''}}" data-src-idx="${{i}}">
        <small>${{esc(src.detection.detected_type)}} · ${{Math.round(src.detection.confidence * 100)}}% auto-detected</small>
        <strong>${{esc(src.source_title)}}</strong>
      </button>
    `).join('');
    bar.querySelectorAll('.source-tab').forEach(btn => {{
      btn.addEventListener('click', () => {{
        state.sourceIdx = Number(btn.dataset.srcIdx);
        state.visualFilter = 'all';
        state.insertedBeats = [];
        renderAll();
      }});
    }});
  }}

  function renderMetaGrid(story) {{
    const src = currentSource();
    const det = src.detection;
    const val = src.validation[state.packId] || {{ ok: true, errors: 0, warnings: 0 }};
    document.getElementById('pageTitle').textContent = story.title;
    document.getElementById('pageSub').textContent = story.subtitle;
    document.getElementById('strictBadge').textContent =
      `STRICT VALIDATED · ${{val.errors}} ERR · ${{val.warnings}} WARN`;

    const grid = document.getElementById('metaGrid');
    grid.innerHTML = `
      <div class="meta-card">
        <small>Auto-Detected Source Router</small>
        <strong>${{esc(det.detected_type)}} → ${{esc(det.routed_harness)}}</strong>
        <div class="sub-meta">Format: ${{esc(det.input_format)}} · Confidence: ${{Math.round(det.confidence * 100)}}%</div>
      </div>
      <div class="meta-card">
        <small>Primary Source &amp; Provenance</small>
        <strong>${{esc(src.source.title)}}</strong>
        <div class="sub-meta">${{esc(src.source.author)}} · ${{esc(src.source.captured_date)}}</div>
      </div>
      <div class="meta-card">
        <small>Active Style Pack</small>
        <strong>${{esc(story.style_pack ? story.style_pack.name : state.packId)}}</strong>
        <div class="sub-meta">${{esc(story.aspect_ratio)}} · ${{story.beats.length}} beats · ${{story.duration_target_s}}s</div>
      </div>
      <div class="meta-card">
        <small>Detection Signals</small>
        <strong>${{esc((det.signals || []).slice(0, 2).join(' · '))}}</strong>
        <div class="sub-meta">Schema v${{esc(story.schema_version)}} · Anti-date-conflation locked</div>
      </div>
    `;
  }}

  function renderStyleGrid() {{
    const src = currentSource();
    const grid = document.getElementById('styleGrid');
    const cards = DATA.pack_order.map(pid => {{
      const p = DATA.packs[pid];
      const v = src.validation[pid];
      const active = state.packId === pid ? 'active' : '';
      return `
        <button type="button" class="style-card ${{active}}" data-pack="${{esc(pid)}}">
          <div class="swatch-row">
            <span class="swatches">
              <span class="sw" style="background:${{p.palette.accent}}"></span>
              <span class="sw" style="background:${{p.palette.secondary}}"></span>
              <span class="sw" style="background:${{p.palette.bg}}"></span>
            </span>
            <span class="aspect-tag">${{esc(p.aspect_ratio)}}</span>
          </div>
          <div class="style-name">${{esc(p.name)}}</div>
          <div class="style-cat">${{esc(p.category)}}</div>
          <div class="style-stats">${{v.beats}} beats · ${{v.duration_s}}s · ${{v.distinct_styles}} visuals</div>
        </button>
      `;
    }});

    if (src.stories.mixed_custom) {{
      const vm = src.validation.mixed_custom;
      const active = state.packId === 'mixed_custom' ? 'active' : '';
      cards.push(`
        <button type="button" class="style-card mixed-card ${{active}}" data-pack="mixed_custom">
          <div class="swatch-row">
            <span class="swatches">
              <span class="sw" style="background:#ff3b6b"></span>
              <span class="sw" style="background:#61c9a8"></span>
              <span class="sw" style="background:#38bdf8"></span>
              <span class="sw" style="background:#f59e0b"></span>
            </span>
            <span class="aspect-tag">MIX + LAYER</span>
          </div>
          <div class="style-name">Multi-Style Sequence</div>
          <div class="style-cat">mix_styles() + insert_beat_between()</div>
          <div class="style-stats">${{vm.beats}} beats · ${{vm.duration_s}}s · 5 packs bridged</div>
        </button>
      `);
    }}

    grid.innerHTML = cards.join('');
    grid.querySelectorAll('.style-card').forEach(btn => {{
      btn.addEventListener('click', () => {{
        state.packId = btn.dataset.pack;
        state.visualFilter = 'all';
        state.insertedBeats = [];
        renderAll();
      }});
    }});
  }}

  function renderHookPanel(story, activeHook) {{
    const variants = story.hook_variants || [];
    const tabs = document.getElementById('hookTabs');
    tabs.innerHTML = variants.map(v => `
      <button type="button" class="hook-btn ${{v.variant_id === state.hookId ? 'active' : ''}}" data-hook="${{esc(v.variant_id)}}">
        <span class="slot">${{esc(v.slot)}}</span>
        <span>${{esc(v.label)}} (${{v.duration_s}}s)</span>
      </button>
    `).join('');
    tabs.querySelectorAll('.hook-btn').forEach(btn => {{
      btn.addEventListener('click', () => {{
        state.hookId = btn.dataset.hook;
        renderAll();
      }});
    }});

    if (!activeHook) return;
    document.getElementById('hookMeta').textContent =
      `Variant ${{activeHook.slot}} · ${{activeHook.hook_type}} · ${{activeHook.duration_s}}s → payoff ${{activeHook.payoff_beat_id}}`;
    document.getElementById('hookQuote').textContent = `“${{activeHook.question_or_claim}}”`;
    document.getElementById('hookGrid').innerHTML = `
      <div class="hook-kv"><small>Opening Visual Cue</small>${{esc(activeHook.visual_cue)}}</div>
      <div class="hook-kv"><small>Retention Rationale</small>${{esc(activeHook.retention_rationale)}}</div>
      <div class="hook-kv"><small>Audio Cue &amp; Frame 1</small>${{esc(activeHook.audio_cue || activeHook.opening_visual)}}</div>
    `;
    const anchors = activeHook.source_anchors || [];
    document.getElementById('hookAnchors').innerHTML =
      '<span class="anchor-pill" style="color:var(--secondary)">Verified Source Anchors:</span>' +
      anchors.map(a => `<span class="anchor-pill">${{esc(a)}}</span>`).join('');
  }}

  function renderTimelineAndBeats(story) {{
    const beats = story.beats;
    const totalS = Math.max(0.1, story.duration_target_s);
    const counts = {{}};
    beats.forEach(b => {{ counts[b.visual_style] = (counts[b.visual_style] || 0) + 1; }});

    document.getElementById('timelineSummary').textContent =
      `${{beats.length}} beats · ${{totalS.toFixed(1)}}s total · ${{Object.keys(counts).length}} visual styles`;

    // Mix bar
    const sortedCounts = Object.entries(counts).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
    document.getElementById('mixBar').innerHTML = sortedCounts.map(([st, cnt]) => {{
      const meta = DATA.style_meta[st] || {{ label: st, color: '#fac585' }};
      const pct = (100 * cnt / beats.length).toFixed(1);
      return `<div style="width:${{pct}}%;background:${{meta.color}}" title="${{esc(meta.label)}}: ${{cnt}} (${{pct}}%)"></div>`;
    }}).join('');

    // Filter pills
    const pills = [
      `<button type="button" class="pill ${{state.visualFilter === 'all' ? 'active' : ''}}" data-vfilter="all">All visuals (${{beats.length}})</button>`,
      ...sortedCounts.map(([st, cnt]) => {{
        const meta = DATA.style_meta[st] || {{ label: st, color: '#fac585' }};
        const act = state.visualFilter === st ? 'active' : '';
        return `<button type="button" class="pill ${{act}}" data-vfilter="${{esc(st)}}"><span class="dot" style="background:${{meta.color}}"></span>${{esc(meta.label)}} (${{cnt}})</button>`;
      }})
    ];
    const pillEl = document.getElementById('filterPills');
    pillEl.innerHTML = pills.join('');
    pillEl.querySelectorAll('.pill').forEach(btn => {{
      btn.addEventListener('click', () => {{
        state.visualFilter = btn.dataset.vfilter;
        renderTimelineAndBeats(story);
      }});
    }});

    // Timeline bar
    document.getElementById('timelineBar').innerHTML = beats.map(b => {{
      const meta = DATA.style_meta[b.visual_style] || {{ label: b.visual_style, color: '#fac585' }};
      const w = Math.max(7, (100 * b.duration_s / totalS)).toFixed(1);
      const cls = b.custom_layer ? 'tblock custom-layer-block' : 'tblock';
      return `<a href="#${{esc(b.beat_id)}}" class="${{cls}}" style="width:${{w}}%;border-top:3px solid ${{meta.color}}" title="Beat #${{b.index}}: ${{esc(b.title)}} (${{b.duration_s}}s)">
        <span>#${{String(b.index).padStart(2,'0')}} · ${{b.duration_s}}s</span>
        <small>${{esc(b.style_pack_id || meta.label)}}</small>
      </a>`;
    }}).join('');

    // Update insert-after select options
    const sel = document.getElementById('insertAfter');
    const prevVal = sel.value || '2';
    sel.innerHTML = `<option value="0">Before Beat #1</option>` + beats.map(b =>
      `<option value="${{b.index}}">After Beat #${{b.index}} (${{esc(b.title.slice(0, 24))}})</option>`
    ).join('');
    if ([...sel.options].some(o => o.value === prevVal)) sel.value = prevVal;

    // Render beat cards (with cross-style transition dividers!)
    const container = document.getElementById('beatsContainer');
    const chunks = [];
    beats.forEach((b, idx) => {{
      if (idx > 0 && b.style_pack_id && beats[idx - 1].style_pack_id && b.style_pack_id !== beats[idx - 1].style_pack_id) {{
        chunks.push(`<div class="transition-divider">Style Transition @ ${{fmtTc(b.start_s)}} · ${{esc(beats[idx-1].style_pack_id)}} → ${{esc(b.style_pack_id)}} (${{esc(b.transition_in)}})</div>`);
      }}
      const meta = DATA.style_meta[b.visual_style] || {{ label: b.visual_style, color: '#fac585' }};
      const hidden = state.visualFilter !== 'all' && b.visual_style !== state.visualFilter ? 'hidden' : '';
      const isVertical = story.aspect_ratio === '9:16' || b.style_pack_id === 'viral_short_hook';
      const isNoir = b.style_pack_id === 'cinematic_noir';
      const sl = b.style_layer || {{}};
      const plateClasses = ['plate-preview', isVertical ? 'vertical' : '', isNoir ? 'noir' : ''].filter(Boolean).join(' ');

      let overlayHtml = '';
      if (isVertical) {{
        overlayHtml += `<div class="safe-box"><span class="safe-tag">9:16 SAFE ZONE</span></div>`;
      }}
      if (sl.zoom_box) {{
        const zb = sl.zoom_box;
        overlayHtml += `<div class="kb-box" style="left:${{(zb.x*100).toFixed(0)}}%;top:${{(zb.y*100).toFixed(0)}}%;width:${{(zb.w*100).toFixed(0)}}%;height:${{(zb.h*100).toFixed(0)}}%"></div>`;
      }}

      let extraBadge = '';
      if (sl.kpi_badge) extraBadge = `<div class="plate-extra">KPI: ${{esc(sl.kpi_badge)}}</div>`;
      else if (sl.evidence_id) extraBadge = `<div class="plate-extra">${{esc(sl.evidence_id)}} · AUDIT LOCKED</div>`;
      else if (sl.pedagogy_step) extraBadge = `<div class="plate-extra">${{esc(sl.pedagogy_step)}}</div>`;
      else if (sl.explainer_stage) extraBadge = `<div class="plate-extra">STAGE: ${{esc(sl.explainer_stage)}}</div>`;
      else if (sl.letterbox) extraBadge = `<div class="plate-extra">${{esc(sl.letterbox)}}</div>`;

      const cit = b.citation;
      const srcLink = cit.source_url.startsWith('http')
        ? `<a href="${{esc(cit.source_url)}}" target="_blank" rel="noopener noreferrer">${{esc(cit.attribution)}} ↗</a>`
        : `<code>${{esc(cit.attribution)}} (${{esc(cit.source_url)}})</code>`;
      const dlock = cit.date_lock_note
        ? `<div class="dlock">DATE-LOCK: ${{esc(cit.date_lock_note)}}</div>` : '';
      const customBadge = b.custom_layer
        ? `<span class="custom-tag">INSERTED LAYER: ${{esc(b.custom_layer.layer_type)}}</span>` : '';

      chunks.push(`
        <article class="beat ${{hidden}} ${{b.custom_layer ? 'is-custom' : ''}}" id="${{esc(b.beat_id)}}">
          <div class="beat-top">
            <span class="num">#${{String(b.index).padStart(2,'0')}} · ${{esc(b.act.toUpperCase())}}</span>
            <span class="tc">${{fmtTc(b.start_s)}} – ${{fmtTc(b.end_s)}} (${{b.duration_s}}s)</span>
            <span class="badge" style="border-color:${{meta.color}};color:${{meta.color}}">${{esc(meta.label)}}</span>
            ${{b.style_pack_id ? `<span class="pack-pill">${{esc(b.style_pack_id)}}</span>` : ''}}
            ${{customBadge}}
            <span class="status">${{esc(b.factual_status.replace(/_/g, ' '))}}</span>
          </div>
          <h3>${{esc(b.title)}}</h3>
          <div class="beat-grid">
            <div class="plate-wrap">
              <div class="${{plateClasses}}" style="border-color:${{meta.color}}">
                ${{overlayHtml}}
                <div class="plate-style" style="color:${{meta.color}}">${{esc(meta.label)}} · ${{esc(b.transition_in)}}</div>
                <div class="plate-cam">${{esc(b.camera_move)}}</div>
                ${{extraBadge}}
                <div class="plate-label">${{esc(b.on_screen_label)}}</div>
              </div>
              <div class="watermark"><strong>Lower-third (${{esc(sl.lower_third_style || 'standard')}}):</strong> ${{esc(b.on_screen_label)}}</div>
            </div>
            <div>
              <div class="vo-label">NARRATION · ${{esc(b.audio_cue.voice_pacing)}} ${{sl.tension_score ? `· TENSION ${{Math.round(sl.tension_score*100)}}%` : ''}}</div>
              <p class="vo">“${{esc(b.narration)}}”</p>
              <p class="prompt"><strong>Visual direction:</strong> ${{esc(b.visual_prompt)}}</p>
              <div class="audio-row">
                <span><strong>Music:</strong> ${{esc(b.audio_cue.music_mood)}}</span>
                <span><strong>SFX:</strong> ${{esc(b.audio_cue.sfx)}}</span>
              </div>
              <div class="cite-box">
                <div><strong>Captured:</strong> <code>${{esc(cit.captured_date)}}</code> &nbsp;·&nbsp; <strong>Source:</strong> ${{srcLink}}</div>
                ${{dlock}}
              </div>
            </div>
          </div>
        </article>
      `);
    }});
    container.innerHTML = chunks.join('');

    // Complete VO script
    document.getElementById('voText').value = beats.map(b =>
      `[${{fmtTc(b.start_s)}} – ${{fmtTc(b.end_s)}}] (#${{b.index}} ${{b.title}} · ${{b.style_pack_id || state.packId}})\\n${{b.narration}}`
    ).join('\\n\\n');
  }}

  function renderMatrixTable() {{
    const src = currentSource();
    const tbody = document.getElementById('matrixBody');
    const rows = DATA.pack_order.map(pid => {{
      const p = DATA.packs[pid];
      const v = src.validation[pid];
      const st = src.stories[pid];
      const mix = Object.entries(st.visual_mix_plan.counts_by_style).map(([k, c]) => `${{k}}(${{c}})`).join(', ');
      return `
        <tr class="${{state.packId === pid ? 'active-row' : ''}}" data-row-pack="${{esc(pid)}}">
          <td><strong>${{esc(p.name)}}</strong><br><small style="color:var(--muted)">${{esc(pid)}}</small></td>
          <td><code>${{esc(p.aspect_ratio)}}</code> · ${{esc(p.safe_zone.canvas || '')}}</td>
          <td><code>${{esc(p.cut_rhythm)}}</code></td>
          <td>${{v.beats}} beats · <strong>${{v.duration_s}}s</strong></td>
          <td><small>${{esc(mix)}}</small></td>
          <td><small>${{esc(p.lower_third_style)}}</small></td>
          <td><span class="chip pass">PASS (${{v.errors}}E / ${{v.warnings}}W)</span></td>
        </tr>
      `;
    }});
    tbody.innerHTML = rows.join('');
    tbody.querySelectorAll('tr').forEach(tr => {{
      tr.addEventListener('click', () => {{
        state.packId = tr.dataset.rowPack;
        state.visualFilter = 'all';
        state.insertedBeats = [];
        renderAll();
        window.scrollTo({{ top: 0, behavior: 'smooth' }});
      }});
    }});
  }}

  function renderAll() {{
    applyThemePalette();
    renderSourceBar();
    const {{ story, activeHook }} = buildActiveStory();
    renderMetaGrid(story);
    renderStyleGrid();
    renderHookPanel(story, activeHook);
    renderTimelineAndBeats(story);
    renderMatrixTable();
  }}

  const LAYER_PRESETS = {{
    kpi_counter: {{
      title: 'Inserted KPI Counter',
      visualStyle: 'diagram_plate',
      cameraMove: 'Animated tabular-nums KPI counter locking verified headline figure.',
      visualPrompt: 'High-contrast KPI callout overlay inserted between beats.',
      narration: 'Zoom in on the single verified figure anchoring this transition.',
    }},
    contradiction_callout: {{
      title: 'Inserted Chronology Audit',
      visualStyle: 'quote_plate',
      cameraMove: 'Crisp forensic highlight card comparing verified record dates.',
      visualPrompt: 'Red-accent contradiction & date-lock audit plate inserted mid-sequence.',
      narration: 'Check the exact dates side by side so zero timelines ever blur.',
    }},
    ken_burns_pullquote: {{
      title: 'Inserted Archival Pull-Quote',
      visualStyle: 'archival_clip',
      cameraMove: 'Slow Ken Burns zoom box framing verbatim archival headline.',
      visualPrompt: 'Vintage broadsheet pull-quote card inserted cleanly between shots.',
      narration: 'Look closely at the verbatim record preserved in the original press text.',
    }},
    analogy_overlay: {{
      title: 'Inserted Visual Analogy',
      visualStyle: 'diagram_plate',
      cameraMove: 'Step-by-step vector diagram translating mechanics into everyday intuition.',
      visualPrompt: 'Clean pedagogical diagram overlay inserted between core beats.',
      narration: 'Picture this mechanism as a simple physical model before moving forward.',
    }},
    code_benchmark: {{
      title: 'Inserted Benchmark Proof',
      visualStyle: 'terminal_code_plate',
      cameraMove: 'Split-screen terminal execution paired with deterministic timing bars.',
      visualPrompt: 'Monospace benchmark & test-pass verification plate.',
      narration: 'Run the command live and verify reproducible performance in real time.',
    }},
    transition_bumper: {{
      title: 'Inserted Style-Bridge Bumper',
      visualStyle: 'motion_plate',
      cameraMove: 'Kinetic wipe bumper transitioning smoothly across visual themes.',
      visualPrompt: 'High-energy visual bridge plate linking two distinct narrative acts.',
      narration: 'Now shift perspective from overview directly into on-the-ground proof.',
    }},
  }};

  document.getElementById('insertBeatBtn').addEventListener('click', () => {{
    const afterIndex = Number(document.getElementById('insertAfter').value || 1);
    const layerType = document.getElementById('insertLayerType').value;
    const preset = LAYER_PRESETS[layerType] || LAYER_PRESETS.kpi_counter;
    state.insertedBeats.push({{
      id: state.insertedBeats.length + 1,
      afterIndex,
      layerType,
      ...preset,
    }});
    renderAll();
  }});

  document.getElementById('resetInsertedBtn').addEventListener('click', () => {{
    state.insertedBeats = [];
    renderAll();
  }});

  document.getElementById('copyVoBtn').addEventListener('click', async () => {{
    const t = document.getElementById('voText');
    try {{ await navigator.clipboard.writeText(t.value); }} catch {{ t.select(); document.execCommand('copy'); }}
    const btn = document.getElementById('copyVoBtn');
    btn.textContent = 'Copied!';
    setTimeout(() => {{ btn.textContent = 'Copy VO Script'; }}, 1400);
  }});

  renderAll();
}})();
</script>
</body>
</html>"""
    out_path.write_text(doc, encoding="utf-8")
    return out_path


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Universal any-to-story auto-router, 8-style pack engine, and A/B/C multi-hook comparison generator."
    )
    ap.add_argument(
        "inputs",
        nargs="+",
        help="One or more local files, repo directories, HTML, Markdown, JSON, CSV, or URLs.",
    )
    ap.add_argument("-o", "--out", type=Path, required=True, help="Output directory for generated bundles.")
    ap.add_argument(
        "--source-type",
        default="auto",
        choices=["auto", "article", "book_chapter", "newspaper", "github_project"],
        help="Override auto-detected source type.",
    )
    ap.add_argument(
        "--style-pack",
        choices=list_style_packs(),
        help="Apply a single pluggable visual & narrative style pack.",
    )
    ap.add_argument(
        "--all-styles",
        action="store_true",
        help="Generate all 8 style packs + multi-style mixed sequence and interactive comparison HTML.",
    )
    ap.add_argument(
        "--mix-styles",
        help="Transition one video across multiple styles, e.g. '1:viral_short_hook,3:investigative_timeline,5:data_journalism'.",
    )
    ap.add_argument(
        "--hook",
        default="curiosity_gap",
        choices=list(VARIANT_ORDER),
        help="Active opening hook variant (all 3 A/B/C variants are always attached).",
    )
    ap.add_argument(
        "--source-url",
        action="append",
        dest="source_urls",
        help="Optional canonical source URL override (can be repeated once per input).",
    )
    ap.add_argument(
        "--aspect",
        choices=["16:9", "9:16", "1:1"],
        help="Optional aspect ratio override (preserving style pack default if omitted).",
    )
    ap.add_argument(
        "--showcase-html",
        type=Path,
        help="Optional explicit output path for the interactive Multi-Style & Multi-Hook Comparison HTML.",
    )
    ap.add_argument(
        "--no-strict-warnings",
        action="store_true",
        help="Allow validation warnings (default enforces validate_story.py --strict-warnings).",
    )
    args = ap.parse_args(argv)
    strict = not args.no_strict_warnings
    src_urls = args.source_urls or []

    # Mode 1: --all-styles (8-style matrix + mixed sequence + interactive comparison HTML)
    if args.all_styles:
        entries: List[Dict[str, Any]] = []
        for idx, inp in enumerate(args.inputs):
            s_url = src_urls[idx] if idx < len(src_urls) else None
            sub_out = args.out if len(args.inputs) == 1 else (args.out / slugify(Path(inp).stem or f"src-{idx+1}", 28))
            entry = generate_source_matrix(
                inp,
                sub_out,
                source_type_override=args.source_type,
                source_url=s_url,
                active_hook=args.hook,
                strict_warnings=strict,
            )
            entries.append(entry)
            print(
                f"OK any-to-story --all-styles [{entry['detection']['detected_type']}] -> "
                f"{sub_out} (8 styles + mixed_custom, 3 hooks each, strict PASS)"
            )

        html_out = args.showcase_html or (args.out / "comparison_storyboard.html")
        render_comparison_html(entries, html_out)
        print(f"OK comparison storyboard HTML -> {html_out} ({html_out.stat().st_size:,} bytes)")
        return 0

    # Mode 2: Single style pack OR --mix-styles
    inp = args.inputs[0]
    s_url = src_urls[0] if src_urls else None
    base_story, detection = build_base_story(
        inp,
        source_type_override=args.source_type,
        source_url=s_url,
        aspect_ratio=args.aspect or "16:9",
    )

    if args.mix_styles:
        beat_map = _parse_mix_spec(args.mix_styles)
        styled = mix_styles(base_story, beat_map)
        pack_for_hooks = None
        mode_label = f"mix_styles({args.mix_styles})"
    else:
        pid = args.style_pack or "documentary_atlas"
        styled = apply_style_pack(base_story, pid, preserve_aspect=bool(args.aspect))
        if args.aspect:
            styled["aspect_ratio"] = args.aspect
            styled["style_pack"]["aspect_ratio"] = args.aspect
        pack_for_hooks = pid
        mode_label = pid

    styled = attach_hook_variants(styled, active_variant=args.hook, style_pack_id=pack_for_hooks, source_story=base_story)
    ok, errs, warns = validate_story(styled)
    if not ok or (strict and warns):
        raise ValueError(f"Story failed strict validation: errors={errs}, warnings={warns}")

    bundle = write_story_bundle(styled, args.out)
    cli_ok, cli_out = _verify_strict_cli([bundle["json"]])
    if strict and not cli_ok:
        raise RuntimeError(f"validate_story.py --strict-warnings failed:\n{cli_out}")

    # Also render a comparison HTML with the active styled story + all 3 hooks interactive
    packs = load_style_packs()
    active_pid = styled["style_pack"]["pack_id"]
    single_entry = {
        "source_key": slugify(styled["source"]["title"], 32),
        "title": styled["title"],
        "source_title": styled["source"]["title"],
        "subtitle": styled["subtitle"],
        "detection": detection,
        "source": styled["source"],
        "stories": {active_pid: styled},
        "validation": {
            active_pid: {
                "ok": ok,
                "errors": len(errs),
                "warnings": len(warns),
                "beats": len(styled["beats"]),
                "duration_s": styled["duration_target_s"],
                "distinct_styles": styled["visual_mix_plan"]["distinct_styles"],
                "aspect_ratio": styled["aspect_ratio"],
            }
        },
        "packs_meta": {
            pid: {
                "pack_id": pid,
                "name": packs[pid]["name"],
                "category": packs[pid]["category"],
                "tagline": packs[pid]["tagline"],
                "aspect_ratio": packs[pid]["aspect_ratio"],
                "cut_rhythm": packs[pid]["cut_rhythm"],
                "lower_third_style": packs[pid]["lower_third_style"],
                "caption_style": packs[pid]["caption_style"],
                "palette": packs[pid]["palette"],
                "safe_zone": packs[pid]["safe_zone"],
            }
            for pid in list_style_packs()
        },
    }
    comp_path = args.showcase_html or (args.out / "comparison_storyboard.html")
    render_comparison_html([single_entry], comp_path)

    print(
        f"OK any-to-story [{detection['detected_type']} | {mode_label} | hook={args.hook}] -> "
        f"{bundle['json']} ({len(styled['beats'])} beats, {styled['duration_target_s']}s, strict PASS)"
    )
    print(f"   HTML: {bundle['html']}")
    print(f"   COMP: {comp_path}")
    print(f"   CSV:  {bundle['csv']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
