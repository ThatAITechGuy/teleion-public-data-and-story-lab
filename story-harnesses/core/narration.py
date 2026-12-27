"""Timed narration scripts, WPM cadence calibration, and SRT/VTT captions."""

from __future__ import annotations

import re
from typing import List, Tuple

from .schema import StoryPackage


def estimate_spoken_seconds(text: str, wpm: float = 145.0, pad_s: float = 1.0) -> float:
    words = len(re.findall(r"\S+", text.strip()))
    if words == 0:
        return round(max(2.5, pad_s), 1)
    return round(max(3.0, (words / wpm) * 60.0 + pad_s), 1)


def format_tc(seconds: float) -> str:
    mins = int(seconds // 60)
    rem = seconds - mins * 60
    return f"{mins:02d}:{rem:04.1f}"


def format_srt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    h = ms_total // 3_600_000
    m = (ms_total % 3_600_000) // 60_000
    s = (ms_total % 60_000) // 1000
    ms = ms_total % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def format_vtt_time(seconds: float) -> str:
    return format_srt_time(seconds).replace(",", ".")


def _wrap_caption(text: str, max_chars: int = 44) -> str:
    words = text.split()
    lines: List[str] = []
    cur: List[str] = []
    for w in words:
        cand = " ".join(cur + [w])
        if cur and len(cand) > max_chars:
            lines.append(" ".join(cur))
            cur = [w]
        else:
            cur.append(w)
    if cur:
        lines.append(" ".join(cur))
    if len(lines) <= 2:
        return "\n".join(lines)
    # Collapse to 2 balanced lines if long
    mid = len(words) // 2
    return " ".join(words[:mid]) + "\n" + " ".join(words[mid:])


def _split_caption_chunks(text: str, in_s: float, out_s: float) -> List[Tuple[float, float, str]]:
    """Split a shot's narration into cleanly timed subtitle cues without overlap."""
    clean = re.sub(r"\s+", " ", text).strip()
    if not clean:
        return []
    start = in_s + 0.2
    end = max(start + 0.8, out_s - 0.15)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean) if s.strip()]
    if not sentences:
        return [(start, end, _wrap_caption(clean))]

    # Merge tiny fragments so cues read naturally
    merged: List[str] = []
    for s in sentences:
        if merged and len(merged[-1]) + len(s) < 76:
            merged[-1] = f"{merged[-1]} {s}"
        else:
            merged.append(s)

    total_chars = sum(max(1, len(m)) for m in merged)
    span = end - start
    cues: List[Tuple[float, float, str]] = []
    cursor = start
    for idx, chunk in enumerate(merged):
        frac = max(1, len(chunk)) / total_chars
        seg_end = end if idx == len(merged) - 1 else min(end - 0.1, cursor + span * frac)
        if seg_end > cursor + 0.15:
            cues.append((cursor, seg_end, _wrap_caption(chunk)))
            cursor = seg_end + 0.05
    return cues


def build_srt(package: StoryPackage) -> str:
    cues: List[Tuple[float, float, str]] = []
    prior_end = 0.0
    for shot in package.shots:
        for a, b, txt in _split_caption_chunks(shot.narration, shot.in_s, shot.out_s):
            a = max(a, prior_end + 0.02)
            if b <= a + 0.1:
                continue
            cues.append((a, b, txt))
            prior_end = b

    blocks: List[str] = []
    for i, (a, b, txt) in enumerate(cues, 1):
        blocks.append(f"{i}\n{format_srt_time(a)} --> {format_srt_time(b)}\n{txt}\n")
    return "\n".join(blocks)


def build_vtt(package: StoryPackage) -> str:
    cues: List[Tuple[float, float, str]] = []
    prior_end = 0.0
    for shot in package.shots:
        for a, b, txt in _split_caption_chunks(shot.narration, shot.in_s, shot.out_s):
            a = max(a, prior_end + 0.02)
            if b <= a + 0.1:
                continue
            cues.append((a, b, txt))
            prior_end = b

    lines = ["WEBVTT", ""]
    for i, (a, b, txt) in enumerate(cues, 1):
        lines.append(f"{i}")
        lines.append(f"{format_vtt_time(a)} --> {format_vtt_time(b)}")
        lines.append(txt)
        lines.append("")
    return "\n".join(lines)


def build_narration_markdown(package: StoryPackage) -> str:
    out: List[str] = [
        f"# Narration & Audio Cue Script — {package.title}",
        "",
        f"- **Harness:** `{package.harness}`",
        f"- **Runtime:** `{package.total_duration_s:.1f}s` ({len(package.shots)} shots)",
        f"- **Source:** {package.source_title}",
        f"- **Provenance SHA-256:** `{package.provenance.source_sha256[:16]}...` ({package.provenance.verified_claim_count}/{package.provenance.total_claim_count} claims verified)",
        "",
        "## Hook Variants (Choose Opening Lead)",
        "",
    ]
    for h in package.hooks:
        out.append(f"### {h.variant_id} · `{h.strategy}` — {h.title} ({h.duration_s:.1f}s)")
        out.append(f"- **Visual Opener:** {h.visual_opener}")
        out.append(f"- **Spoken:** \"{h.spoken_line}\"")
        if h.claim_ids:
            out.append(f"- **Claims:** {', '.join(h.claim_ids)}")
        out.append("")

    out.extend(["## Shot-by-Shot Script & Cues", ""])
    for s in package.shots:
        out.append(f"### Shot {s.shot_number:02d} — {s.label} (`{format_tc(s.in_s)} – {format_tc(s.out_s)}`, {s.duration_s:.1f}s)")
        out.append(f"- **Camera / Visual:** `{s.camera_move}` · {s.visual_treatment}")
        out.append(f"- **Action:** {s.action}")
        if s.lower_third:
            lt = s.lower_third
            out.append(
                f"- **[LOWER THIRD]** `{lt.line1}` — *{lt.line2}*"
                + (f" ({lt.date_label})" if lt.date_label else "")
                + (f" · Credit: {lt.source_credit}" if lt.source_credit else "")
            )
        if s.sound_cues:
            for cue in s.sound_cues:
                out.append(f"- **[AUDIO]** {cue}")
        if s.narration:
            out.append(f"> {s.narration}")
        else:
            out.append("> *(Visual hold / no narration)*")
        if s.claim_ids:
            out.append(f"- **Grounded Claims:** `{', '.join(s.claim_ids)}`")
        out.append("")

    if package.audio_map:
        out.extend(["## Master Audio & Ambience Map", "", "| Time | Duration | Type | Level | Cue |", "| --- | --- | --- | --- | --- |"])
        for a in package.audio_map:
            out.append(
                f"| `{format_tc(a.timestamp_s)}` | {a.duration_s:.1f}s | `{a.cue_type}` | {a.level_db:+.0f} dB | {a.description} |"
            )
        out.append("")

    return "\n".join(out)
