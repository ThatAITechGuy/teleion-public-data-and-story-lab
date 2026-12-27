#!/usr/bin/env python3
"""Validate staged Intel bit drafts against non-saving POST /bits/check.

SAFETY GUARDRAIL:
  - ONLY calls non-saving `POST https://intel.teleionlabs.com/bits/check`.
  - NEVER submits to `POST /bits` or `POST /bits/add`.
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

CHECK_URL = "https://intel.teleionlabs.com/bits/check"
USER_AGENT = "TeleionOpenMediaLab/1.0 (https://teleionlabs.com; non-saving-validator)"
REPO_ROOT = Path(__file__).resolve().parent.parent


def check_bits_live(bits: list[dict[str, Any]], batch_size: int = 4) -> list[dict[str, Any]]:
    """Run non-saving POST /bits/check in polite batches."""
    results: list[dict[str, Any]] = []
    for start in range(0, len(bits), batch_size):
        chunk = bits[start : start + batch_size]
        payload = json.dumps({"bits": chunk}).encode("utf-8")
        req = urllib.request.Request(
            CHECK_URL,
            data=payload,
            headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"HTTP {exc.code} from /bits/check: {body[:400]}") from exc
        batch_res = data.get("results", [])
        results.extend(batch_res)
        if start + batch_size < len(bits):
            time.sleep(0.8)
    return results


def summarize_results(bits: list[dict[str, Any]], results: list[dict[str, Any]]) -> dict[str, Any]:
    valid_count = sum(1 for r in results if r.get("valid") is True)
    exists_count = sum(1 for r in results if r.get("already_exists") is True)
    scores = [float(r.get("value_score", 0)) for r in results if isinstance(r.get("value_score"), (int, float))]
    avg_score = round(sum(scores) / len(scores), 2) if scores else 0.0
    per_bit = []
    for bit, res in zip(bits, results):
        per_bit.append({
            "title": bit["title"],
            "link": bit["link"],
            "valid": bool(res.get("valid")),
            "already_exists": bool(res.get("already_exists", False)),
            "value_score": res.get("value_score"),
            "priority": res.get("priority"),
            "gate_issue": res.get("gate_issue"),
            "left_out": res.get("left_out", []),
            "dimensions": res.get("dimensions", {}),
            "improvements": res.get("improvements", []),
        })
    return {
        "total_bits": len(bits),
        "valid_count": valid_count,
        "already_exists_count": exists_count,
        "avg_value_score": avg_score,
        "min_value_score": min(scores) if scores else 0.0,
        "max_value_score": max(scores) if scores else 0.0,
        "all_passed": (valid_count == len(bits) and exists_count == 0 and avg_score >= 80.0),
        "per_bit": per_bit,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate staged Intel bits via non-saving POST /bits/check.")
    parser.add_argument("--draft", type=Path, default=REPO_ROOT / "intel" / "open_media_bits_draft.json")
    parser.add_argument("--write-report", action="store_true", help="Embed non-saving check_report back into draft file")
    args = parser.parse_args(argv)

    doc = json.loads(args.draft.read_text(encoding="utf-8"))
    bits = doc["bits"] if isinstance(doc, dict) and "bits" in doc else doc
    results = check_bits_live(bits)
    summary = summarize_results(bits, results)

    print(
        f"CHECK SUMMARY | total={summary['total_bits']} | valid={summary['valid_count']}/{summary['total_bits']} | "
        f"already_exists={summary['already_exists_count']} | avg_score={summary['avg_value_score']} "
        f"(min={summary['min_value_score']}, max={summary['max_value_score']}) | all_passed={summary['all_passed']}"
    )
    for item in summary["per_bit"]:
        print(
            f"  - score={item['value_score']:>2} valid={str(item['valid']):5s} exists={str(item['already_exists']):5s} "
            f"| {item['title'][:64]}"
        )
        if item["gate_issue"]:
            print("      GATE_ISSUE:", item["gate_issue"])
        if item["left_out"]:
            print("      LEFT_OUT:", item["left_out"])
        if item["improvements"]:
            for imp in item["improvements"]:
                print(f"      IMPROVE ({imp.get('dimension')}): {imp.get('message')}")

    if args.write_report and isinstance(doc, dict):
        doc["check_report"] = summary
        args.draft.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return 0 if summary["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
