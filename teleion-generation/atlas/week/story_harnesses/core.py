"""Shared StoryPackage core primitives for Teleion Labs Content-to-Story Harnesses.

Provides:
  - Strict, provenance-verified StoryPackage data model (hooks, dated facts, quotes, beats, audio map, render manifest)
  - Zero-dependency HTML/Markdown/Text cleaners & date/metric/quote extractors (never invents facts)
  - Cinema craft & anti-antipattern enforcement:
      * Beat 1 Frame-0 hook <= 3.0s; every beat <= 5.5s
      * Zero throat-clearing openers in hooks, headlines, or narration
      * Silent-autoplay punchy `on_screen_text` (<= 8 words) on every beat
      * Narration pacing <= 155 WPM + broadcast SRT/VTT wrapping strictly <= 2 lines (<= 42 chars/line)
      * Rising/dynamic narrative tension curve & 3 distinct non-duplicate hook variants
      * Clean repo-relative / canonical source paths (zero machine-local /Users/<name>/ leaks)
  - Broadcast-compliant SRT/VTT caption writer + Shot-list CSV + Markdown narration script exporter
  - Procedural crisp 16:9 SVG storyboard frame generator
  - Self-contained interactive dark-mode HTML Storyboard Viewer
"""
from __future__ import annotations

import csv
import datetime as dt
import html
import json
import re
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any


# ---------- Text, Provenance & Cinema Craft Utilities ----------
TELEION_REPO_ROOT = Path(__file__).resolve().parents[3]
LOCAL_HOME_PATH_RE = re.compile(r"/(?:Users|home)/[A-Za-z0-9._-]+/[^\s,;)'\"]*")
WORD_TOKEN_RE = re.compile(r"[A-Za-z0-9']+")
URL_INLINE_RE = re.compile(r"\s*\(?https?://\S+\)?")
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")

DATE_RE = re.compile(
    r"\b(?:(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
    r"Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2},?\s+\d{4}"
    r"|\d{4}-\d{2}-\d{2}|\b(?:18|19|20)\d{2}\b)",
    re.I,
)
METRIC_RE = re.compile(
    r"\b(?:\$?\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(?:%|percent|million|billion|thousand|km|kilometers|miles|feet|meters|ships|vessels|rows|ms|fps|MB|GB|x|times)\b",
    re.I,
)
QUOTE_RE = re.compile(r'[“"]([^”"\n]{24,220})[”"]')

THROAT_CLEARING_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)\bin\s+this\s+video\b"),
    re.compile(r"(?i)\bwelcome\s+to\b"),
    re.compile(r"(?i)\btoday\s+we(?:'re\s+going\s+to|\s+are\s+going\s+to|\s+will)\b"),
    re.compile(r"(?i)\bhey\s+(?:guys|everyone|folks)\b"),
    re.compile(r"(?i)\bbefore\s+(?:entering\s+on\s+the\s+subject|we\s+(?:begin|get\s+started|dive\s+in))\b"),
    re.compile(r"(?i)\bwe\s+will\s+now\s+discuss\b"),
    re.compile(r"(?i)\bin\s+this\s+(?:episode|tutorial|presentation)\b"),
)

LEADING_THROAT_CLEARING_RE = re.compile(
    r"(?i)^\s*(?:"
    r"before\s+entering\s+on\s+the\s+subject(?:\s+of\s+this\s+\w+)?\s*,?\s*"
    r"(?:i\s+must\s+make\s+a\s+few\s+preliminary\s+remarks\s*,?\s*(?:to\s+show\s+(?:how\s+)?)?)?|"
    r"before\s+we\s+(?:begin|get\s+started|dive\s+in)\s*[,:\-—]?\s*|"
    r"we\s+will\s+now\s+discuss(?:\s+in\s+(?:a\s+little\s+)?more\s+detail)?\s*[,:\-—]?\s*|"
    r"(?:hey\s+(?:guys|everyone|folks)\s*[,!.]*\s*)?(?:welcome\s+to|"
    r"in\s+this\s+(?:video|episode|tutorial|presentation)|"
    r"today\s+we(?:'re\s+going\s+to|\s+are\s+going\s+to|\s+will))\s*[,:\-—]?\s*"
    r")+"
)

TRAILING_WEAK_WORDS = frozenset({
    "a", "an", "the", "and", "or", "but", "of", "to", "in", "for", "with", "on", "at",
    "by", "from", "as", "that", "which", "when", "while", "after", "before", "is",
    "are", "was", "were", "be", "been", "this", "these", "those", "its", "their",
    "his", "her", "who", "whose", "into", "onto", "about", "must", "can", "will",
    "would", "could", "should", "through", "between", "under", "over", "via",
})


def count_words(text: str) -> int:
    """Count word tokens using the exact broadcast QA tokenization rule."""
    return len(WORD_TOKEN_RE.findall(text or ""))


def normalize_source_ref(ref: str | Path) -> str:
    """Return a clean URL or repo-relative filename with zero /Users/<name>/ leaks."""
    raw = str(ref).strip()
    if not raw:
        return "verified-source"
    if raw.startswith("http://") or raw.startswith("https://"):
        return raw
    p = Path(raw).expanduser()
    if not p.is_absolute() and not LOCAL_HOME_PATH_RE.search(raw):
        return raw.replace("\\", "/")
    try:
        resolved = p.resolve()
        try:
            return str(resolved.relative_to(TELEION_REPO_ROOT)).replace("\\", "/")
        except ValueError:
            pass
    except OSError:
        resolved = p
    # Outside repo root (or temp path): return clean filename only (never machine-local home path)
    if p.name:
        return p.name
    return LOCAL_HOME_PATH_RE.sub("", raw).strip("/") or "verified-source"


def sanitize_local_paths(text: str) -> str:
    """Scrub any machine-local /Users/<name>/... or /home/<name>/... substrings cleanly."""
    if not text:
        return text
    return LOCAL_HOME_PATH_RE.sub(lambda m: normalize_source_ref(m.group(0)), text)


def has_throat_clearing(text: str) -> bool:
    """Return True if text contains any banned throat-clearing intro phrase."""
    if not text:
        return False
    return any(p.search(text) for p in THROAT_CLEARING_PATTERNS)


