#!/usr/bin/env python3
"""article-to-story: Convert a web article (HTML/Markdown/Text) into a verified StoryPackage."""

from __future__ import annotations

import argparse
import html as html_mod
import re
import sys
import urllib.request
from html.parser import HTMLParser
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

_SKIP_TAGS = {"script", "style", "noscript", "nav", "footer", "aside", "svg", "form", "button"}
_BOILERPLATE_RE = re.compile(
    r"(cookie|privacy policy|subscribe|sign up|newsletter|all rights reserved|accessibility|skip to content|share this|follow us|javascript)",
    re.I,
)


class _ArticleHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip_depth = 0
        self.in_title = False
        self.in_block: Optional[str] = None
        self.buf: List[str] = []
        self.title = ""
        self.h1 = ""
        self.meta: Dict[str, str] = {}
        self.paragraphs: List[Tuple[str, str]] = []  # (tag, text)
        self.images: List[Tuple[str, str]] = []  # (src, alt)

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        ad = {k.lower(): (v or "") for k, v in attrs}
        if t in _SKIP_TAGS:
            self.skip_depth += 1
            return
        if self.skip_depth > 0:
            return
        if t == "title":
            self.in_title = True
            self.buf = []
        elif t == "meta":
            k = (ad.get("name") or ad.get("property") or "").lower()
            v = ad.get("content", "").strip()
            if k and v and k not in self.meta:
                self.meta[k] = v
        elif t in ("h1", "h2", "h3", "p", "blockquote", "figcaption"):
            self.in_block = t
            self.buf = []
        elif t == "img":
            src = ad.get("src", "").strip()
            alt = ad.get("alt", "").strip()
            if src and not src.startswith("data:") and any(ext in src.lower() for ext in (".jpg", ".jpeg", ".png", ".webp")):
                self.images.append((src, alt))

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in _SKIP_TAGS and self.skip_depth > 0:
            self.skip_depth -= 1
            return
        if self.skip_depth > 0:
            return
        if t == "title" and self.in_title:
            self.title = normalize_ws("".join(self.buf))
            self.in_title = False
            self.buf = []
        elif self.in_block == t:
            txt = normalize_ws("".join(self.buf))
            if txt:
                if t == "h1" and not self.h1:
                    self.h1 = txt
                self.paragraphs.append((t, txt))
            self.in_block = None
            self.buf = []

    def handle_data(self, data: str) -> None:
        if self.skip_depth == 0 and (self.in_title or self.in_block):
            self.buf.append(data)


def _parse_article(raw_text: str, is_html: bool) -> Dict[str, object]:
    if is_html:
        p = _ArticleHTMLParser()
        p.feed(raw_text)
        title = p.h1 or p.meta.get("og:title") or p.title or "Untitled Article"
        title = re.sub(r"\s*[-|–]\s*NASA Science.*$", "", title).strip()
        byline = p.meta.get("author") or p.meta.get("dc.creator") or ""
        pub_date = (
            p.meta.get("article:published_time")
            or p.meta.get("dc.date")
            or p.meta.get("publish-date")
            or ""
        )[:10]
        canonical = p.meta.get("og:url") or ""
        desc = p.meta.get("description") or p.meta.get("og:description") or ""
        blocks: List[Tuple[str, str]] = []
        seen = set()
        for tag, txt in p.paragraphs:
            if tag in ("p", "blockquote") and len(txt) < 42:
                continue
            if _BOILERPLATE_RE.search(txt) and len(txt) < 180:
                continue
            if txt in seen:
                continue
            seen.add(txt)
            blocks.append((tag, txt))
        images = list(dict.fromkeys(p.images))[:8]
        return {
            "title": title,
            "byline": byline,
            "pub_date": pub_date,
            "canonical_url": canonical,
            "description": desc,
            "blocks": blocks,
            "images": images,
        }

    # Markdown / plain text parsing
    lines = raw_text.splitlines()
    title = "Untitled Article"
    blocks = []
    cur: List[str] = []
    for ln in lines:
        s = ln.strip()
        if s.startswith("# ") and title == "Untitled Article":
            title = s[2:].strip()
        elif s.startswith("## "):
            if cur:
                blocks.append(("p", normalize_ws(" ".join(cur))))
                cur = []
            blocks.append(("h2", s[3:].strip()))
        elif not s:
            if cur:
                blocks.append(("p", normalize_ws(" ".join(cur))))
                cur = []
        else:
            cur.append(re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s))
    if cur:
        blocks.append(("p", normalize_ws(" ".join(cur))))
    body_paras = [(t, x) for t, x in blocks if t != "p" or len(x) >= 35]
    return {
        "title": title,
        "byline": "",
        "pub_date": "",
        "canonical_url": "",
        "description": body_paras[0][1][:180] if body_paras else "",
        "blocks": body_paras,
        "images": [],
    }


