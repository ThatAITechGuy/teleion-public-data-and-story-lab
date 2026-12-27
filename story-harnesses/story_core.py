#!/usr/bin/env python3
"""Shared extraction, timing, storyboard HTML, CSV shot list, and SRT utilities
for all Teleion source-to-story harnesses.
"""
from __future__ import annotations

import csv
import datetime as dt
import html
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from validate_story import validate_story

MONTH_MAP = {
    "jan": "01", "january": "01",
    "feb": "02", "february": "02",
    "mar": "03", "march": "03",
    "apr": "04", "april": "04",
    "may": "05",
    "jun": "06", "june": "06",
    "jul": "07", "july": "07",
    "aug": "08", "august": "08",
    "sep": "09", "sept": "09", "september": "09",
    "oct": "10", "october": "10",
    "nov": "11", "november": "11",
    "dec": "12", "december": "12",
}

STYLE_META = {
    "3d_map": ("3D Map", "#61c9a8"),
    "usgs_zoom": ("USGS Zoom", "#4ea8de"),
    "satellite": ("Satellite", "#8e9aaf"),
    "photo": ("Ground Photo", "#f4a261"),
    "b_roll": ("B-Roll", "#e76f51"),
    "motion_plate": ("Motion Plate", "#fac585"),
    "terminal_code_plate": ("Code / Terminal", "#90be6d"),
    "diagram_plate": ("Diagram Plate", "#b5838d"),
    "quote_plate": ("Quote Plate", "#e9c46a"),
    "archival_clip": ("Archival Clip", "#c77dff"),
}


def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def slugify(text: str, max_len: int = 44) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    slug = slug[:max_len].strip("-")
    return slug if len(slug) >= 3 else "teleion-story"