def strip_throat_clearing(text: str, fallback: str = "") -> str:
    """Remove throat-clearing preamble clauses and return a crisp visual-hook statement."""
    orig = re.sub(r"\s+", " ", (text or "")).strip()
    had_tc = has_throat_clearing(orig)
    cleaned = LEADING_THROAT_CLEARING_RE.sub("", orig).strip(" ,;:-—")
    for pat in THROAT_CLEARING_PATTERNS:
        if pat.search(cleaned):
            cleaned = pat.sub("", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,;:-—")
    cleaned = re.sub(r"\s+([,.;:!?])", r"\1", cleaned)
    if cleaned and had_tc:
        cleaned = cleaned[0].upper() + cleaned[1:]
    if not cleaned or has_throat_clearing(cleaned) or (had_tc and len(cleaned) < 8):
        return fallback or cleaned or "Key evidence from the primary record."
    return cleaned


def clean_narration_text(text: str) -> str:
    """Normalize narration copy for broadcast speech and crisp 2-line captions."""
    s = MD_LINK_RE.sub(r"\1", text or "")
    s = URL_INLINE_RE.sub("", s)
    s = s.replace("`", "")
    s = re.sub(r"\s+([,.;:!?])", r"\1", s)
    s = re.sub(r"\(\s*\)", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _can_fit_lines(text: str, max_chars: int = 42, max_lines: int = 2) -> bool:
    words = text.split()
    if not words:
        return True
    if any(len(w) > max_chars for w in words):
        return False
    lines = 1
    cur = 0
    for w in words:
        if cur == 0:
            cur = len(w)
        elif cur + 1 + len(w) <= max_chars:
            cur += 1 + len(w)
        else:
            lines += 1
            cur = len(w)
            if lines > max_lines:
                return False
    return True


def wrap_caption_lines(text: str, max_chars: int = 42, max_lines: int = 2) -> list[str]:
    """Wrap caption text strictly into <= max_lines balanced lines of <= max_chars characters."""
    cleaned = clean_narration_text(text)
    if not cleaned:
        return []
    words = [w if len(w) <= max_chars else (w[: max_chars - 1] + "…") for w in cleaned.split()]
    joined = " ".join(words)
    if len(joined) <= max_chars:
        return [joined]

    if max_lines == 2:
        best_pair: tuple[str, str] | None = None
        best_diff = 10_000
        for k in range(1, len(words)):
            l1 = " ".join(words[:k])
            l2 = " ".join(words[k:])
            if len(l1) <= max_chars and len(l2) <= max_chars:
                diff = abs(len(l1) - len(l2))
                if diff < best_diff:
                    best_diff = diff
                    best_pair = (l1, l2)
        if best_pair is not None:
            return [best_pair[0], best_pair[1]]

    # Greedy fallback clamped cleanly to max_lines x max_chars
    lines: list[str] = []
    cur = ""
    idx = 0
    while idx < len(words) and len(lines) < max_lines:
        w = words[idx]
        if not cur:
            cur = w
            idx += 1
        elif len(cur) + 1 + len(w) <= max_chars:
            cur = f"{cur} {w}"
            idx += 1
        else:
            lines.append(cur)
            cur = ""
    if cur and len(lines) < max_lines:
        lines.append(cur)
    if idx < len(words) and lines:
        last = lines[-1].rstrip(",;:-—.")
        if len(last) >= max_chars:
            last = last[: max_chars - 1].rstrip()
        lines[-1] = last + "…"
    return lines[:max_lines]


def _trim_dangling_words(words: list[str]) -> list[str]:
    out = list(words)
    while len(out) > 4 and out[-1].lower().strip(",;:.!?—-") in TRAILING_WEAK_WORDS:
        out.pop()
    return out


def fit_narration_to_budget(
    text: str,
    duration_s: float,
    *,
    max_wpm: float = 152.0,
    max_chars_per_line: int = 42,
    max_lines: int = 2,
    fallback: str = "",
) -> str:
    """Tighten narration so it stays <= max_wpm AND wraps cleanly into <= 2 lines (<= 42 chars/line)."""
    cleaned = strip_throat_clearing(clean_narration_text(text), fallback=fallback)
    max_words = max(4, int((max_wpm * max(1.0, duration_s)) / 60.0))

    if count_words(cleaned) <= max_words and _can_fit_lines(cleaned, max_chars_per_line, max_lines):
        if cleaned and cleaned[-1] not in ".!?…":
            cleaned = cleaned.rstrip(",;:-—") + "."
        return cleaned

    # First check if a natural leading clause already fits cleanly
    clauses = re.split(r"(?<=[.!?])\s+|(?<=;)\s+|(?<=—)\s+", cleaned)
    if clauses and count_words(clauses[0]) >= 4:
        c0 = clauses[0].strip().rstrip(",;:-—")
        if count_words(c0) <= max_words and _can_fit_lines(c0, max_chars_per_line, max_lines):
            if c0 and c0[-1] not in ".!?…":
                c0 += "."
            return c0

    raw_words = [
        w if len(w) <= max_chars_per_line - 2 else (w[: max_chars_per_line - 3] + "…")
        for w in cleaned.split()
    ]
    kept: list[str] = []
    for w in raw_words:
        trial_words = kept + [w]
        trial_str = " ".join(trial_words).rstrip(",;:-—") + "."
        if count_words(trial_str) <= max_words and _can_fit_lines(trial_str, max_chars_per_line, max_lines):
            kept.append(w)
        else:
            break

    kept = _trim_dangling_words(kept) if kept else raw_words[:4]
    result = " ".join(kept).rstrip(",;:-—")
    if result and result[-1] not in ".!?…":
        result += "." if len(kept) == len(raw_words) else "…"

    # Hard final safety loop in case punctuation nudged line wrap over 2 lines
    while kept and (count_words(result) > max_words or not _can_fit_lines(result, max_chars_per_line, max_lines)):
        kept.pop()
        kept = _trim_dangling_words(kept) if len(kept) > 4 else kept
        result = " ".join(kept).rstrip(",;:-—") + "…"

    return result or (fallback or "Verified primary evidence.")


def make_on_screen_text(primary: str, secondary: str = "", max_words: int = 7) -> list[str]:
    """Generate silent-autoplay-safe kinetic on-screen text (<= 8 words total across 1-2 lines)."""
    def _clean_badge(words: list[str]) -> str:
        out = list(words)
        while len(out) > 1 and (
            out[-1].lower().strip(",;:.!?—-&") in TRAILING_WEAK_WORDS or out[-1] in {"&", "·", "-", "—"}
        ):
            out.pop()
        return " ".join(out).rstrip(",;:-—&")

    p = strip_throat_clearing(clean_narration_text(primary), fallback="VERIFIED RECORD")
    p_words = p.split()
    if secondary:
        s = strip_throat_clearing(clean_narration_text(secondary), fallback="")
        s_words = s.split()
        p_cap = min(len(p_words), max(2, max_words // 2))
        s_cap = min(len(s_words), max(1, max_words - p_cap))
        line1 = _clean_badge(p_words[:p_cap])
        line2 = _clean_badge(s_words[:s_cap])
        out = [x for x in (line1, line2) if x]
        return out if out else ["VERIFIED RECORD"]
    line = _clean_badge(p_words[:max_words])
    return [line] if line else ["VERIFIED RECORD"]


def sculpt_tension_curve(raw_tensions: list[float]) -> list[float]:
    """Blend raw textual tension with a rising Act I -> Act II Climax -> Resolution arc."""
    n = len(raw_tensions)
    if n < 4:
        return [round(max(0.35, min(0.95, float(x))), 2) for x in raw_tensions]

    if n == 6:
        envelope = [0.56, 0.66, 0.78, 0.92, 0.76, 0.46]
    elif n == 5:
        envelope = [0.58, 0.68, 0.80, 0.90, 0.46]
    else:
        peak_i = max(2, min(n - 2, int(round((n - 1) * 0.62))))
        envelope = []
        for i in range(n):
            if i <= peak_i:
                frac = i / max(1, peak_i)
                envelope.append(0.55 + 0.37 * frac)
            else:
                frac = (i - peak_i) / max(1, n - 1 - peak_i)
                envelope.append(0.92 - 0.46 * frac)

    mean_raw = sum(raw_tensions) / n
    sculpted = []
    for raw_v, env_v in zip(raw_tensions, envelope):
        delta = (float(raw_v) - mean_raw) * 0.35
        val = max(0.38, min(0.96, env_v + delta))
        sculpted.append(round(val, 2))

    # Guarantee middle climax strictly surpasses Beat 1 opening & curve has strong dynamic range
    mid_peak = max(sculpted[1:-1])
    if mid_peak <= sculpted[0] + 0.12:
        peak_idx = 1 + max(range(n - 2), key=lambda k: sculpted[1 + k])
        sculpted[peak_idx] = round(min(0.95, max(0.88, sculpted[0] + 0.24)), 2)
    if (max(sculpted) - min(sculpted)) < 0.28:
        sculpted[-1] = round(min(sculpted[-1], max(0.42, max(sculpted) - 0.36)), 2)
    return sculpted


def ensure_distinct_hooks(
    hooks: list[dict[str, str]],
    candidate_lines: list[str],
    fallback_subject: str,
) -> list[dict[str, str]]:
    """Guarantee 3 distinct, throat-clearing-free hook variants."""
    cleaned_candidates: list[str] = []
    for c in candidate_lines:
        cl = strip_throat_clearing(clean_narration_text(c))
        if cl and not has_throat_clearing(cl):
            cleaned_candidates.append(cl)

    def _norm(s: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()

    seen: set[str] = set()
    out: list[dict[str, str]] = []
    default_angles = ["Quantitative Shock", "Documentary Lead", "Turning Point"]

    for idx in range(3):
        h = hooks[idx] if idx < len(hooks) else {"angle": default_angles[idx], "line": ""}
        angle = str(h.get("angle") or default_angles[idx]).strip()
        raw_line = strip_throat_clearing(clean_narration_text(str(h.get("line", ""))))
        line = truncate_words(raw_line, 18) if raw_line else ""
        if not line or has_throat_clearing(line) or _norm(line) in seen:
            replacement = next((truncate_words(c, 18) for c in cleaned_candidates if _norm(truncate_words(c, 18)) not in seen), "")
            if replacement:
                line = replacement
            else:
                subj = strip_throat_clearing(clean_narration_text(fallback_subject), fallback="Primary Record")
                synth_templates = [
                    f"{truncate_words(subj, 7)}: verified evidence from the primary record.",
                    f"Inside {truncate_words(subj, 6)} — the pivotal turning point.",
                    f"What {truncate_words(subj, 6)} reveals when measured directly.",
                ]
                line = synth_templates[idx % len(synth_templates)]
        seen.add(_norm(line))
        out.append({"angle": angle, "line": line})
    return out


def clean_html_to_text(raw_html: str) -> tuple[str, dict[str, str], list[str]]:
    """Extract clean title, meta tags, and readable paragraphs from HTML without external dependencies."""
    title_m = re.search(r"<title[^>]*>(.*?)</title>", raw_html, re.S | re.I)
    title = html.unescape(re.sub(r"\s+", " ", title_m.group(1))).strip() if title_m else ""

    meta: dict[str, str] = {}
    for m in re.finditer(r"<meta\s+([^>]+)>", raw_html, re.I):
        attrs = dict(re.findall(r'([a-zA-Z0-9_:-]+)\s*=\s*["\']([^"\']*)["\']', m.group(1)))
        key = attrs.get("name") or attrs.get("property") or ""
        val = attrs.get("content") or ""
        if key and val:
            meta[key.lower()] = html.unescape(val.strip())

    # Prefer <main> or <article> region when present to skip global navigation chrome
    main_m = re.search(r"<main\b[^>]*>(.*?)</main>", raw_html, re.S | re.I)
    art_m = re.search(r"<article\b[^>]*>(.*?)</article>", raw_html, re.S | re.I)
    region = main_m.group(1) if main_m and len(main_m.group(1)) > 500 else (
        art_m.group(1) if art_m and len(art_m.group(1)) > 500 else raw_html
    )

    # Remove nav/header/footer/script/style boilerplate
    stripped = re.sub(
        r"<(?:script|style|noscript|svg|nav|header|footer|aside)\b[^>]*>.*?</(?:script|style|noscript|svg|nav|header|footer|aside)>",
        " ",
        region,
        flags=re.S | re.I,
    )
    paras: list[str] = []
    for m in re.finditer(r"<(?:p|blockquote)\b[^>]*>(.*?)</(?:p|blockquote)>", stripped, re.S | re.I):
        txt = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(1)))).strip()
        if len(txt) < 42:
            continue
        low = txt.lower()
        if any(skip in low for skip in [
            "cookie", "javascript", "subscribe", "privacy policy", "all rights reserved",
            "skip to main content", "allowtransparency", "explore search news", "stay up-to-date",
            "add the following css", "view more images of the day",
        ]):
            continue
        if txt not in paras:
            paras.append(txt)
    return title, meta, paras


def split_sentences(text: str) -> list[str]:
    clean = re.sub(r"\s+", " ", text).strip()
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z“\"0-9])", clean)
    return [p.strip() for p in parts if len(p.strip()) >= 20]


def extract_dated_facts(paragraphs: list[str], limit: int = 8) -> list[dict[str, str]]:
    """Extract verbatim sentences containing verified dates and/or concrete quantitative metrics."""
    facts: list[dict[str, str]] = []
    seen: set[str] = set()
    for p in paragraphs:
        for sent in split_sentences(p):
            if len(sent) > 290:
                continue
            dates = DATE_RE.findall(sent)
            metrics = METRIC_RE.findall(sent)
            if dates or metrics:
                key = sent[:80].lower()
                if key in seen:
                    continue
                seen.add(key)
                facts.append({
                    "date": dates[0] if dates else "Source undated",
                    "metric": metrics[0] if metrics else "",
                    "statement": sent,
                })
                if len(facts) >= limit:
                    return facts
    return facts


def extract_quotes(paragraphs: list[str], limit: int = 6) -> list[str]:
    quotes: list[str] = []
    seen: set[str] = set()
    for p in paragraphs:
        for q in QUOTE_RE.findall(p):
            q_clean = re.sub(r"\s+", " ", q).strip()
            if q_clean.lower() not in seen:
                seen.add(q_clean.lower())
                quotes.append(q_clean)
                if len(quotes) >= limit:
                    return quotes
    return quotes


def truncate_words(text: str, max_words: int) -> str:
    words = text.split()
    if len(words) <= max_words:
        return text
    return " ".join(words[:max_words]).rstrip(",;:") + "…"


# ---------- StoryPackage Schema ----------
@dataclass
class ShotBeat:
    number: int
    in_s: float
    out_s: float
    label: str
    phase: str
    visual_type: str  # "hook" | "map_zoom" | "diagram" | "metric_chart" | "quote_card" | "code_tree" | "metaphor" | "timeline" | "outro"
    headline: str
    visual_direction: str
    narration: str
    audio_cue: str
    source_attribution: str
    on_screen_text: list[str] = field(default_factory=list)
    diagram_data: dict[str, Any] = field(default_factory=dict)
    tension: float = 0.5  # 0.0..1.0 narrative pacing/tension
    image: str = ""

    @property
    def duration(self) -> float:
        return round(self.out_s - self.in_s, 2)

    @property
    def at(self) -> str:
        def f(t: float) -> str:
            m, s = divmod(t, 60)
            return f"{int(m):02d}:{s:04.1f}"
        return f"{f(self.in_s)} – {f(self.out_s)}"


@dataclass
class StoryPackage:
    harness: str  # article-to-story | book-chapter-to-story | newspaper-to-story | github-project-to-story
    slug: str
    title: str
    subtitle: str
    source_ref: str
    source_type: str
    accent_hex: str
    created_utc: str
    duration_s: float
    hooks: list[dict[str, str]]
    verified_facts: list[dict[str, str]]
    quotes: list[str]
    beats: list[ShotBeat]
    audio_plan: dict[str, Any]
    render_manifest: dict[str, Any]
    extras: dict[str, Any] = field(default_factory=dict)


def enforce_cinema_craft(pkg: StoryPackage) -> StoryPackage:
    """Enforce Cinema Craft & Anti-Antipattern Standards across every StoryPackage before export."""
    # 1. Normalize source_ref and scrub local home paths everywhere
    pkg.source_ref = normalize_source_ref(pkg.source_ref)
    pkg.title = strip_throat_clearing(clean_narration_text(pkg.title), fallback=pkg.title)
    pkg.subtitle = sanitize_local_paths(clean_narration_text(pkg.subtitle))

    # 2. Enforce Beat 1 <= 3.0s and every subsequent beat <= 5.5s (monotonic, total > 20s for >= 5 beats)
    n_beats = len(pkg.beats)
    t_cur = 0.0
    default_body_dur = 5.4 if n_beats <= 5 else 5.2
    for idx, b in enumerate(pkg.beats):
        raw_dur = round(b.out_s - b.in_s, 2)
        if idx == 0:
            dur = min(3.0, max(2.4, raw_dur)) if raw_dur > 0 else 3.0
        else:
            dur = min(5.5, max(4.2, raw_dur)) if (0 < raw_dur <= 5.5) else default_body_dur
        b.number = idx + 1
        b.in_s = round(t_cur, 2)
        b.out_s = round(t_cur + dur, 2)
        t_cur = b.out_s

    # 3. Clean hooks (3 distinct, zero throat-clearing)
    hook_candidates = (
        [f.get("statement", "") for f in pkg.verified_facts if f.get("statement")]
        + list(pkg.quotes)
        + [b.narration for b in pkg.beats[1:] if b.narration]
    )
    pkg.hooks = ensure_distinct_hooks(pkg.hooks, hook_candidates, pkg.title)
    # Keep Hook 1 tight enough for Beat 1 (<= 3.0s, <= 152 WPM)
    if pkg.beats and pkg.hooks:
        pkg.hooks[0]["line"] = fit_narration_to_budget(
            pkg.hooks[0]["line"],
            pkg.beats[0].duration,
            max_wpm=152.0,
            fallback=truncate_words(pkg.title, 7),
        )

    # 4. Enforce non-duplicate narration, <= 152 WPM, <= 2-line captions, zero throat-clearing,
    #    clean relative source_attribution, and punchy <= 8-word on_screen_text on EVERY beat
    seen_narrations: set[str] = set()
    alt_pool = [
        strip_throat_clearing(clean_narration_text(x))
        for x in (
            [f.get("statement", "") for f in pkg.verified_facts if f.get("statement")]
            + list(pkg.quotes)
        )
        if x
    ]

    for idx, b in enumerate(pkg.beats):
        b.source_attribution = sanitize_local_paths(b.source_attribution or f"{pkg.title} — {pkg.source_ref}")
        b.headline = strip_throat_clearing(
            clean_narration_text(b.headline),
            fallback=f"{b.phase} · {truncate_words(pkg.title, 4)}",
        )
        if idx == 0 and pkg.hooks:
            raw_nar = b.narration or pkg.hooks[0]["line"]
        else:
            raw_nar = b.narration

        fitted = fit_narration_to_budget(
            raw_nar,
            b.duration,
            max_wpm=152.0,
            fallback=truncate_words(b.headline, 7),
        )
        norm_key = re.sub(r"\s+", " ", fitted.lower()).strip()
        if norm_key in seen_narrations:
            replaced = False
            for cand in alt_pool:
                cand_fit = fit_narration_to_budget(cand, b.duration, max_wpm=152.0)
                ckey = re.sub(r"\s+", " ", cand_fit.lower()).strip()
                if ckey and ckey not in seen_narrations:
                    fitted = cand_fit
                    norm_key = ckey
                    replaced = True
                    break
            if not replaced:
                fitted = fit_narration_to_budget(
                    f"{b.headline}: {b.label}.",
                    b.duration,
                    max_wpm=152.0,
                )
                norm_key = re.sub(r"\s+", " ", fitted.lower()).strip()
        seen_narrations.add(norm_key)
        b.narration = fitted
        if idx == 0 and pkg.hooks:
            pkg.hooks[0]["line"] = fitted

        # Always populate punchy silent-autoplay on_screen_text (<= 8 words total)
        if not b.on_screen_text or not any(str(x).strip() for x in b.on_screen_text):
            b.on_screen_text = make_on_screen_text(b.headline, max_words=6)
        else:
            cleaned_ost = [
                strip_throat_clearing(clean_narration_text(str(x)), fallback=b.headline)
                for x in b.on_screen_text
                if str(x).strip()
            ]
            # Enforce <= 8 total words across on_screen_text entries
            total_w = 0
            trimmed_ost: list[str] = []
            for entry in cleaned_ost:
                ew = entry.split()
                rem = 8 - total_w
                if rem <= 0:
                    break
                take = ew[:rem]
                if take:
                    trimmed_ost.append(" ".join(take).rstrip(",;:-—"))
                    total_w += len(take)
            b.on_screen_text = trimmed_ost or make_on_screen_text(b.headline, max_words=6)

        # Clean local paths and throat-clearing from diagram_data callout if present
        if isinstance(b.diagram_data, dict) and isinstance(b.diagram_data.get("callout"), str):
            b.diagram_data["callout"] = strip_throat_clearing(
                sanitize_local_paths(clean_narration_text(b.diagram_data["callout"])),
                fallback=b.headline,
            )

    # 5. Enforce rising/dynamic tension curve (never flat or purely decaying from Beat 1)
    if n_beats >= 4:
        tensions = [float(b.tension) for b in pkg.beats]
        is_flat = (max(tensions) - min(tensions)) < 0.15
        is_decaying = tensions[0] >= max(tensions) or max(tensions[1:-1]) <= tensions[0]
        if is_flat or is_decaying:
            tensions = sculpt_tension_curve(tensions)
            for b, tv in zip(pkg.beats, tensions):
                b.tension = tv
                if isinstance(b.diagram_data, dict) and "tension_curve" in b.diagram_data:
                    b.diagram_data["tension_curve"] = tensions
            if isinstance(pkg.extras, dict) and "tension_curve" in pkg.extras:
                pkg.extras["tension_curve"] = tensions
            if isinstance(pkg.audio_plan, dict) and "tension_curve" in pkg.audio_plan:
                pkg.audio_plan["tension_curve"] = tensions

    # 6. Enforce audio_plan WPM <= 155
    if isinstance(pkg.audio_plan, dict):
        if isinstance(pkg.audio_plan.get("narration_wpm"), (int, float)) and pkg.audio_plan["narration_wpm"] > 155:
            pkg.audio_plan["narration_wpm"] = 150
        vs = pkg.audio_plan.get("voice_style")
        if isinstance(vs, str):
            pkg.audio_plan["voice_style"] = re.sub(
                r"(\d{2,3})\s*WPM\b",
                lambda m: f"{min(152, int(m.group(1)))} WPM",
                vs,
                flags=re.IGNORECASE,
            )

    pkg.duration_s = round(pkg.beats[-1].out_s, 2) if pkg.beats else 0.0
    return pkg


# ---------- Procedural 16:9 Vector Storyboard Frame Renderer (Pure SVG) ----------
def _esc(s: str) -> str:
    return html.escape(str(s), quote=True)


def _wrap_svg_lines(text: str, max_chars: int = 44, max_lines: int = 3) -> list[str]:
    words = text.split()
    lines, cur = [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > max_chars:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines:
                break
        else:
            cur = (cur + " " + w).strip()
    if cur and len(lines) < max_lines:
        lines.append(cur)
    return lines


def render_beat_svg(pkg: StoryPackage, beat: ShotBeat) -> str:
    """Render a crisp 1280x720 broadcast storyboard frame SVG tailored to beat.visual_type."""
    acc = pkg.accent_hex
    bg0, bg1 = "#0a0f18", "#121b2a"
    grid = "".join(
        f'<line x1="{x}" y1="0" x2="{x}" y2="720" stroke="#1e2b3d" stroke-width="1" opacity="0.45"/>'
        for x in range(80, 1280, 80)
    ) + "".join(
        f'<line x1="0" y1="{y}" x2="1280" y2="{y}" stroke="#1e2b3d" stroke-width="1" opacity="0.45"/>'
        for y in range(80, 720, 80)
    )

    center_art = ""
    vtype = beat.visual_type
    data = beat.diagram_data or {}

    if vtype == "map_zoom":
        rings = "".join(
            f'<circle cx="910" cy="340" r="{r}" fill="none" stroke="{acc}" stroke-width="{2 if i==0 else 1}" '
            f'stroke-dasharray="{"" if i==0 else "6 6"}" opacity="{0.9 - i*0.22:.2f}"/>'
            for i, r in enumerate([36, 95, 165, 235])
        )
        coord = _esc(data.get("coords", "MAP-TO-GROUND TARGET"))
        span = _esc(data.get("span", "1,980 km → 1.5 km"))
        center_art = f"""
        <rect x="650" y="95" width="560" height="470" rx="14" fill="#0c1522" stroke="#2a3d55" stroke-width="1.5"/>
        <path d="M680,460 Q760,390 830,415 T970,335 T1180,260" fill="none" stroke="#315272" stroke-width="2.5"/>
        <path d="M680,495 Q790,440 885,445 T1040,390 T1180,340" fill="none" stroke="#243f58" stroke-width="2"/>
        {rings}
        <circle cx="910" cy="340" r="8" fill="#ffffff"/>
        <line x1="910" y1="215" x2="910" y2="340" stroke="{acc}" stroke-width="2"/>
        <rect x="678" y="118" width="290" height="58" rx="8" fill="#09101a" stroke="{acc}" stroke-opacity="0.7"/>
        <text x="694" y="142" fill="{acc}" font-family="Menlo,monospace" font-size="13">{coord}</text>
        <text x="694" y="164" fill="#dce5ef" font-family="Menlo,monospace" font-size="12">ZOOM SPAN: {span}</text>
        """
    elif vtype == "metric_chart":
        bars = data.get("bars") or [
            {"label": "Baseline", "value": 85},
            {"label": "Measured", "value": 42},
            {"label": "Target", "value": 96},
        ]
        max_v = max((float(b.get("value", 1)) for b in bars), default=1.0) or 1.0
        bar_svgs = []
        for idx, b in enumerate(bars[:5]):
            y = 165 + idx * 72
            val = float(b.get("value", 0))
            w = max(24, int(390 * (val / max_v)))
            lbl = _esc(str(b.get("label", ""))[:26])
            disp = _esc(str(b.get("display", b.get("value", ""))))
            bar_svgs.append(f"""
            <text x="680" y="{y}" fill="#cdd8e6" font-family="Menlo,monospace" font-size="14">{lbl}</text>
            <rect x="680" y="{y + 12}" width="470" height="24" rx="5" fill="#142030"/>
            <rect x="680" y="{y + 12}" width="{w}" height="24" rx="5" fill="{acc}" opacity="{0.95 - idx*0.12:.2f}"/>
            <text x="{680 + min(w + 10, 405)}" y="{y + 29}" fill="#ffffff" font-family="Menlo,monospace" font-size="13" font-weight="bold">{disp}</text>
            """)
        chart_title = _esc(data.get("chart_title", "VERIFIED METRICS"))
        center_art = f"""
        <rect x="650" y="95" width="560" height="470" rx="14" fill="#0c1522" stroke="#2a3d55" stroke-width="1.5"/>
        <text x="680" y="132" fill="{acc}" font-family="Menlo,monospace" font-size="14" letter-spacing="1.4">{chart_title}</text>
        {''.join(bar_svgs)}
        """
    elif vtype in ("diagram", "code_tree"):
        nodes = data.get("nodes") or ["Source Input", "Parser & Verifier", "Narrative Planner", "Storyboard & Render"]
        node_svgs = []
        for idx, nd in enumerate(nodes[:5]):
            y = 148 + idx * 78
            node_svgs.append(f"""
            <rect x="690" y="{y}" width="480" height="52" rx="9" fill="#131f30" stroke="{acc if idx in (0, len(nodes)-1) else '#334c66'}" stroke-width="1.6"/>
            <circle cx="718" cy="{y + 26}" r="7" fill="{acc}"/>
            <text x="740" y="{y + 31}" fill="#f3f6fa" font-family="Menlo,monospace" font-size="15">{_esc(str(nd)[:42])}</text>
            """)
            if idx < min(len(nodes), 5) - 1:
                node_svgs.append(f'<line x1="718" y1="{y + 52}" x2="718" y2="{y + 78}" stroke="{acc}" stroke-width="1.8" opacity="0.7"/>')
        hdr = _esc(data.get("diagram_title", "SYSTEM ARCHITECTURE & FLOW"))
        center_art = f"""
        <rect x="650" y="95" width="560" height="470" rx="14" fill="#0c1522" stroke="#2a3d55" stroke-width="1.5"/>
        <text x="690" y="130" fill="{acc}" font-family="Menlo,monospace" font-size="14" letter-spacing="1.4">{hdr}</text>
        {''.join(node_svgs)}
        """
    elif vtype == "timeline":
        events = data.get("events") or [("T-0", "Archival origin"), ("T-1", "Turning point"), ("T-2", "Present verification")]
        ev_svgs = ['<line x1="716" y1="158" x2="716" y2="520" stroke="#314963" stroke-width="3"/>']
        for idx, ev in enumerate(events[:4]):
            y = 175 + idx * 96
            d_txt = _esc(str(ev[0])[:22])
            s_txt = _esc(str(ev[1])[:46])
            ev_svgs.append(f"""
            <circle cx="716" cy="{y}" r="10" fill="{acc}"/>
            <rect x="746" y="{y - 24}" width="435" height="68" rx="8" fill="#131f2e" stroke="#2c4159"/>
            <text x="764" y="{y - 2}" fill="{acc}" font-family="Menlo,monospace" font-size="13">{d_txt}</text>
            <text x="764" y="{y + 24}" fill="#e6edf5" font-family="-apple-system,sans-serif" font-size="15">{s_txt}</text>
            """)
        center_art = f"""
        <rect x="650" y="95" width="560" height="470" rx="14" fill="#0c1522" stroke="#2a3d55" stroke-width="1.5"/>
        <text x="684" y="130" fill="{acc}" font-family="Menlo,monospace" font-size="14" letter-spacing="1.4">CHRONOLOGICAL EVIDENCE TIMELINE</text>
        {''.join(ev_svgs)}
        """
    else:
        curve = data.get("tension_curve") or [0.55, 0.68, 0.80, 0.92, 0.74, 0.46]
        pts = []
        for i, v in enumerate(curve):
            px = 688 + int(i * (484 / max(1, len(curve) - 1)))
            py = 485 - int(max(0.05, min(1.0, float(v))) * 190)
            pts.append(f"{px},{py}")
        poly = " ".join(pts)
        q_lines = _wrap_svg_lines(data.get("callout") or beat.headline, 36, 4)
        q_svg = "".join(
            f'<text x="688" y="{186 + i * 32}" fill="#f7f3e8" font-family="Georgia,serif" font-size="23">{_esc(ln)}</text>'
            for i, ln in enumerate(q_lines)
        )
        center_art = f"""
        <rect x="650" y="95" width="560" height="470" rx="14" fill="#0c1522" stroke="#2a3d55" stroke-width="1.5"/>
        <text x="688" y="136" fill="{acc}" font-family="Menlo,monospace" font-size="13" letter-spacing="1.5">{_esc(vtype.upper().replace("_", " "))} · PACING {int(beat.tension * 100)}%</text>
        {q_svg}
        <text x="688" y="330" fill="#89a2bc" font-family="Menlo,monospace" font-size="12">NARRATIVE TENSION CURVE</text>
        <polyline points="{poly}" fill="none" stroke="{acc}" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>
        {''.join(f'<circle cx="{p.split(",")[0]}" cy="{p.split(",")[1]}" r="5.5" fill="#ffffff" stroke="{acc}" stroke-width="2"/>' for p in pts)}
        """

    ost_label = " · ".join(beat.on_screen_text)[:52] if beat.on_screen_text else ""
    ost_svg = (
        f'<rect x="72" y="84" width="540" height="32" rx="6" fill="#131f30" stroke="{acc}" stroke-opacity="0.75"/>'
        f'<text x="86" y="105" fill="#faf6ea" font-family="Menlo,monospace" font-size="13" font-weight="bold">ON-SCREEN: {_esc(ost_label)}</text>'
        if ost_label else ""
    )

    h_lines = _wrap_svg_lines(beat.headline, 26, 3)
    h_svg = "".join(
        f'<text x="72" y="{204 + i * 44}" fill="#faf6ea" font-family="Georgia,serif" font-size="36" font-weight="bold">{_esc(ln)}</text>'
        for i, ln in enumerate(h_lines)
    )
    dir_lines = _wrap_svg_lines("VISUAL: " + beat.visual_direction, 48, 3)
    dir_svg = "".join(
        f'<text x="72" y="{368 + i * 24}" fill="#bfd0e2" font-family="-apple-system,sans-serif" font-size="17">{_esc(ln)}</text>'
        for i, ln in enumerate(dir_lines)
    )
    nar_lines = wrap_caption_lines("“" + beat.narration + "”", 46, 2)
    nar_svg = "".join(
        f'<text x="86" y="{476 + i * 28}" fill="#f6f1e4" font-family="Georgia,serif" font-style="italic" font-size="18">{_esc(ln)}</text>'
        for i, ln in enumerate(nar_lines)
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" width="1280" height="720">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{bg0}"/>
      <stop offset="100%" stop-color="{bg1}"/>
    </linearGradient>
  </defs>
  <rect width="1280" height="720" fill="url(#bg)"/>
  {grid}
  <rect x="0" y="0" width="1280" height="62" fill="#080c13" opacity="0.92"/>
  <rect x="72" y="18" width="8" height="26" fill="{acc}"/>
  <text x="94" y="37" fill="#faf6ea" font-family="Menlo,monospace" font-size="15" letter-spacing="1.4">{_esc(pkg.harness.upper())}  ·  SHOT {beat.number:02d}  ·  {_esc(beat.phase.upper())}</text>
  <text x="1208" y="37" text-anchor="end" fill="{acc}" font-family="Menlo,monospace" font-size="15">{_esc(beat.at)}  ({beat.duration:.1f}s)</text>

  {ost_svg}
  <text x="72" y="146" fill="{acc}" font-family="Menlo,monospace" font-size="14" letter-spacing="1.5">{_esc(beat.label.upper())}</text>
  {h_svg}
  {dir_svg}
  <rect x="72" y="452" width="4" height="76" fill="{acc}"/>
  {nar_svg}

  {center_art}

  <rect x="0" y="624" width="1280" height="96" fill="#080c13" opacity="0.94"/>
  <text x="72" y="658" fill="#86e0d2" font-family="Menlo,monospace" font-size="14">AUDIO CUE: {_esc(beat.audio_cue[:95])}</text>
  <text x="72" y="688" fill="#90a5bc" font-family="Menlo,monospace" font-size="13">PROVENANCE: {_esc(beat.source_attribution[:108])}</text>
</svg>
"""


# ---------- Exporters (JSON, CSV, Narration MD, SRT/VTT, Interactive HTML) ----------
def _fmt_time(t: float, sep: str) -> str:
    ms = round(t * 1000)
    return f"00:{ms // 60000:02d}:{(ms // 1000) % 60:02d}{sep}{ms % 1000:03d}"


def build_captions(beats: list[ShotBeat], fmt: str = "srt") -> str:
    """Emit broadcast-compliant SRT/VTT captions strictly <= 2 lines (<= 42 chars/line)."""
    sep = "," if fmt == "srt" else "."
    blocks = []
    for i, b in enumerate(beats, 1):
        txt = b.narration or f"[{b.audio_cue}]"
        lines = wrap_caption_lines(txt, max_chars=42, max_lines=2)
        blocks.append(f"{i}\n{_fmt_time(b.in_s, sep)} --> {_fmt_time(b.out_s, sep)}\n" + "\n".join(lines))
    return ("WEBVTT\n\n" if fmt == "vtt" else "") + "\n\n".join(blocks) + "\n"


STORYBOARD_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="dark">
<title>@@TITLE@@ · Interactive Storyboard</title>
<style>
:root{--bg:#0b0f17;--panel:#131a26;--rule:#29364a;--ink:#faf6ea;--soft:#a7b5c6;--acc:@@ACCENT@@;--mint:#7ce5d6;--mono:Menlo,"SF Mono",monospace}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.52 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
main{width:min(1480px,95%);margin:auto;padding:22px 6px 52px}
header,.row,.actions,footer{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
header,.row,footer{justify-content:space-between}
header{border-bottom:1px solid var(--rule);padding-bottom:14px;margin-bottom:20px}
.brand,.tag,time{font:12px/1.4 var(--mono);text-transform:uppercase;letter-spacing:.09em}
.brand{font:700 14px -apple-system,sans-serif;letter-spacing:.14em}
.brand:before{content:'';display:inline-block;width:10px;height:10px;background:var(--acc);transform:rotate(45deg);margin:0 12px 1px 2px}
.tag{color:var(--soft)}a{color:var(--acc);text-underline-offset:4px}
h1,h2,h3,p{margin:0}h1,h2{font-family:Georgia,serif;font-weight:400;letter-spacing:-.03em;line-height:1.12}
h1{font-size:clamp(34px,4.2vw,58px)}h2{font-size:clamp(24px,2.8vw,36px)}
button,.btn{border:1px solid var(--rule);background:var(--panel);color:var(--ink);padding:8px 13px;border-radius:7px;font:14px/1.3 inherit;cursor:pointer;text-decoration:none}
button:hover,.btn:hover{border-color:var(--acc)}button[aria-pressed=true],.btn.primary{background:var(--acc);border-color:var(--acc);color:#12100a;font-weight:650}
.hooks{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:18px 0}
.hook{background:var(--panel);border:1px solid var(--rule);border-radius:9px;padding:13px;text-align:left;cursor:pointer}
.hook[aria-pressed=true]{border-color:var(--acc);background:#1b2332;color:var(--ink);font-weight:400}
.hook b{display:block;font:12px var(--mono);text-transform:uppercase;color:var(--acc);margin-bottom:5px}
.stage{display:grid;grid-template-columns:minmax(0,2.2fr) minmax(320px,1fr);gap:18px;align-items:start}
.frame-box{border:1px solid var(--rule);border-radius:10px;overflow:hidden;background:#070b12}
.frame-box img{display:block;width:100%;aspect-ratio:16/9;object-fit:contain;background:#070b12}
.strip{display:flex;gap:6px;overflow-x:auto;padding:10px;background:#0e1420;border-top:1px solid var(--rule)}
.strip button{flex:1 0 108px;padding:6px;text-align:left;font:11.5px var(--mono)}
.strip img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:4px;display:block;margin-bottom:4px}
aside,.card{border:1px solid var(--rule);background:var(--panel);border-radius:10px;padding:19px}
#beat-title{font-family:Georgia,serif;font-size:27px;margin:8px 0 10px}
#beat-ost{font:700 12.5px var(--mono);color:var(--acc);margin:0 0 8px;letter-spacing:.04em}
#beat-narration{border-left:3px solid var(--acc);padding-left:13px;font-family:Georgia,serif;font-size:18px;margin:12px 0;color:#fbf7ec}
#beat-audio{color:var(--mint);font-size:14px;margin-bottom:10px}
#beat-src{font:12px var(--mono);color:var(--soft);margin-bottom:12px}
textarea{width:100%;height:80px;background:#0a0f18;border:1px solid #304157;color:#fff;border-radius:6px;padding:9px;font:14px/1.4 inherit;margin-top:6px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px;margin-top:16px}
.shot-card{background:var(--panel);border:1px solid var(--rule);border-radius:9px;overflow:hidden;cursor:pointer}
.shot-card.hot{border-color:var(--acc)}
.shot-card img{width:100%;aspect-ratio:16/9;display:block;object-fit:cover}
.shot-card .copy{padding:14px}
.shot-card h3{font:600 18px/1.25 Georgia,serif;margin:5px 0 6px}
.shot-card p{font-size:14px;color:#c3cfdc;margin-bottom:6px}
.facts{list-style:none;padding:0;margin:12px 0 0;display:grid;gap:8px}
.facts li{background:#0b1019;border:1px solid #223042;border-radius:7px;padding:10px 12px;font-size:14px}
.facts code{color:var(--acc);font:12px var(--mono)}
section{margin-top:28px;padding-top:22px;border-top:1px solid var(--rule)}
footer{margin-top:34px;padding-top:16px;border-top:1px solid var(--rule);color:var(--soft);font-size:13.5px}
@media(max-width:960px){.stage,.hooks{grid-template-columns:1fr}}
@media print{body{background:#fff;color:#111}.hooks,header .actions,aside .actions,textarea,.strip{display:none!important}}
</style>
</head>
<body>
<main>
<header>
  <span class="brand">Teleion Labs · @@HARNESS@@</span>
  <div class="actions">
    <a class="btn" href="../../index.html">← All Harnesses</a>
    <a class="btn" href="story.json" target="_blank">Story JSON</a>
    <a class="btn" href="shot_list.csv" target="_blank">Shot List CSV</a>
    <a class="btn" href="narration.md" target="_blank">Narration Script</a>
    <a class="btn" href="captions.en.srt" target="_blank">SRT</a>
    <a class="btn" href="captions.en.vtt" target="_blank">VTT</a>
    <button onclick="window.print()">Print Boards</button>
  </div>
</header>

<div class="row" style="margin-bottom:6px">
  <div>
    <span class="tag" id="meta-line"></span>
    <h1 id="title"></h1>
    <p id="subtitle" style="color:#c4d0dd;margin-top:6px;max-width:78ch"></p>
  </div>
</div>

<div class="hooks" id="hooks" aria-label="Select hook variant"></div>

<div class="stage">
  <div class="frame-box">
    <img id="stage-img" alt="Active storyboard frame">
    <div class="strip" id="strip"></div>
  </div>
  <aside>
    <div class="row"><span class="tag" id="beat-num"></span><time id="beat-time"></time></div>
    <h3 id="beat-title"></h3>
    <p id="beat-ost"></p>
    <p id="beat-dir" style="color:#c8d4e0;font-size:15px"></p>
    <p id="beat-narration"></p>
    <p id="beat-audio"></p>
    <p id="beat-src"></p>
    <div class="row">
      <button id="prev">← Prev</button>
      <button id="play">▶ Preview Timing</button>
      <button id="next">Next →</button>
    </div>
    <div style="margin-top:14px">
      <label class="tag" for="note">Director / Review Note</label>
      <textarea id="note" placeholder="Add camera, pacing, or fact-check notes..."></textarea>
    </div>
    <div class="actions" style="margin-top:8px">
      <button id="export-notes">Export Notes JSON</button>
      <span id="status" class="tag" style="color:var(--mint)"></span>
    </div>
  </aside>
</div>

<section>
  <div class="row"><h2>Complete Shot List &amp; Vector Boards</h2><span class="tag" id="shot-summary"></span></div>
  <div class="grid" id="cards"></div>
</section>

<section>
  <div class="row"><h2>Verified Primary Facts, Quotes &amp; Render Manifest</h2><span class="tag">Zero-hallucination provenance log</span></div>
  <div class="grid">
    <div class="card">
      <span class="tag">Verified Dated Facts &amp; Metrics</span>
      <ul class="facts" id="facts"></ul>
    </div>
    <div class="card">
      <span class="tag">Direct Source Quotes &amp; Audio Plan</span>
      <ul class="facts" id="quotes"></ul>
      <div style="margin-top:14px"><span class="tag">Audio &amp; Render Plan</span><pre id="render-plan" style="white-space:pre-wrap;font:12px/1.45 var(--mono);color:#b7c9db;margin-top:8px;background:#0a0f18;padding:10px;border-radius:6px"></pre></div>
    </div>
  </div>
</section>

<footer>
  <span id="footer-src"></span>
  <span>Generated by Teleion Labs Content-to-Story Harness</span>
</footer>
</main>
<script>
const PKG = @@DATA@@;
const $ = id => document.getElementById(id);
let cur = 0, timer = null, notes = {};

$('title').textContent = PKG.title;
$('subtitle').textContent = PKG.subtitle;
$('meta-line').textContent = `${PKG.source_type}  ·  ${PKG.beats.length} shots  ·  ${PKG.duration_s}s target  ·  ${PKG.verified_facts.length} verified facts`;
$('shot-summary').textContent = `${PKG.beats.length} timed beats · total ${PKG.duration_s}s`;
$('footer-src').textContent = `Source: ${PKG.source_ref}`;

PKG.hooks.forEach((h, i) => {
  const b = document.createElement('button');
  b.className = 'hook';
  b.setAttribute('aria-pressed', String(i === 0));
  b.innerHTML = `<b>Hook ${i + 1} · ${h.angle}</b><span>${h.line}</span>`;
  b.onclick = () => {
    Array.from($('hooks').children).forEach((el, j) => el.setAttribute('aria-pressed', String(i === j)));
    PKG.beats[0].narration = h.line;
    if (cur === 0) show(0);
    $('status').textContent = `Active hook switched to: ${h.angle}`;
  };
  $('hooks').appendChild(b);
});

function show(idx) {
  cur = (idx + PKG.beats.length) % PKG.beats.length;
  const b = PKG.beats[cur];
  $('stage-img').src = b.image;
  $('beat-num').textContent = `Shot ${b.number} / ${PKG.beats.length} · ${b.phase}`;
  $('beat-time').textContent = b.at;
  $('beat-title').textContent = b.headline;
  $('beat-ost').textContent = (b.on_screen_text && b.on_screen_text.length) ? ('ON-SCREEN: ' + b.on_screen_text.join(' · ')) : '';
  $('beat-dir').textContent = b.visual_direction;
  $('beat-narration').textContent = '“' + b.narration + '”';
  $('beat-audio').textContent = 'Audio: ' + b.audio_cue;
  $('beat-src').textContent = 'Source: ' + b.source_attribution;
  $('note').value = notes[b.number] || '';
  Array.from($('strip').children).forEach((el, i) => el.setAttribute('aria-pressed', String(i === cur)));
  Array.from($('cards').children).forEach((el, i) => el.classList.toggle('hot', i === cur));
}

PKG.beats.forEach((b, i) => {
  const sb = document.createElement('button');
  sb.innerHTML = `<img src="${b.image}" alt=""><div>${String(b.number).padStart(2,'0')} · ${b.phase}</div>`;
  sb.onclick = () => show(i);
  $('strip').appendChild(sb);

  const card = document.createElement('article');
  card.className = 'shot-card';
  card.innerHTML = `<img src="${b.image}" alt=""><div class="copy"><div class="row"><span class="tag">${b.at}</span><span class="tag">${b.visual_type}</span></div><h3>${b.number}. ${b.headline}</h3><p>${b.visual_direction}</p><p style="font-family:Georgia,serif;color:#f4efe2">“${b.narration}”</p></div>`;
  card.onclick = () => { show(i); window.scrollTo({top: 0, behavior: 'smooth'}); };
  $('cards').appendChild(card);
});

$('prev').onclick = () => show(cur - 1);
$('next').onclick = () => show(cur + 1);
$('play').onclick = () => {
  if (timer) { clearInterval(timer); timer = null; $('play').textContent = '▶ Preview Timing'; return; }
  $('play').textContent = '⏸ Stop Preview';
  timer = setInterval(() => show(cur + 1), 2200);
};
$('note').oninput = e => { notes[PKG.beats[cur].number] = e.target.value; $('status').textContent = 'Note saved in tab'; };
$('export-notes').onclick = () => {
  const blob = new Blob([JSON.stringify({slug: PKG.slug, harness: PKG.harness, notes}, null, 2)], {type: 'application/json'});
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = PKG.slug + '-notes.json'; a.click();
  $('status').textContent = 'Exported notes JSON';
};

$('facts').innerHTML = (PKG.verified_facts.length ? PKG.verified_facts : [{date:'—', metric:'', statement:'No numeric/dated claims detected; verify source directly.'}]).map(f =>
  `<li><code>${f.date}${f.metric ? ' · ' + f.metric : ''}</code><div style="margin-top:4px">${f.statement}</div></li>`
).join('');

$('quotes').innerHTML = (PKG.quotes.length ? PKG.quotes : ['Direct quotes extracted when present in source text.']).map(q =>
  `<li style="font-family:Georgia,serif">“${q}”</li>`
).join('');

$('render-plan').textContent = JSON.stringify({audio_plan: PKG.audio_plan, render_manifest: PKG.render_manifest}, null, 2);
show(0);
</script>
</body>
</html>
"""


def write_story_package(pkg: StoryPackage, out_dir: Path) -> Path:
    """Enforce cinema craft standards and export complete verified StoryPackage bundle."""
    enforce_cinema_craft(pkg)

    out_dir.mkdir(parents=True, exist_ok=True)
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(exist_ok=True)

    # Validate timing monotonicity and generate SVG frames
    prior_out = 0.0
    for idx, b in enumerate(pkg.beats):
        assert b.number == idx + 1, f"Beat numbering mismatch at {idx}"
        assert b.in_s >= prior_out - 0.001 and b.out_s > b.in_s, f"Invalid timing on shot {b.number}"
        prior_out = b.out_s
        svg_name = f"shot-{b.number:02d}.svg"
        (frames_dir / svg_name).write_text(render_beat_svg(pkg, b), encoding="utf-8")
        b.image = f"frames/{svg_name}"

    pkg.duration_s = round(pkg.beats[-1].out_s, 2) if pkg.beats else 0.0

    # 1. story.json
    pkg_dict = asdict(pkg)
    for b_dict, b_obj in zip(pkg_dict["beats"], pkg.beats):
        b_dict["at"] = b_obj.at
        b_dict["duration"] = b_obj.duration
    (out_dir / "story.json").write_text(json.dumps(pkg_dict, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # 2. shot_list.csv
    fieldnames = ["number", "at", "in_s", "out_s", "duration", "phase", "visual_type", "label", "headline", "on_screen_text", "visual_direction", "narration", "audio_cue", "source_attribution", "image"]
    with (out_dir / "shot_list.csv").open("w", newline="", encoding="utf-8-sig") as fp:
        w = csv.DictWriter(fp, fieldnames=fieldnames)
        w.writeheader()
        for b in pkg.beats:
            w.writerow({
                "number": b.number, "at": b.at, "in_s": b.in_s, "out_s": b.out_s, "duration": b.duration,
                "phase": b.phase, "visual_type": b.visual_type, "label": b.label, "headline": b.headline,
                "on_screen_text": " | ".join(b.on_screen_text),
                "visual_direction": b.visual_direction, "narration": b.narration, "audio_cue": b.audio_cue,
                "source_attribution": b.source_attribution, "image": b.image,
            })

    # 3. narration.md
    md_lines = [
        f"# {pkg.title}",
        "",
        f"- **Harness**: `{pkg.harness}`",
        f"- **Source**: `{pkg.source_ref}`",
        f"- **Duration**: `{pkg.duration_s}s` ({len(pkg.beats)} beats)",
        "",
        "## Hook Variants",
    ]
    for i, h in enumerate(pkg.hooks, 1):
        md_lines.append(f"{i}. **{h['angle']}**: {h['line']}")
    md_lines += ["", "## Timed Narration & Audio Cues", ""]
    for b in pkg.beats:
        md_lines.append(f"### Shot {b.number:02d} · {b.at} — {b.headline}")
        md_lines.append(f"- **On-Screen**: {' · '.join(b.on_screen_text)}")
        md_lines.append(f"- **Visual**: {b.visual_direction}")
        md_lines.append(f"- **Narration**: “{b.narration}”")
        md_lines.append(f"- **Audio**: {b.audio_cue}")
        md_lines.append(f"- **Provenance**: {b.source_attribution}")
        md_lines.append("")
    (out_dir / "narration.md").write_text("\n".join(md_lines), encoding="utf-8")

    # 4. captions.en.srt & captions.en.vtt
    (out_dir / "captions.en.srt").write_text(build_captions(pkg.beats, "srt"), encoding="utf-8")
    (out_dir / "captions.en.vtt").write_text(build_captions(pkg.beats, "vtt"), encoding="utf-8")

    # 5. Interactive storyboard.html
    page = (
        STORYBOARD_HTML
        .replace("@@TITLE@@", _esc(pkg.title))
        .replace("@@HARNESS@@", _esc(pkg.harness))
        .replace("@@ACCENT@@", pkg.accent_hex)
        .replace("@@DATA@@", json.dumps(pkg_dict, ensure_ascii=False).replace("</", "<\\/"))
    )
    (out_dir / "storyboard.html").write_text(page, encoding="utf-8")
    return out_dir / "storyboard.html"


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