def _split_sentences(text: str) -> List[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z“\"])", text) if len(s.strip()) >= 28]


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:48] or "article-story"


def build_article_story(
    raw_bytes: bytes,
    source_path: str,
    source_url: str = "",
    source_license: str = "Public Domain / Editorial Source",
    attribution: str = "",
) -> Tuple[StoryPackage, str]:
    raw_text = raw_bytes.decode("utf-8", errors="replace")
    is_html = "<html" in raw_text[:2000].lower() or "<p>" in raw_text[:4000].lower() or "</p>" in raw_text[:8000].lower()
    parsed = _parse_article(raw_text, is_html=is_html)

    title = str(parsed["title"])
    blocks: List[Tuple[str, str]] = parsed["blocks"]  # type: ignore[assignment]
    body_paragraphs = [txt for tag, txt in blocks if tag in ("p", "blockquote")]
    if not body_paragraphs:
        body_paragraphs = [txt for _, txt in blocks] or [normalize_ws(raw_text)[:600]]

    # Canonical body text used for exact character-offset provenance auditing
    canonical_body = "\n\n".join(body_paragraphs)
    canonical_url = source_url or str(parsed["canonical_url"]) or source_path
    pub_date = str(parsed["pub_date"]) or (extract_dates(canonical_body)[0] if extract_dates(canonical_body) else "")
    byline = str(parsed["byline"]) or "Editorial Reporting"
    attr = attribution or f"{title} ({byline})"

    # Score sentences to extract high-signal, verifiable claims
    scored: List[Tuple[float, int, str, str]] = []
    for p_idx, para in enumerate(body_paragraphs):
        for sent in _split_sentences(para):
            nums = extract_numbers(sent)
            dates = extract_dates(sent)
            has_quote = any(q in sent for q in ('"', "“", "”"))
            score = 1.0 + len(nums) * 1.4 + len(dates) * 1.2 + (1.5 if has_quote else 0.0)
            if p_idx < 3:
                score += 1.2
            if 55 <= len(sent) <= 210:
                score += 0.9
            cat = "quote" if has_quote else ("metric" if nums else ("date" if dates else "fact"))
            scored.append((score, p_idx, sent, cat))

    scored.sort(key=lambda x: (-x[0], x[1]))
    chosen_claims: List[Tuple[int, str, str]] = []
    seen_s = set()
    for _, p_idx, sent, cat in scored:
        key = sent[:60].lower()
        if key in seen_s:
            continue
        seen_s.add(key)
        chosen_claims.append((p_idx, sent, cat))
        if len(chosen_claims) >= 8:
            break
    chosen_claims.sort(key=lambda x: x[0])

    if not chosen_claims:
        chosen_claims = [(0, body_paragraphs[0][:200], "fact")]

    claims: List[VerifiedClaim] = []
    for i, (p_idx, sent, cat) in enumerate(chosen_claims, 1):
        cid = f"C-{i:02d}"
        anchor = locate_anchor(
            canonical_body,
            sent,
            source_id=_slug(title),
            locator=f"Paragraph {p_idx + 1}",
            url=canonical_url,
        )
        claims.append(
            VerifiedClaim(
                claim_id=cid,
                text=sent,
                category=cat,
                anchor=anchor,
                numeric_values=extract_numbers(sent),
                date_mentions=extract_dates(sent),
                verified=True,
            )
        )

    hooks = generate_hooks(title, claims, medium="article")

    # Build 6 documentary narrative beats
    beat_specs = [
        ("B-01", "hook", "The Signal in the Data", 0.78),
        ("B-02", "setup", "Scale & Geographic Context", 0.45),
        ("B-03", "escalation", "Measured Trajectory", 0.68),
        ("B-04", "pivot", "Drivers Beneath the Trend", 0.84),
        ("B-05", "proof", "Verified Record & Voices", 0.92),
        ("B-06", "resolution", "What the Evidence Means", 0.62),
    ]
    beats: List[Beat] = []
    for idx, (bid, phase, btitle, tension) in enumerate(beat_specs):
        c_slice = [claims[min(idx, len(claims) - 1)].claim_id]
        if idx + 1 < len(claims) and idx in (2, 4):
            c_slice.append(claims[idx + 1].claim_id)
        beats.append(
            Beat(
                beat_id=bid,
                phase=phase,
                title=btitle,
                summary=claims[min(idx, len(claims) - 1)].text[:135],
                target_duration_s=6.0,
                tension_score=tension,
                claim_ids=c_slice,
            )
        )

    # Visual assets extracted from article
    assets: List[VisualAsset] = []
    for idx, (src, alt) in enumerate(parsed["images"], 1):  # type: ignore[arg-type]
        assets.append(
            VisualAsset(
                asset_id=f"A-{idx:02d}",
                kind="photo",
                path_or_url=src,
                caption=alt or f"Source figure {idx}",
                credit=attr,
                license=source_license,
            )
        )

    def _c(i: int) -> VerifiedClaim:
        return claims[min(i, len(claims) - 1)]

    def _headline_metric(c: VerifiedClaim) -> str:
        if c.numeric_values:
            return c.numeric_values[0]
        if c.date_mentions:
            return c.date_mentions[0]
        return c.category.upper()

    shot_blueprints = [
        ("B-01", "Opening Hook", "Slow aerial push-in", "Full-bleed opening visual with crisp headline counter", hooks[0].visual_opener, hooks[0].spoken_line, ["Music: low documentary pulse enters (-18 dB)", "SFX: soft data-lock click"], _c(0), True),
        ("B-02", "Baseline Context", "Pull-back reveal", "Annotated map/context card anchoring geographic scale", f"Establish primary context from {_c(1).anchor.locator}.", _c(1).text, ["Ambience: subtle wind / field tone (-26 dB)"], _c(1), True),
        ("B-03", "Historical Benchmark", "Side-by-side comparison wipe", "Before/after divider sweep marking verified baseline dates", f"Wipe between earliest and latest observations cited in {_c(2).anchor.locator}.", _c(2).text, ["SFX: clean vertical wipe whoosh", "Music: rhythmic pulse tightens"], _c(2), True),
        ("B-03", "Quantified Shift", "Macro chart zoom", "Animated numeric callout locking onto measured figure", f"Zoom onto primary measurement from {_c(3).anchor.locator}.", _c(3).text, ["SFX: crisp telemetry tick on key number"], _c(3), False),
        ("B-04", "Systemic Driver", "Annotated overlay pan", "Layered diagram linking cause to observed change", f"Highlight underlying mechanism reported in {_c(4).anchor.locator}.", _c(4).text, ["Music: strings swell slowly beneath narration"], _c(4), True),
        ("B-05", "Primary Evidence", "Measured push-in", "Direct excerpt callout anchored to original source span", f"Present verified observation from {_c(5).anchor.locator}.", _c(5).text, ["Voice: slow down slightly on key figures"], _c(5), False),
        ("B-05", "Wider Consequence", "Wide establishing hold", "Contextual plate showing downstream impact", f"Frame broader implications cited in {_c(6).anchor.locator}.", _c(6).text, ["Music: strip percussion to open space for voice"], _c(6), True),
        ("B-06", "Closing Takeaway", "Slow pull-out to slate", "Clean end frame with full source attribution and date", "Hold final visual frame and fade in verifiable source provenance.", _c(7).text, ["Music: resolve chord and fade to silence (-inf)"], _c(7), True),
    ]

    shots: List[Shot] = []
    for idx, (bid, label, cam, treat, action, narr, cues, clm, has_lt) in enumerate(shot_blueprints, 1):
        lt = (
            LowerThird(
                line1=title,
                line2=f"{label} · {clm.anchor.locator}",
                date_label=clm.date_mentions[0] if clm.date_mentions else pub_date,
                source_credit=attr,
                style="documentary",
            )
            if has_lt
            else None
        )
        shots.append(
            Shot(
                shot_number=idx,
                beat_id=bid,
                label=label,
                in_s=0.0,
                out_s=0.0,
                duration_s=estimate_spoken_seconds(narr, wpm=145.0, pad_s=1.1),
                camera_move=cam,
                visual_treatment=treat,
                action=action,
                narration=narr,
                sound_cues=cues,
                lower_third=lt,
                asset_ref=assets[(idx - 1) % len(assets)].asset_id if assets else "",
                claim_ids=[clm.claim_id],
                metadata={"headline_metric": _headline_metric(clm)},
            )
        )

    total_dur = allocate_shot_timings(shots)
    audio_map = [
        AudioCue("music", 0.0, total_dur, "Minimal documentary pulse (piano + warm low synth bed)", -19.0),
        AudioCue("sfx", shots[2].in_s, 1.2, "Clean comparison divider sweep", -15.0),
        AudioCue("ambience", shots[1].in_s, max(4.0, total_dur - shots[1].in_s - 3.0), "Subtle natural exterior tone matching setting", -26.0),
        AudioCue("music", max(0.0, total_dur - 4.0), 4.0, "Final chord sustain and clean tail fade", -16.0),
    ]

    prov = make_provenance(
        source_path=source_path,
        source_url=canonical_url,
        source_bytes=raw_bytes,
        source_license=source_license,
        attribution=attr,
    )

    package = StoryPackage(
        harness="article-to-story",
        story_id=f"article-{_slug(title)}",
        title=title,
        subtitle=f"Verified Documentary Storyboard · {len(claims)} Source-Anchored Claims",
        logline=str(parsed["description"]) or claims[0].text,
        source_title=title,
        generated_at=utc_now_iso(),
        total_duration_s=total_dur,
        hooks=hooks,
        beats=beats,
        claims=claims,
        shots=shots,
        audio_map=audio_map,
        assets=assets,
        provenance=prov,
        metadata={"pub_date": pub_date, "byline": byline, "paragraph_count": len(body_paragraphs)},
    )
    return package, canonical_body