def strip_html(raw: str) -> Dict[str, Any]:
    """Extract clean title, meta fields, and content paragraphs from HTML."""
    title_m = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
    title = html.unescape(re.sub(r"\s+", " ", title_m.group(1))).strip() if title_m else ""
    metas: Dict[str, str] = {}
    for m in re.finditer(
        r"""<meta[^>]+(?:name|property)=["']([^"']+)["'][^>]+content=["']([^"']*)["']""",
        raw,
        re.I,
    ):
        metas.setdefault(m.group(1).lower(), html.unescape(m.group(2)).strip())
    for m in re.finditer(
        r"""<meta[^>]+content=["']([^"']*)["'][^>]+(?:name|property)=["']([^"']+)["']""",
        raw,
        re.I,
    ):
        metas.setdefault(m.group(2).lower(), html.unescape(m.group(1)).strip())

    # Remove boilerplate scripts/styles/nav/footer
    body = re.sub(r"<(script|style|noscript|svg|nav|footer)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
    paras = []
    for p in re.findall(r"<p[^>]*>(.*?)</p>", body, re.S | re.I):
        clean = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", p))).strip()
        if len(clean) >= 40 and not clean.lower().startswith(("explore search", "add the following css", "you may also be interested")):
            paras.append(clean)

    # Also grab JSON-LD dates if present
    jsonld_dates: List[str] = []
    for m in re.finditer(r'"(?:datePublished|dateCreated|uploadDate|dateModified)"\s*:\s*"([^"]+)"', raw):
        jsonld_dates.append(m.group(1))

    # Extract image/media URLs
    media_urls = list(dict.fromkeys(
        html.unescape(u).replace(r"\/", "/")
        for u in re.findall(r"""(?:src|href|content)=["'](https://[^"']+\.(?:jpg|jpeg|png|mp4))["']""", raw, re.I)
    ))

    return {
        "title": title,
        "metas": metas,
        "paragraphs": paras,
        "jsonld_dates": jsonld_dates,
        "media_urls": media_urls,
        "plain_text": "\n\n".join(paras),
    }


def extract_iso_dates(text: str) -> List[str]:
    """Find ISO dates, Month DD YYYY, and MM.DD.YYYY dates normalized to YYYY-MM-DD."""
    found: List[str] = []
    # YYYY-MM-DD
    for m in re.finditer(r"\b((?:18|19|20)\d{2})-(\d{2})-(\d{2})\b", text):
        found.append(f"{m.group(1)}-{m.group(2)}-{m.group(3)}")
    # Month DD, YYYY
    for m in re.finditer(
        r"\b(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
        r"Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?\s+(\d{1,2}),?\s+((?:18|19|20)\d{2})\b",
        text,
        re.I,
    ):
        mon = MONTH_MAP[m.group(1).lower().rstrip(".")]
        found.append(f"{m.group(3)}-{mon}-{int(m.group(2)):02d}")
    # MM.DD.YYYY (DVIDS style)
    for m in re.finditer(r"\b(0[1-9]|1[0-2])\.(0[1-9]|[12]\d|3[01])\.((?:19|20)\d{2})\b", text):
        found.append(f"{m.group(3)}-{m.group(1)}-{m.group(2)}")
    return list(dict.fromkeys(found))


def extract_quant_sentences(paragraphs: List[str], limit: int = 8) -> List[str]:
    """Return high-signal sentences containing numbers, percentages, measurements, or dates."""
    scored: List[Tuple[int, str]] = []
    for p in paragraphs:
        for sent in re.split(r"(?<=[.!?])\s+", p):
            s = sent.strip()
            if not (35 <= len(s) <= 240):
                continue
            score = 0
            if re.search(r"\b\d+(?:,\d{3})*(?:\.\d+)?\s*(?:%|percent|feet|meters|miles|kilometers|gallons|liters|ships|states|counties|years|centuries|million|billion|trillion)\b", s, re.I):
                score += 4
            if re.search(r"\b(?:19|20)\d{2}\b", s):
                score += 2
            if re.search(r"\b\d+\b", s):
                score += 1
            if score > 0:
                scored.append((score, s))
    scored.sort(key=lambda pair: (-pair[0], len(pair[1])))
    out: List[str] = []
    for _, s in scored:
        if s not in out:
            out.append(s)
        if len(out) >= limit:
            break
    return out


def compute_visual_mix(beats: List[Dict[str, Any]], rationale: str) -> Dict[str, Any]:
    counts = dict(Counter(b["visual_style"] for b in beats))
    return {
        "distinct_styles": len(counts),
        "counts_by_style": counts,
        "style_rationale": rationale,
    }


def assign_contiguous_timings(
    beats: List[Dict[str, Any]],
    min_dur: float = 4.0,
    max_dur: float = 9.5,
    wps: float = 2.8,
) -> List[Dict[str, Any]]:
    """Compute realistic contiguous beat timestamps respecting comfortable voice pacing."""
    t = 0.0
    for idx, b in enumerate(beats, start=1):
        b["index"] = idx
        words = max(1, len(str(b.get("narration", "")).split()))
        min_spoken = round(words / 3.4 + 0.6, 1)
        if "duration_s" in b and b["duration_s"] is not None:
            dur = round(max(float(b["duration_s"]), min(max_dur, min_spoken)), 1)
        else:
            dur = round(max(min_dur, min(max_dur, words / wps + 0.9)), 1)
        b["start_s"] = round(t, 2)
        b["duration_s"] = dur
        b["end_s"] = round(t + dur, 2)
        t = b["end_s"]
    return beats


def fmt_tc(seconds: float, srt: bool = False) -> str:
    ms = int(round((seconds - int(seconds)) * 1000))
    total_s = int(seconds)
    h, rem = divmod(total_s, 3600)
    m, s = divmod(rem, 60)
    if srt:
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    return f"{m:02d}:{s:02d}.{ms // 100}"


def export_csv(story: Dict[str, Any], out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "story_id",
        "index",
        "beat_id",
        "act",
        "in_s",
        "out_s",
        "timecode",
        "duration_s",
        "title",
        "visual_style",
        "transition_in",
        "camera_move",
        "on_screen_label",
        "captured_date",
        "source_url",
        "attribution",
        "date_lock_note",
        "factual_status",
        "music_mood",
        "sfx",
        "voice_pacing",
        "narration",
        "visual_prompt",
    ]
    with out_path.open("w", newline="", encoding="utf-8") as fp:
        w = csv.DictWriter(fp, fieldnames=fields)
        w.writeheader()
        for b in story["beats"]:
            w.writerow({
                "story_id": story["story_id"],
                "index": b["index"],
                "beat_id": b["beat_id"],
                "act": b["act"],
                "in_s": b["start_s"],
                "out_s": b["end_s"],
                "timecode": f"{fmt_tc(b['start_s'])} - {fmt_tc(b['end_s'])}",
                "duration_s": b["duration_s"],
                "title": b["title"],
                "visual_style": b["visual_style"],
                "transition_in": b["transition_in"],
                "camera_move": b["camera_move"],
                "on_screen_label": b["on_screen_label"],
                "captured_date": b["citation"]["captured_date"],
                "source_url": b["citation"]["source_url"],
                "attribution": b["citation"]["attribution"],
                "date_lock_note": b["citation"].get("date_lock_note", ""),
                "factual_status": b["factual_status"],
                "music_mood": b["audio_cue"]["music_mood"],
                "sfx": b["audio_cue"]["sfx"],
                "voice_pacing": b["audio_cue"]["voice_pacing"],
                "narration": b["narration"],
                "visual_prompt": b["visual_prompt"],
            })
    return out_path


def export_srt(story: Dict[str, Any], out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines: List[str] = []
    for i, b in enumerate(story["beats"], start=1):
        lines.append(str(i))
        lines.append(f"{fmt_tc(b['start_s'], srt=True)} --> {fmt_tc(b['end_s'], srt=True)}")
        lines.append(b["narration"].strip())
        lines.append("")
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def export_vtt(story: Dict[str, Any], out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines: List[str] = ["WEBVTT", ""]
    for b in story["beats"]:
        a = fmt_tc(b["start_s"], srt=True).replace(",", ".")
        c = fmt_tc(b["end_s"], srt=True).replace(",", ".")
        lines.append(f"{a} --> {c}")
        lines.append(b["narration"].strip())
        lines.append("")
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def export_html(story: Dict[str, Any], out_path: Path) -> Path:
    """Render an interactive Teleion dark-editorial HTML storyboard preview."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    esc = html.escape
    total_s = story["beats"][-1]["end_s"]
    mix = story["visual_mix_plan"]["counts_by_style"]
    total_beats = len(story["beats"])

    mix_segments = []
    filter_buttons = ['<button class="pill active" data-style="all">All styles (' + str(total_beats) + ')</button>']
    for style, count in sorted(mix.items(), key=lambda kv: (-kv[1], kv[0])):
        label, color = STYLE_META.get(style, (style, "#fac585"))
        pct = round(100.0 * count / total_beats, 1)
        mix_segments.append(
            f'<div class="seg" style="width:{pct}%;background:{color}" title="{esc(label)}: {count} beat(s) ({pct}%)"></div>'
        )
        filter_buttons.append(
            f'<button class="pill" data-style="{esc(style)}">'
            f'<span class="dot" style="background:{color}"></span>{esc(label)} ({count})</button>'
        )

    cards_html = []
    timeline_blocks = []
    for b in story["beats"]:
        style = b["visual_style"]
        label, color = STYLE_META.get(style, (style, "#fac585"))
        pct_w = max(4.0, round(100.0 * b["duration_s"] / total_s, 2))
        timeline_blocks.append(
            f'<a href="#{esc(b["beat_id"])}" class="tblock" style="width:{pct_w}%;border-top:3px solid {color}" '
            f'title="Beat {b["index"]}: {esc(b["title"])} ({b["duration_s"]}s)">'
            f'<span>{b["index"]:02d}</span><small>{esc(label)}</small></a>'
        )
        cit = b["citation"]
        dlock = (
            f'<div class="dlock">DATE-LOCK: {esc(cit["date_lock_note"])}</div>'
            if cit.get("date_lock_note")
            else ""
        )
        img_tag = (
            f'<img class="thumb" src="{esc(b["image_preview"])}" alt="{esc(b["title"])}">'
            if b.get("image_preview")
            else (
                f'<div class="plate-preview" style="border-color:{color}">'
                f'<div class="plate-style" style="color:{color}">{esc(label)} · {esc(b["transition_in"])}</div>'
                f'<div class="plate-cam">{esc(b["camera_move"])}</div>'
                f'<div class="plate-label">{esc(b["on_screen_label"])}</div></div>'
            )
        )
        src_href = cit["source_url"]
        src_link = (
            f'<a href="{esc(src_href)}" target="_blank" rel="noopener noreferrer">{esc(cit["attribution"])} ↗</a>'
            if src_href.startswith(("http://", "https://"))
            else f'<code>{esc(cit["attribution"])} ({esc(src_href)})</code>'
        )
        cards_html.append(f"""
        <article class="beat" id="{esc(b['beat_id'])}" data-style="{esc(style)}">
          <div class="beat-top">
            <span class="num">#{b['index']:02d} · {esc(b['act'].upper())}</span>
            <span class="tc">{fmt_tc(b['start_s'])} – {fmt_tc(b['end_s'])} ({b['duration_s']}s)</span>
            <span class="badge" style="border-color:{color};color:{color}">{esc(label)}</span>
            <span class="status">{esc(b['factual_status'].replace('_', ' '))}</span>
          </div>
          <h3>{esc(b['title'])}</h3>
          <div class="beat-grid">
            <div class="visual-col">
              {img_tag}
              <div class="watermark"><strong>On-screen label:</strong> {esc(b['on_screen_label'])}</div>
            </div>
            <div class="text-col">
              <div class="vo-label">NARRATION · {esc(b['audio_cue']['voice_pacing'])}</div>
              <p class="vo">“{esc(b['narration'])}”</p>
              <p class="prompt"><strong>Visual direction:</strong> {esc(b['visual_prompt'])}</p>
              <div class="audio-row">
                <span><strong>Music:</strong> {esc(b['audio_cue']['music_mood'])}</span>
                <span><strong>SFX:</strong> {esc(b['audio_cue']['sfx'])}</span>
              </div>
              <div class="cite-box">
                <div><strong>Captured:</strong> <code>{esc(cit['captured_date'])}</code> &nbsp;·&nbsp; <strong>Source:</strong> {src_link}</div>
                {dlock}
              </div>
            </div>
          </div>
        </article>""")

    full_vo = "\n\n".join(
        f"[{fmt_tc(b['start_s'])} – {fmt_tc(b['end_s'])}] ({b['title']})\n{b['narration']}"
        for b in story["beats"]
    )
    timeline_notes_html = ""
    if story.get("timeline_notes"):
        items = "".join(f"<li>{esc(n)}</li>" for n in story["timeline_notes"])
        timeline_notes_html = f'<section class="panel"><h2>Timeline &amp; Provenance Verification Notes</h2><ul>{items}</ul></section>'

    doc = f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark">
<title>{esc(story['title'])} · Teleion Storyboard</title>
<style>
:root{{--bg:#0b1014;--card:#11181e;--rule:#2b343c;--text:#faf5e9;--muted:#a3b0b8;--gold:#fac585;--mono:Menlo,ui-monospace,monospace}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--text);font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}}
main{{width:min(1320px,94%);margin:0 auto;padding:28px 0 60px}}
header{{display:flex;justify-content:space-between;align-items:center;gap:12px;border-bottom:1px solid var(--rule);padding-bottom:16px;flex-wrap:wrap}}
.logo{{font:700 13px var(--mono);letter-spacing:.14em;text-transform:uppercase}}.logo:before{{content:"";display:inline-block;width:9px;height:9px;background:var(--gold);transform:rotate(45deg);margin-right:10px}}
.tag{{font:12px var(--mono);color:var(--gold);border:1px solid #4d4029;background:#1d1912;padding:4px 10px;border-radius:99px}}
h1,h2,h3{{font-family:Georgia,serif;font-weight:400;margin:0}}
h1{{font-size:clamp(32px,4.2vw,52px);line-height:1.1;margin-top:18px}}
.sub{{color:var(--muted);font-size:18px;margin:8px 0 20px}}
.meta-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin:18px 0}}
.meta-card,.panel{{background:var(--card);border:1px solid var(--rule);border-radius:10px;padding:16px}}
.meta-card small{{display:block;font:11px var(--mono);text-transform:uppercase;color:var(--muted);letter-spacing:.08em}}
.meta-card strong{{display:block;margin-top:4px;font-size:15px}}
.hook-box{{background:linear-gradient(135deg,#181f26,#1f1b13);border:1px solid #594726;border-radius:12px;padding:20px;margin:20px 0}}
.hook-box .eyebrow{{font:11px var(--mono);color:var(--gold);letter-spacing:.12em;text-transform:uppercase}}
.hook-q{{font:italic 24px/1.3 Georgia,serif;margin:8px 0;color:#fff7e3}}
.mix-bar{{display:flex;height:10px;border-radius:6px;overflow:hidden;background:#1d252c;margin:12px 0}}
.pills{{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 16px}}
.pill{{background:#161e25;color:var(--text);border:1px solid var(--rule);border-radius:99px;padding:7px 12px;font:12px var(--mono);cursor:pointer;display:inline-flex;align-items:center;gap:6px}}
.pill.active{{border-color:var(--gold);background:#292318;color:var(--gold)}}
.dot{{width:8px;height:8px;border-radius:50%;display:inline-block}}
.timeline{{display:flex;gap:4px;margin:14px 0 22px;overflow-x:auto}}
.tblock{{background:#131b22;border:1px solid var(--rule);border-radius:6px;padding:8px 6px;text-decoration:none;color:var(--text);min-width:66px;display:flex;flex-direction:column;gap:2px}}
.tblock span{{font:700 12px var(--mono)}}.tblock small{{font:10px var(--mono);color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.beat{{background:var(--card);border:1px solid var(--rule);border-radius:12px;padding:18px;margin-bottom:14px}}
.beat.hidden{{display:none}}
.beat-top{{display:flex;flex-wrap:wrap;gap:10px;align-items:center;font:12px var(--mono);margin-bottom:8px}}
.num{{color:var(--gold);font-weight:700}}.tc{{color:#bad6d8}}.badge{{border:1px solid;padding:2px 8px;border-radius:4px;font-size:11px}}.status{{color:var(--muted);margin-left:auto;text-transform:uppercase;font-size:11px}}
.beat h3{{font-size:24px;margin-bottom:12px}}
.beat-grid{{display:grid;grid-template-columns:minmax(260px,360px) 1fr;gap:18px}}
.thumb{{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:8px;border:1px solid var(--rule);display:block}}
.plate-preview{{aspect-ratio:16/9;border:1px solid;border-radius:8px;background:radial-gradient(circle at 25% 20%,#1b2733,#0a0f14);padding:14px;display:flex;flex-direction:column;justify-content:space-between}}
.plate-style{{font:700 11px var(--mono);text-transform:uppercase;letter-spacing:.08em}}
.plate-cam{{font-size:13px;color:#d6e0e6}}
.plate-label{{font:11px var(--mono);background:rgba(0,0,0,.62);border:1px solid rgba(255,255,255,.15);padding:6px 8px;border-radius:4px;color:#f4e9cf}}
.watermark{{font:12px var(--mono);color:#d7cbb2;margin-top:8px;background:#0d1318;padding:8px;border-radius:6px;border:1px solid #222c34}}
.vo-label{{font:11px var(--mono);color:var(--gold);text-transform:uppercase;letter-spacing:.09em}}
.vo{{font:19px/1.45 Georgia,serif;margin:6px 0 12px;color:#fff}}
.prompt{{color:#c7d3da;margin:0 0 10px}}
.audio-row{{display:flex;flex-wrap:wrap;gap:16px;font-size:13px;color:var(--muted);margin-bottom:10px}}
.cite-box{{font:12px var(--mono);background:#0c1217;border:1px solid #23303a;border-radius:6px;padding:10px;color:#b8cbd4}}
.cite-box a{{color:var(--gold)}}
.dlock{{margin-top:6px;color:#ffd28e;background:#2a2011;padding:6px 8px;border-radius:4px;border-left:3px solid #f4a261}}
textarea{{width:100%;height:220px;background:#0b1116;color:var(--text);border:1px solid var(--rule);border-radius:8px;padding:12px;font:13px/1.5 var(--mono);margin-top:10px}}
.btn{{background:var(--gold);color:#111;border:none;border-radius:6px;padding:8px 14px;font-weight:600;cursor:pointer}}
@media(max-width:860px){{.beat-grid{{grid-template-columns:1fr}}}}
</style></head><body><main>
<header>
  <span class="logo">Teleion Labs · Storyboard Engine</span>
  <div><span class="tag">{esc(story['harness'])}</span> <span class="tag">{esc(story['aspect_ratio'])} · {total_s:.1f}s · {total_beats} beats</span></div>
</header>
<h1>{esc(story['title'])}</h1>
<p class="sub">{esc(story['subtitle'])}</p>

<section class="meta-grid">
  <div class="meta-card"><small>Primary Source</small><strong>{esc(story['source']['title'])}</strong><small>{esc(story['source']['author'])}</small></div>
  <div class="meta-card"><small>Published / Captured Date</small><strong>{esc(story['source']['published_date'])} · {esc(story['source']['captured_date'])}</strong><small>{esc(story['source']['license_or_terms'])}</small></div>
  <div class="meta-card"><small>Visual Mix</small><strong>{story['visual_mix_plan']['distinct_styles']} distinct styles</strong><small>{esc(story['visual_mix_plan']['style_rationale'][:95])}</small></div>
  <div class="meta-card"><small>Exports</small><strong><a href="story.json" style="color:var(--gold)">story.json</a> · <a href="shot_list.csv" style="color:var(--gold)">shot_list.csv</a> · <a href="captions.en.srt" style="color:var(--gold)">captions.en.srt</a></strong><small>Schema v{esc(story['schema_version'])} verified</small></div>
</section>

<section class="hook-box">
  <div class="eyebrow">Opening Hook · {esc(story['hook']['hook_type'])} ({story['hook']['duration_s']}s → payoff {esc(story['hook']['payoff_beat_id'])})</div>
  <div class="hook-q">“{esc(story['hook']['question_or_claim'])}”</div>
  <div style="color:#cad4db;font-size:14px"><strong>Opening visual:</strong> {esc(story['hook']['opening_visual'])}</div>
</section>

<section class="panel">
  <h2>Visual Mix &amp; Pacing Timeline</h2>
  <div class="mix-bar">{''.join(mix_segments)}</div>
  <div class="pills">{''.join(filter_buttons)}</div>
  <div class="timeline">{''.join(timeline_blocks)}</div>
</section>

<section style="margin-top:18px">{''.join(cards_html)}</section>

{timeline_notes_html}

<section class="panel" style="margin-top:18px">
  <div style="display:flex;justify-content:space-between;align-items:center;gap:12px">
    <h2>Complete Voiceover Script</h2>
    <button class="btn" id="copyVo">Copy VO Script</button>
  </div>
  <textarea id="voText" readonly>{esc(full_vo)}</textarea>
</section>
</main>
<script>
document.querySelectorAll('.pill').forEach(btn => {{
  btn.addEventListener('click', () => {{
    document.querySelectorAll('.pill').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    const st = btn.dataset.style;
    document.querySelectorAll('.beat').forEach(card => {{
      card.classList.toggle('hidden', st !== 'all' && card.dataset.style !== st);
    }});
  }});
}});
document.getElementById('copyVo').addEventListener('click', async () => {{
  const t = document.getElementById('voText');
  try {{ await navigator.clipboard.writeText(t.value); }} catch {{ t.select(); document.execCommand('copy'); }}
  document.getElementById('copyVo').textContent = 'Copied!';
  setTimeout(() => document.getElementById('copyVo').textContent = 'Copy VO Script', 1500);
}});
</script>
</body></html>"""
    out_path.write_text(doc, encoding="utf-8")
    return out_path


def write_story_bundle(story: Dict[str, Any], out_dir: Path) -> Dict[str, Path]:
    """Validate story against schema + anti-date-conflation rules, then write JSON/HTML/CSV/SRT."""
    ok, errors, warnings = validate_story(story)
    if not ok:
        raise ValueError("Story failed validation:\n  - " + "\n  - ".join(errors))
    out_dir.mkdir(parents=True, exist_ok=True)
    p_json = out_dir / "story.json"
    p_json.write_text(json.dumps(story, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    p_csv = export_csv(story, out_dir / "shot_list.csv")
    p_srt = export_srt(story, out_dir / "captions.en.srt")
    p_vtt = export_vtt(story, out_dir / "captions.en.vtt")
    p_html = export_html(story, out_dir / "storyboard.html")
    return {
        "json": p_json,
        "csv": p_csv,
        "srt": p_srt,
        "vtt": p_vtt,
        "html": p_html,
        "warnings": warnings,
    }
