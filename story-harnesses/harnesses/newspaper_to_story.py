#!/usr/bin/env python3
"""newspaper-to-story: Convert a historical/modern newspaper article or OCR scan into an archival documentary StoryPackage."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.exporter import export_story_package
from core.hooks import generate_hooks
from core.narration import estimate_spoken_seconds
from core.provenance import (
    extract_dates,
    extract_numbers,
    locate_anchor,
    make_provenance,
    normalize_ws,
    utc_now_iso,
)
from core.schema import (
    AudioCue,
    Beat,
    LowerThird,
    Shot,
    StoryPackage,
    VerifiedClaim,
    VisualAsset,
)
from core.storyboard import allocate_shot_timings

_DATELINE_RE = re.compile(
    r"\b([A-Z][A-Z\.\s]{2,26}(?:,\s*[A-Z][A-Za-z\.]{1,12})?,?\s*"
    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2}(?:,?\s*\d{4})?)\s*(?:—|--|-|\.)"
)
_MONTH_DATE_RE = re.compile(
    r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December|"
    r"Jan\.|Feb\.|Mar\.|Apr\.|Aug\.|Sept?\.|Oct\.|Nov\.|Dec\.)\s+\d{1,2},?\s+\d{4}\b"
)


def _ocr_quality(text: str) -> float:
    words = text.split()
    if not words:
        return 0.0
    good = sum(
        1
        for w in words
        if re.fullmatch(r"[\"'“(]*[A-Za-z0-9][A-Za-z0-9'’\-\.,:;!?\"”)]*", w)
        and sum(ch.isalpha() for ch in w) >= max(1, len(w) // 2)
    )
    return good / len(words)


def _clean_ocr(text: str) -> Tuple[str, Dict[str, object]]:
    """Repair line-break hyphenation and quantify OCR cleanliness without altering factual wording."""
    raw_chars = max(1, len(text))
    hyphens_fixed = len(re.findall(r"([A-Za-z])-\s*\n\s*([a-z])", text))
    cleaned = re.sub(r"([A-Za-z])-\s*\n\s*([a-z])", r"\1\2", text)
    # Count non-standard OCR gibberish symbols
    weird = len(re.findall(r"[~^|`\\{}\[\]<>@#§¶¤]", cleaned))
    noise_ratio = round(weird / raw_chars, 4)
    confidence = round(max(0.55, min(0.99, 1.0 - noise_ratio * 8.0)), 3)
    return cleaned, {
        "hyphens_repaired": hyphens_fixed,
        "noise_ratio": noise_ratio,
        "estimated_ocr_confidence": confidence,
    }


def _parse_newspaper_input(raw_bytes: bytes, source_path: str) -> Dict[str, object]:
    raw_str = raw_bytes.decode("utf-8", errors="replace").strip()
    meta: Dict[str, str] = {}
    body_text = raw_str

    if raw_str.startswith("{"):
        try:
            obj = json.loads(raw_str)
            meta["masthead"] = str(obj.get("publication") or obj.get("masthead") or obj.get("title") or "")
            meta["issue_date"] = str(obj.get("date") or obj.get("issue_date") or "")
            meta["lccn"] = str(obj.get("lccn") or obj.get("identifier") or "")
            meta["place"] = str(obj.get("place_of_publication") or obj.get("place") or "")
            meta["headline"] = str(obj.get("headline") or "")
            meta["source_url"] = str(obj.get("url") or obj.get("source_url") or "")
            meta["archive_credit"] = str(obj.get("archive_credit") or obj.get("credit") or "Library of Congress / Public Domain Newspaper Archive")
            body_text = str(obj.get("ocr_text") or obj.get("text") or obj.get("body") or "")
        except json.JSONDecodeError:
            pass

    cleaned, ocr_stats = _clean_ocr(body_text)
    lines = [ln.strip() for ln in cleaned.splitlines() if ln.strip()]

    # Extract masthead, headline, subhead, dateline from clean text lines if not explicitly supplied
    masthead = meta.get("masthead", "")
    headline = meta.get("headline", "")
    subhead = ""
    dateline = ""
    issue_date = meta.get("issue_date", "")

    body_lines: List[str] = []
    for idx, ln in enumerate(lines):
        q_ln = _ocr_quality(ln)
        if idx < 4 and not masthead and q_ln >= 0.75 and len(ln) <= 90 and (ln.isupper() or any(k in ln.lower() for k in ("times", "tribune", "herald", "chronicle", "post", "call", "sun"))):
            masthead = ln
            continue
        if not issue_date and idx < 10:
            dm = _MONTH_DATE_RE.search(ln)
            if dm:
                issue_date = dm.group(0)
                if len(ln) <= 75 and not headline:
                    continue
        if not headline and idx < 60 and q_ln >= 0.85 and 18 <= len(ln) <= 95 and not re.search(r"[|_=]", ln) and "." not in ln[:-1] and len(ln.split()) >= 3 and (ln.isupper() or ln.istitle()):
            headline = ln.rstrip(".")
            continue
        if headline and not subhead and idx < 65 and q_ln >= 0.8 and 18 <= len(ln) <= 115 and not body_lines and (ln.isupper() or ln.istitle()):
            subhead = ln
            continue
        body_lines.append(ln)

    if not masthead:
        masthead = Path(source_path).stem.replace("_", " ").replace("-", " ").title()

    # Reconstruct clean paragraphs, preferring high-OCR-quality column passages
    all_paras = [normalize_ws(p) for p in re.split(r"\n\s*\n+", cleaned) if len(normalize_ws(p)) >= 55]
    clean_paras = [p for p in all_paras if _ocr_quality(p) >= 0.72 and "|" not in p]
    raw_paras = clean_paras if len(clean_paras) >= 3 else all_paras
    if len(raw_paras) < 3:
        joined = normalize_ws(" ".join(body_lines))
        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", joined) if len(s.strip()) >= 28 and _ocr_quality(s) >= 0.65]
        raw_paras = [" ".join(sents[i:i + 2]) for i in range(0, len(sents), 2)]
    if not raw_paras:
        raw_paras = [normalize_ws(cleaned)[:500]]

    if not headline:
        # Derive a clean headline from the top uppercase phrase or opening clean paragraph
        caps = [ln for ln in lines[:120] if 16 <= len(ln) <= 72 and ln.isupper() and _ocr_quality(ln) >= 0.85 and "|" not in ln]
        headline = caps[0] if caps else (raw_paras[0].split(".")[0][:92])

    full_body = "\n\n".join(raw_paras)
    m_dl = _DATELINE_RE.search(full_body) or _DATELINE_RE.search(cleaned)
    if m_dl:
        dateline = normalize_ws(m_dl.group(1))
    if not issue_date:
        dates = extract_dates(cleaned)
        issue_date = dates[0] if dates else "Historical Edition"

    # Separate reporter facts vs archival direct quotes (clean OCR sentences only)
    quotes: List[Tuple[int, str]] = []
    facts: List[Tuple[int, str]] = []
    for p_idx, para in enumerate(raw_paras):
        for qm in re.finditer(r"[“\"]([^”\"]{24,220})[”\"]", para):
            qt = normalize_ws(qm.group(1))
            if _ocr_quality(qt) >= 0.75:
                quotes.append((p_idx, qt))
        for sent in re.split(r"(?<=[.!?])\s+", para):
            s = sent.strip()
            if 42 <= len(s) <= 230 and _ocr_quality(s) >= 0.76 and "|" not in s:
                facts.append((p_idx, s))

    ocr_stats["clean_paragraphs"] = len(raw_paras)
    ocr_stats["filtered_facts"] = len(facts)
    ocr_stats["archival_quotes"] = len(quotes)

    return {
        "masthead": masthead,
        "headline": headline,
        "subhead": subhead,
        "dateline": dateline or f"{meta.get('place', 'Archive Dispatch')} · {issue_date}",
        "issue_date": issue_date,
        "lccn": meta.get("lccn", ""),
        "source_url": meta.get("source_url", ""),
        "archive_credit": meta.get("archive_credit", "Public Domain Historical Newspaper Archive"),
        "paragraphs": raw_paras,
        "canonical_body": full_body,
        "facts": facts,
        "quotes": quotes,
        "ocr_stats": ocr_stats,
    }


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:48] or "newspaper-story"


def build_newspaper_story(
    raw_bytes: bytes,
    source_path: str,
    source_url: str = "",
    source_license: str = "Public Domain (Pre-1929 U.S. Newspaper)",
) -> Tuple[StoryPackage, str]:
    parsed = _parse_newspaper_input(raw_bytes, source_path)
    masthead = str(parsed["masthead"])
    headline = str(parsed["headline"])
    subhead = str(parsed["subhead"])
    dateline = str(parsed["dateline"])
    issue_date = str(parsed["issue_date"])
    lccn = str(parsed["lccn"])
    credit = str(parsed["archive_credit"])
    canonical_body = str(parsed["canonical_body"])
    canonical_url = source_url or str(parsed["source_url"]) or source_path
    facts: List[Tuple[int, str]] = parsed["facts"]  # type: ignore[assignment]
    quotes: List[Tuple[int, str]] = parsed["quotes"]  # type: ignore[assignment]

    # Select up to 6 reporter facts + up to 2 direct archival quotes
    claims: List[VerifiedClaim] = []
    seen = set()

    def _add_claim(p_idx: int, txt: str, cat: str) -> None:
        key = txt[:55].lower()
        if key in seen:
            return
        seen.add(key)
        cid = f"C-{len(claims) + 1:02d}"
        anchor = locate_anchor(
            canonical_body,
            txt,
            source_id=_slug(masthead),
            locator=f"Column / ¶{p_idx + 1}",
            url=canonical_url,
        )
        claims.append(
            VerifiedClaim(
                claim_id=cid,
                text=txt,
                category=cat,
                anchor=anchor,
                numeric_values=extract_numbers(txt),
                date_mentions=extract_dates(txt),
                verified=True,
            )
        )

    # Prioritize lead + numeric/dated facts
    ranked_facts = sorted(
        facts,
        key=lambda item: (
            -(2 if item[0] == 0 else 0)
            - len(extract_numbers(item[1])) * 1.4
            - len(extract_dates(item[1])) * 1.2,
            item[0],
        ),
    )
    for p_idx, s in ranked_facts:
        cat = "metric" if extract_numbers(s) else ("date" if extract_dates(s) else "fact")
        _add_claim(p_idx, s, cat)
        if len(claims) >= 6:
            break
    for p_idx, q in quotes[:2]:
        _add_claim(p_idx, q, "quote")

    if not claims:
        _add_claim(0, canonical_body[:180], "fact")

    hooks = generate_hooks(
        headline,
        claims,
        medium="newspaper",
        context={"dateline": f"{masthead}, {issue_date}"},
    )

    def _c(i: int) -> VerifiedClaim:
        return claims[min(i, len(claims) - 1)]

    zoom_boxes = [
        {"x": 0.04, "y": 0.03, "w": 0.92, "h": 0.28},  # Full masthead & banner
        {"x": 0.05, "y": 0.24, "w": 0.34, "h": 0.44},  # Column 1 dateline lead
        {"x": 0.05, "y": 0.48, "w": 0.34, "h": 0.42},  # Column 1 lower facts
        {"x": 0.36, "y": 0.26, "w": 0.32, "h": 0.42},  # Column 2 core event
        {"x": 0.36, "y": 0.52, "w": 0.32, "h": 0.38},  # Column 2 archival quote
        {"x": 0.66, "y": 0.26, "w": 0.30, "h": 0.45},  # Column 3 aftermath
        {"x": 0.06, "y": 0.08, "w": 0.88, "h": 0.84},  # Pull back to full broadsheet
    ]

    beat_specs = [
        ("B-01", "hook", "Front-Page Banner", 0.82),
        ("B-02", "setup", "Dateline & Dispatch", 0.52),
        ("B-03", "escalation", "Reported Facts on the Wire", 0.72),
        ("B-04", "pivot", "Archival Eyewitness Record", 0.88),
        ("B-05", "proof", "Verified Figures & Fallout", 0.78),
        ("B-06", "resolution", "Preserved in Newsprint", 0.58),
    ]
    beats: List[Beat] = [
        Beat(
            beat_id=bid,
            phase=phase,
            title=btitle,
            summary=_c(i).text[:130],
            target_duration_s=5.8,
            tension_score=tens,
            claim_ids=[_c(i).claim_id],
        )
        for i, (bid, phase, btitle, tens) in enumerate(beat_specs)
    ]

    shot_defs = [
        ("B-01", "Masthead & Banner", "Macro Ken Burns zoom-out", "Rack focus on halftone ink over masthead and banner headline", f"Open tight on '{headline}' in {masthead} ({issue_date}).", hooks[0].spoken_line, ["SFX: archival microfilm reel lock", "Music: muted upright bass + brushed snare"], _c(0)),
        ("B-02", "Dateline Dispatch", "Diagonal pan to column 1", "Highlight dateline stamp and opening wire paragraph", f"Track down column 1 from dateline ({dateline}).", _c(0).text, ["SFX: subtle telegraph key clicks (-20 dB)"], _c(0)),
        ("B-03", "Core Wire Facts", "Vertical column tilt", "Warm parchment spotlight isolating verified column lines", f"Highlight verified facts from {_c(1).anchor.locator}.", _c(1).text, ["Music: documentary strings sustain"], _c(1)),
        ("B-03", "Escalating Detail", "Snap-zoom across gutter", "Cross-column callout highlighting dates and figures", f"Shift across column gutter to {_c(2).anchor.locator}.", _c(2).text, ["SFX: crisp newsprint crease"], _c(2)),
        ("B-04", "Archival Quote", "Slow push-in on quote box", "Pull-quote typography overlay framed over original column", f"Isolate direct archival testimony from {_c(min(6, len(claims)-1)).anchor.locator}.", _c(min(6, len(claims) - 1)).text, ["Voice: pause 0.4s before direct quotation", "Ambience: quiet archive room tone"], _c(min(6, len(claims) - 1))),
        ("B-05", "Measured Fallout", "Horizontal scan", "Annotated lower-third displaying date and archive call number", f"Track closing column figures from {_c(3).anchor.locator}.", _c(3).text, ["Music: piano motif resolves"], _c(3)),
        ("B-06", "Full Broadsheet Hold", "Smooth pull-back to full page", "Complete front page with permanent bibliographic lower-third", f"Pull back to full {masthead} front page with date & credit.", _c(min(4, len(claims) - 1)).text, ["Music: final warm chord decay"], _c(min(4, len(claims) - 1))),
    ]

    shots: List[Shot] = []
    for idx, (bid, label, cam, treat, action, narr, cues, clm) in enumerate(shot_defs, 1):
        lt = LowerThird(
            line1=masthead,
            line2=f"{headline[:68]}" + (f" · {subhead[:32]}" if subhead and idx == 1 else ""),
            date_label=issue_date,
            source_credit=f"{credit}" + (f" ({lccn})" if lccn else ""),
            style="archival",
        )
        shots.append(
            Shot(
                shot_number=idx,
                beat_id=bid,
                label=label,
                in_s=0.0,
                out_s=0.0,
                duration_s=estimate_spoken_seconds(narr, wpm=142.0, pad_s=1.2),
                camera_move=cam,
                visual_treatment=treat,
                action=action,
                narration=narr,
                sound_cues=cues,
                lower_third=lt,
                claim_ids=[clm.claim_id],
                metadata={
                    "zoom_box": zoom_boxes[(idx - 1) % len(zoom_boxes)],
                    "masthead": masthead,
                    "headline": headline,
                    "dateline": dateline,
                },
            )
        )

    total_dur = allocate_shot_timings(shots, wpm=142.0)
    audio_map = [
        AudioCue("sfx", 0.0, 1.5, "Microfilm projector click and archival newsprint settle", -16.0),
        AudioCue("music", 0.8, total_dur - 1.2, "Restrained period documentary score (cello + felt piano)", -19.0),
        AudioCue("ambience", 0.0, total_dur, "Warm tape hiss / archival reading-room air", -30.0),
    ]

    prov = make_provenance(
        source_path=source_path,
        source_url=canonical_url,
        source_bytes=raw_bytes,
        source_license=source_license,
        attribution=f"{masthead} ({issue_date}) — {credit}",
    )

    package = StoryPackage(
        harness="newspaper-to-story",
        story_id=f"newspaper-{_slug(masthead + '-' + issue_date)}",
        title=f"{headline.title() if headline.isupper() else headline}",
        subtitle=f"{masthead} · {issue_date} · Archival Broadcast Storyboard",
        logline=f"Archival documentary adaptation of {masthead} ({issue_date}), separating masthead, dateline ({dateline}), verified wire facts, and preserved quotations with dated lower-thirds and Ken Burns zoom framing.",
        source_title=f"{masthead} ({issue_date})",
        generated_at=utc_now_iso(),
        total_duration_s=total_dur,
        hooks=hooks,
        beats=beats,
        claims=claims,
        shots=shots,
        audio_map=audio_map,
        assets=[
            VisualAsset(
                asset_id="A-01",
                kind="archival_scan",
                path_or_url=canonical_url,
                caption=f"{masthead} — {issue_date}",
                credit=credit,
                license=source_license,
            )
        ],
        provenance=prov,
        metadata={
            "masthead": masthead,
            "headline": headline,
            "dateline": dateline,
            "issue_date": issue_date,
            "lccn": lccn,
            "ocr_stats": parsed["ocr_stats"],
        },
    )
    return package, canonical_body


def run_cli(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Convert a historical/modern newspaper OCR text or JSON into a StoryPackage.")
    ap.add_argument("--input", required=True, help="Path to newspaper OCR .txt or LoC metadata .json file")
    ap.add_argument("--out", required=True, help="Output directory")
    ap.add_argument("--source-url", default="", help="Canonical archive URL (e.g. Chronicling America / LoC item URL)")
    ap.add_argument("--license", default="Public Domain (Library of Congress / Pre-1929 Newspaper)", help="Source license")
    args = ap.parse_args(argv)

    p = Path(args.input).resolve()
    pkg, canonical_body = build_newspaper_story(
        raw_bytes=p.read_bytes(),
        source_path=str(p),
        source_url=args.source_url,
        source_license=args.license,
    )
    summary = export_story_package(pkg, Path(args.out), source_text=canonical_body)
    print(
        f"[newspaper-to-story] {summary['story_id']} -> {summary['out_dir']} "
        f"({summary['shots']} shots, {summary['duration_s']}s, "
        f"{summary['provenance']['verified_claims']}/{summary['provenance']['total_claims']} verified)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(run_cli())
