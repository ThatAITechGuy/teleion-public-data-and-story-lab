"""Storyboard shot timing, beat-sheet layout, and medium-specific SVG frame plates."""

from __future__ import annotations

import html
import textwrap
from typing import Dict, List

from .narration import estimate_spoken_seconds, format_tc
from .schema import Shot, StoryPackage

_PALETTES: Dict[str, Dict[str, str]] = {
    "article-to-story": {
        "bg1": "#0c1420",
        "bg2": "#16263a",
        "accent": "#ffbe73",
        "accent2": "#74e1d4",
        "panel": "#111c2b",
        "ink": "#f7f3e8",
        "muted": "#9cb0c9",
        "tag": "DATA DOCUMENTARY",
    },
    "book-chapter-to-story": {
        "bg1": "#141019",
        "bg2": "#281d33",
        "accent": "#f3b06b",
        "accent2": "#c9a6ff",
        "panel": "#1c1524",
        "ink": "#fbf5ea",
        "muted": "#b8acc8",
        "tag": "LITERARY ADAPTATION",
    },
    "newspaper-to-story": {
        "bg1": "#1b1814",
        "bg2": "#2c251d",
        "accent": "#e76f51",
        "accent2": "#e9c46a",
        "panel": "#ede3cf",
        "ink": "#1f1a14",
        "muted": "#5c5042",
        "tag": "ARCHIVAL BROADSHEET",
    },
    "github-project-to-story": {
        "bg1": "#0b1017",
        "bg2": "#131d2b",
        "accent": "#7ce8c8",
        "accent2": "#ffbc6b",
        "panel": "#101824",
        "ink": "#eef5fb",
        "muted": "#8fa5bd",
        "tag": "TECHNICAL EXPLAINER",
    },
}


def allocate_shot_timings(shots: List[Shot], wpm: float = 145.0) -> float:
    """Assign continuous non-overlapping in_s / out_s / duration_s across shots."""
    cursor = 0.0
    for idx, shot in enumerate(shots, 1):
        shot.shot_number = idx
        dur = shot.duration_s if shot.duration_s > 0 else estimate_spoken_seconds(shot.narration, wpm=wpm)
        dur = round(max(3.2, min(14.0, dur)), 1)
        shot.in_s = round(cursor, 1)
        shot.duration_s = dur
        shot.out_s = round(cursor + dur, 1)
        cursor = shot.out_s
    return round(cursor, 1)


def _esc(s: str) -> str:
    return html.escape(s, quote=True)


def _svg_lines(text: str, x: int, y: int, width_chars: int, line_h: int, max_lines: int, fill: str, size: int, family: str, weight: str = "400") -> str:
    lines = textwrap.wrap(text.strip(), width=width_chars)[:max_lines]
    parts = []
    for i, ln in enumerate(lines):
        if i == max_lines - 1 and len(text.strip()) > width_chars * max_lines:
            ln = ln.rstrip(". ,;:") + "..."
        parts.append(
            f'<text x="{x}" y="{y + i * line_h}" fill="{fill}" font-size="{size}" '
            f'font-family="{family}" font-weight="{weight}">{_esc(ln)}</text>'
        )
    return "\n  ".join(parts)