def run_cli(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Convert a web article (HTML/MD/TXT or URL) into a verified StoryPackage.")
    ap.add_argument("--input", required=True, help="Local file path or http(s) URL to ingest")
    ap.add_argument("--out", required=True, help="Output directory for storyboard bundle")
    ap.add_argument("--source-url", default="", help="Canonical source URL for provenance record")
    ap.add_argument("--license", default="Public Domain (U.S. Government / NASA)", help="Source license label")
    ap.add_argument("--attribution", default="", help="Custom source attribution credit")
    args = ap.parse_args(argv)

    if args.input.startswith(("http://", "https://")):
        req = urllib.request.Request(args.input, headers={"User-Agent": "TeleionStoryHarness/1.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
        src_path = args.input
        src_url = args.source_url or args.input
    else:
        p = Path(args.input).resolve()
        raw = p.read_bytes()
        src_path = str(p)
        src_url = args.source_url

    pkg, canonical_body = build_article_story(
        raw_bytes=raw,
        source_path=src_path,
        source_url=src_url,
        source_license=args.license,
        attribution=args.attribution,
    )
    summary = export_story_package(pkg, Path(args.out), source_text=canonical_body)
    print(
        f"[article-to-story] {summary['story_id']} -> {summary['out_dir']} "
        f"({summary['shots']} shots, {summary['duration_s']}s, "
        f"{summary['provenance']['verified_claims']}/{summary['provenance']['total_claims']} verified)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(run_cli())