def render_shot_svg(shot: Shot, package: StoryPackage, width: int = 960, height: int = 540) -> str:
    """Render a deterministic 16:9 vector storyboard frame plate styled to the source medium."""
    pal = _PALETTES.get(package.harness, _PALETTES["article-to-story"])
    is_paper = package.harness == "newspaper-to-story"
    tc = f"{format_tc(shot.in_s)} – {format_tc(shot.out_s)}"

    # Medium-specific centerpiece graphic
    centerpiece = ""
    if is_paper:
        # Archival broadsheet columns + red Ken Burns zoom box
        zb = shot.metadata.get("zoom_box", {"x": 0.14, "y": 0.22, "w": 0.56, "h": 0.42})
        zx = int(70 + zb.get("x", 0.14) * 820)
        zy = int(68 + zb.get("y", 0.22) * 330)
        zw = int(zb.get("w", 0.56) * 820)
        zh = int(zb.get("h", 0.42) * 330)
        col_lines = []
        for col in range(3):
            cx = 92 + col * 265
            for r in range(11):
                w = 220 if r % 4 != 3 else 155
                col_lines.append(
                    f'<rect x="{cx}" y="{148 + r * 20}" width="{w}" height="6" rx="1" fill="#8b7d68" opacity="0.45"/>'
                )
        masthead = _esc(shot.metadata.get("masthead", package.source_title)[:54])
        headline = _esc(shot.metadata.get("headline", shot.label)[:58])
        centerpiece = f"""
  <rect x="64" y="64" width="832" height="340" rx="4" fill="#ece2ce" stroke="#b9aa90" stroke-width="2"/>
  <line x1="86" y1="106" x2="874" y2="106" stroke="#3c3328" stroke-width="2.5"/>
  <line x1="86" y1="112" x2="874" y2="112" stroke="#3c3328" stroke-width="1"/>
  <text x="480" y="96" text-anchor="middle" fill="#1e1812" font-size="22" font-family="Georgia,serif" font-weight="700" letter-spacing="2">{masthead}</text>
  <text x="92" y="135" fill="#2a2118" font-size="16" font-family="Georgia,serif" font-weight="700">{headline}</text>
  {''.join(col_lines)}
  <rect x="{zx}" y="{zy}" width="{zw}" height="{zh}" fill="rgba(231,111,81,0.14)" stroke="#d94e34" stroke-width="3" stroke-dasharray="10,6"/>
  <rect x="{zx}" y="{max(68, zy - 22)}" width="150" height="20" rx="3" fill="#d94e34"/>
  <text x="{zx + 8}" y="{max(82, zy - 8)}" fill="#fff8ef" font-size="11" font-family="Menlo,monospace" font-weight="700">KEN BURNS ZOOM</text>
"""
    elif package.harness == "github-project-to-story":
        # Dark terminal / code + benchmark bars
        snippet = shot.metadata.get("code_callout") or shot.action
        bars = []
        metrics = shot.metadata.get("metric_bars", [("Deterministic", 1.0), ("Coverage", 0.86), ("Compression", 0.72)])
        for idx, (lbl, val) in enumerate(metrics[:3]):
            by = 236 + idx * 42
            bw = max(40, int(310 * min(1.0, max(0.08, float(val)))))
            bars.append(
                f'<text x="546" y="{by - 6}" fill="#9cb3ca" font-size="12" font-family="Menlo,monospace">{_esc(str(lbl))}</text>'
                f'<rect x="546" y="{by}" width="320" height="14" rx="4" fill="#1c2a3c"/>'
                f'<rect x="546" y="{by}" width="{bw}" height="14" rx="4" fill="{pal["accent"] if idx % 2 == 0 else pal["accent2"]}"/>'
            )
        centerpiece = f"""
  <rect x="64" y="76" width="445" height="304" rx="10" fill="#0d1520" stroke="#283a52" stroke-width="1.5"/>
  <circle cx="88" cy="98" r="5" fill="#ff6b6b"/><circle cx="106" cy="98" r="5" fill="#ffd166"/><circle cx="124" cy="98" r="5" fill="#7ce8c8"/>
  <text x="144" y="102" fill="#7b93ad" font-size="12" font-family="Menlo,monospace">{_esc(shot.metadata.get("file_focus", "architecture // telemetry"))}</text>
  <line x1="64" y1="116" x2="509" y2="116" stroke="#223246"/>
  {_svg_lines(snippet, 84, 148, 42, 23, 8, "#d7e8f7", 14, "Menlo,monospace")}
  <rect x="526" y="76" width="370" height="304" rx="10" fill="#111b29" stroke="#283a52" stroke-width="1.5"/>
  <text x="546" y="108" fill="{pal['accent2']}" font-size="12" font-family="Menlo,monospace" letter-spacing="1.5">ARCHITECTURE / PROOF</text>
  {_svg_lines(shot.visual_treatment, 546, 136, 36, 20, 4, "#eef5fb", 14, "-apple-system,sans-serif")}
  {''.join(bars)}
"""
    elif package.harness == "book-chapter-to-story":
        # Widescreen literary cinema frame with tension arc bar & mood tags
        tension = float(shot.metadata.get("tension", 0.5))
        t_width = int(280 * max(0.05, min(1.0, tension)))
        mood = _esc(shot.metadata.get("mood", "Atmospheric"))
        chars = ", ".join(shot.metadata.get("characters", [])[:3]) or "Narrator"
        centerpiece = f"""
  <rect x="64" y="76" width="832" height="304" rx="10" fill="url(#cardGrad)" stroke="#49385d" stroke-width="1.5"/>
  <line x1="64" y1="114" x2="896" y2="114" stroke="#3c2c4d"/>
  <text x="88" y="100" fill="{pal['accent2']}" font-size="12" font-family="Menlo,monospace" letter-spacing="1.5">CAST: {_esc(chars.upper())} · MOOD: {mood.upper()}</text>
  {_svg_lines(shot.action, 88, 156, 62, 28, 4, "#fbf5ea", 20, "Georgia,serif")}
  <text x="88" y="294" fill="#c7b8d8" font-size="13" font-family="Menlo,monospace">VISUAL METAPHOR / CAMERA</text>
  {_svg_lines(shot.visual_treatment, 88, 318, 72, 20, 2, "#f3b06b", 14, "-apple-system,sans-serif")}
  <text x="596" y="346" fill="#c7b8d8" font-size="11" font-family="Menlo,monospace">TENSION {int(tension * 100)}%</text>
  <rect x="596" y="354" width="280" height="8" rx="4" fill="#2e213d"/>
  <rect x="596" y="354" width="{t_width}" height="8" rx="4" fill="#f3b06b"/>
"""
    else:
        # Article-to-story data documentary frame with elevation/data visual + callout metric
        stat = _esc(str(shot.metadata.get("headline_metric", f"SHOT {shot.shot_number:02d}")))
        centerpiece = f"""
  <rect x="64" y="76" width="530" height="304" rx="10" fill="#101b29" stroke="#293d54" stroke-width="1.5"/>
  <path d="M 84 316 Q 180 220 270 260 T 450 185 T 572 240 L 572 356 L 84 356 Z" fill="{pal['accent2']}" opacity="0.16"/>
  <path d="M 84 316 Q 180 220 270 260 T 450 185 T 572 240" fill="none" stroke="{pal['accent2']}" stroke-width="3"/>
  <text x="88" y="110" fill="{pal['accent']}" font-size="12" font-family="Menlo,monospace" letter-spacing="1.5">{_esc(shot.camera_move.upper())}</text>
  {_svg_lines(shot.action, 88, 146, 46, 25, 4, "#f7f3e8", 18, "Georgia,serif")}
  {_svg_lines(shot.visual_treatment, 88, 286, 54, 19, 3, "#9cb0c9", 13, "-apple-system,sans-serif")}
  <rect x="614" y="76" width="282" height="304" rx="10" fill="#142334" stroke="#2d445f" stroke-width="1.5"/>
  <text x="636" y="114" fill="{pal['accent2']}" font-size="12" font-family="Menlo,monospace" letter-spacing="1.5">VERIFIED ANCHOR</text>
  <text x="636" y="172" fill="{pal['accent']}" font-size="34" font-family="Georgia,serif" font-weight="700">{stat[:18]}</text>
  {_svg_lines(shot.narration or shot.label, 636, 212, 26, 22, 6, "#e6eef7", 15, "Georgia,serif")}
"""

    # Broadcast Lower-Third bar at bottom of frame
    lt_svg = ""
    if shot.lower_third:
        lt = shot.lower_third
        lt_date = f" · {lt.date_label}" if lt.date_label else ""
        lt_svg = f"""
  <rect x="64" y="406" width="832" height="82" rx="6" fill="rgba(8,12,18,0.92)" stroke="{pal['accent']}" stroke-width="1.5"/>
  <rect x="64" y="406" width="7" height="82" rx="2" fill="{pal['accent']}"/>
  <text x="88" y="436" fill="#fcf7eb" font-size="20" font-family="Georgia,serif" font-weight="700">{_esc(lt.line1[:68])}</text>
  <text x="88" y="460" fill="#c7d2e0" font-size="14" font-family="-apple-system,sans-serif">{_esc((lt.line2 + lt_date)[:90])}</text>
  <text x="878" y="476" text-anchor="end" fill="{pal['accent2']}" font-size="11" font-family="Menlo,monospace">{_esc(lt.source_credit[:52])}</text>
"""
    else:
        lt_svg = f"""
  <rect x="64" y="416" width="832" height="68" rx="6" fill="rgba(8,12,18,0.86)" stroke="#2c3a4c" stroke-width="1"/>
  {_svg_lines('“' + shot.narration + '”' if shot.narration else shot.action, 84, 444, 86, 20, 2, "#f7f3e8", 15, "Georgia,serif")}
"""

    claims_badge = ", ".join(shot.claim_ids[:4]) if shot.claim_ids else "VISUAL"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">
  <defs>
    <linearGradient id="bgGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{pal['bg1']}"/>
      <stop offset="100%" stop-color="{pal['bg2']}"/>
    </linearGradient>
    <linearGradient id="cardGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#22172d"/>
      <stop offset="100%" stop-color="#130d19"/>
    </linearGradient>
  </defs>
  <rect width="{width}" height="{height}" fill="url(#bgGrad)"/>
  <g opacity="0.16" stroke="#8aa3be" stroke-width="0.6">
    <line x1="0" y1="180" x2="960" y2="180"/><line x1="0" y1="360" x2="960" y2="360"/>
    <line x1="320" y1="0" x2="320" y2="540"/><line x1="640" y1="0" x2="640" y2="540"/>
  </g>
  <text x="64" y="42" fill="{pal['accent']}" font-size="13" font-family="Menlo,monospace" font-weight="700" letter-spacing="1.6">{pal['tag']} · SHOT {shot.shot_number:02d} · {_esc(shot.label.upper())}</text>
  <text x="896" y="42" text-anchor="end" fill="#c7d2e0" font-size="13" font-family="Menlo,monospace">{_esc(tc)} · [{_esc(claims_badge)}]</text>
  {centerpiece}
  {lt_svg}
  <text x="64" y="518" fill="#8fa3ba" font-size="11" font-family="Menlo,monospace">{_esc(package.title[:54])} · Camera: {_esc(shot.camera_move)}</text>
  <text x="896" y="518" text-anchor="end" fill="#8fa3ba" font-size="11" font-family="Menlo,monospace">SHA256:{package.provenance.source_sha256[:12]}</text>
</svg>
"""


def build_beat_sheet_markdown(package: StoryPackage) -> str:
    lines = [
        f"# Beat Sheet — {package.title}",
        "",
        f"*{package.subtitle}*",
        "",
        f"**Logline:** {package.logline}",
        "",
        "| Beat | Phase | Title | Target | Tension | Claims | Summary |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for b in package.beats:
        bar = "█" * max(1, int(round(b.tension_score * 5))) + "░" * (5 - max(1, int(round(b.tension_score * 5))))
        lines.append(
            f"| `{b.beat_id}` | `{b.phase}` | **{b.title}** | {b.target_duration_s:.1f}s | `{bar}` {int(b.tension_score * 100)}% | {', '.join(b.claim_ids)} | {b.summary} |"
        )
    lines.append("")
    return "\n".join(lines)
