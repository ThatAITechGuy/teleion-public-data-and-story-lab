"""Deterministic bundle exporter + interactive HTML storyboard viewer."""

from __future__ import annotations

import csv
import html
import json
from pathlib import Path
from typing import Dict, Optional

from .narration import build_narration_markdown, build_srt, build_vtt, format_tc
from .provenance import audit_package_provenance
from .schema import StoryPackage
from .storyboard import build_beat_sheet_markdown, render_shot_svg


def _write_hooks_md(package: StoryPackage, path: Path) -> None:
    lines = [f"# Hook Variants — {package.title}", ""]
    for h in package.hooks:
        lines.extend(
            [
                f"## {h.variant_id}: {h.title} (`{h.strategy}`)",
                f"- **Estimated Duration:** `{h.duration_s:.1f}s`",
                f"- **Opening Visual:** {h.visual_opener}",
                f"- **Spoken Lead:** \"{h.spoken_line}\"",
                f"- **Verified Claims:** `{', '.join(h.claim_ids)}`",
                "",
            ]
        )
    path.write_text("\n".join(lines), encoding="utf-8")


def _write_shot_list_csv(package: StoryPackage, path: Path) -> None:
    cols = [
        "shot_number",
        "beat_id",
        "label",
        "in_s",
        "out_s",
        "duration_s",
        "timecode",
        "camera_move",
        "visual_treatment",
        "action",
        "narration",
        "sound_cues",
        "lower_third_line1",
        "lower_third_line2",
        "lower_third_date",
        "lower_third_credit",
        "asset_ref",
        "frame_svg",
        "claim_ids",
    ]
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for s in package.shots:
            lt = s.lower_third
            w.writerow(
                {
                    "shot_number": s.shot_number,
                    "beat_id": s.beat_id,
                    "label": s.label,
                    "in_s": s.in_s,
                    "out_s": s.out_s,
                    "duration_s": s.duration_s,
                    "timecode": f"{format_tc(s.in_s)} - {format_tc(s.out_s)}",
                    "camera_move": s.camera_move,
                    "visual_treatment": s.visual_treatment,
                    "action": s.action,
                    "narration": s.narration,
                    "sound_cues": " | ".join(s.sound_cues),
                    "lower_third_line1": lt.line1 if lt else "",
                    "lower_third_line2": lt.line2 if lt else "",
                    "lower_third_date": lt.date_label if lt else "",
                    "lower_third_credit": lt.source_credit if lt else "",
                    "asset_ref": s.asset_ref,
                    "frame_svg": s.frame_svg,
                    "claim_ids": ",".join(s.claim_ids),
                }
            )


def _render_storyboard_html(package: StoryPackage) -> str:
    payload = json.dumps(package.to_dict(), ensure_ascii=False).replace("</script>", "<\\/script>")
    title_esc = html.escape(package.title)
    harness_esc = html.escape(package.harness)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark">
<title>{title_esc} · {harness_esc} Storyboard</title>
<style>
:root{{--bg:#0d1017;--panel:#161b24;--panel2:#10141c;--rule:#2d3646;--ink:#faf5e9;--soft:#aab6c8;--cta:#ffbe73;--mint:#7ce8d5;--red:#f28482;--mono:Menlo,Consolas,monospace}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}}
main{{width:min(1440px,95%);margin:auto;padding:22px 6px 54px}}
a{{color:var(--cta);text-underline-offset:4px}}a:hover{{color:#fff}}
button,.btn{{border:1px solid var(--rule);background:var(--panel);color:var(--ink);padding:8px 14px;border-radius:7px;font:13.5px/1.3 inherit;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:6px}}
button:hover,.btn:hover{{border-color:var(--cta)}}
button[aria-pressed=true],.btn.primary{{background:var(--cta);color:#1f1308;border-color:var(--cta);font-weight:650}}
header,.row,.chips,.actions{{display:flex;align-items:center;gap:10px;flex-wrap:wrap}}
header,.row{{justify-content:space-between}}
header{{border-top:2px solid var(--rule);padding:12px 0 18px;margin-bottom:8px}}
.brand{{font:750 13px -apple-system,sans-serif;letter-spacing:.16em;text-transform:uppercase}}
.brand:before{{content:'';display:inline-block;width:11px;height:11px;transform:rotate(45deg);background:var(--cta);margin-right:12px}}
.mono,.tag{{font:11.5px/1.4 var(--mono);letter-spacing:.07em;text-transform:uppercase;color:var(--soft)}}
.badge{{padding:3px 9px;border-radius:999px;font:11.5px var(--mono);border:1px solid var(--rule);background:var(--panel2)}}
.badge.ok{{border-color:#2d6e5e;color:var(--mint);background:#102520}}
h1,h2,h3{{margin:0;font-family:Georgia,serif;font-weight:400}}
h1{{font-size:clamp(34px,4.6vw,64px);letter-spacing:-.04em;line-height:1.06;margin-bottom:8px}}
h2{{font-size:clamp(24px,2.8vw,38px);letter-spacing:-.03em}}
.subtitle{{color:var(--soft);font-size:17px;max-width:74ch;margin-bottom:18px}}
.hooks{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:16px 0 22px}}
.hook{{text-align:left;padding:15px;border-radius:10px;background:var(--panel);border:1px solid var(--rule);display:block}}
.hook[aria-pressed=true]{{background:#2b1f16;border-color:var(--cta);color:var(--ink)}}
.hook small{{display:block;font:11px var(--mono);color:var(--mint);margin-bottom:6px;text-transform:uppercase}}
.hook strong{{display:block;font:600 15px Georgia,serif;margin-bottom:6px}}
.hook p{{margin:0;font-size:13.5px;color:#d6dde8}}
.stage{{display:grid;grid-template-columns:minmax(0,2.2fr) minmax(320px,1fr);gap:18px;align-items:start}}
.viewport{{background:#080b11;border:1px solid var(--rule);border-radius:11px;overflow:hidden}}
.viewport img{{display:block;width:100%;aspect-ratio:16/9;background:#0a0f17}}
.scrubber{{display:flex;gap:5px;overflow-x:auto;padding:10px;background:#0f141e;border-top:1px solid var(--rule)}}
.scrubber button{{flex:0 0 112px;display:block;padding:4px;text-align:left;font:11px var(--mono);border-radius:6px}}
.scrubber img{{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:4px;margin-bottom:4px}}
aside,.card{{background:var(--panel);border:1px solid var(--rule);border-radius:11px;padding:18px}}
#shotTitle{{font-size:28px;margin:8px 0 10px;line-height:1.15}}
#narrationBox{{border-left:3px solid var(--cta);padding:2px 0 2px 14px;font:19px/1.45 Georgia,serif;color:var(--ink);margin:12px 0}}
.meta-list{{display:grid;gap:8px;margin:12px 0;font-size:13.5px;color:#cfd8e6}}
.meta-list b{{color:var(--mint);font:11px var(--mono);text-transform:uppercase;display:block}}
textarea{{width:100%;min-height:76px;background:var(--panel2);color:var(--ink);border:1px solid var(--rule);border-radius:7px;padding:10px;font:14px/1.45 inherit;margin-top:6px}}
section.band{{margin-top:28px;padding-top:24px;border-top:1px solid var(--rule)}}
.grid-shots{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-top:16px}}
.shot-card{{background:var(--panel);border:1px solid var(--rule);border-radius:10px;overflow:hidden;cursor:pointer}}
.shot-card.active{{border-color:var(--cta)}}
.shot-card img{{width:100%;display:block;aspect-ratio:16/9}}
.shot-card .body{{padding:13px}}
.shot-card h3{{font-size:18px;margin:4px 0 6px}}
.shot-card p{{margin:0 0 7px;font-size:13.5px;color:#c3cddc}}
.claims-table{{width:100%;border-collapse:collapse;margin-top:14px;font-size:13.5px}}
.claims-table th,.claims-table td{{border-bottom:1px solid var(--rule);padding:10px 8px;text-align:left;vertical-align:top}}
.claims-table th{{font:11.5px var(--mono);text-transform:uppercase;color:var(--soft)}}
.curve-wrap{{background:var(--panel);border:1px solid var(--rule);border-radius:10px;padding:14px;margin-top:14px}}
footer{{margin-top:34px;padding-top:14px;border-top:1px solid var(--rule);color:var(--soft);font-size:13px;display:flex;justify-content:space-between;flex-wrap:wrap;gap:10px}}
@media(max-width:960px){{.stage,.hooks,.grid-shots{{grid-template-columns:1fr}}}}
@media print{{body{{background:#fff;color:#111}}.hooks,.actions,.scrubber,textarea{{display:none}}}}
</style>
</head>
<body>
<main>
<header>
  <span class="brand">Teleion Story Harnesses · {harness_esc}</span>
  <div class="actions">
    <a class="btn" href="story.json">story.json</a>
    <a class="btn" href="shot-list.csv">shot-list.csv</a>
    <a class="btn" href="narration.md">narration.md</a>
    <a class="btn" href="captions.en.srt">captions.en.srt</a>
    <a class="btn" href="provenance.json">provenance.json</a>
    <button onclick="window.print()">Print Board</button>
  </div>
</header>

<div class="row" style="align-items:flex-end">
  <div>
    <h1 id="storyTitle"></h1>
    <p class="subtitle" id="storySub"></p>
  </div>
  <div class="chips" id="topBadges"></div>
</div>

<section>
  <div class="row"><span class="tag">3 Hook Variants (Click to preview opening lead)</span><span class="mono" id="hookInfo"></span></div>
  <div class="hooks" id="hookGrid"></div>
</section>

<section class="stage">
  <div class="viewport">
    <img id="mainFrame" alt="Storyboard shot frame">
    <div class="scrubber" id="scrubber"></div>
  </div>
  <aside>
    <div class="row"><span class="tag" id="shotCounter"></span><span class="mono" id="shotTime"></span></div>
    <h2 id="shotTitle"></h2>
    <div id="narrationBox"></div>
    <div class="meta-list" id="shotMeta"></div>
    <div class="row" style="margin-top:14px">
      <button id="prevBtn">← Prev</button>
      <button id="playBtn">▶ Auto-Step</button>
      <button id="nextBtn">Next →</button>
    </div>
    <div style="margin-top:14px">
      <label class="tag" for="shotNote">Director / Edit Note</label>
      <textarea id="shotNote" placeholder="Timing, B-roll swap, or mix note..."></textarea>
    </div>
    <div class="actions" style="margin-top:8px">
      <button id="exportNotes">Export Notes JSON</button>
      <span class="mono" id="noteStatus" style="color:var(--mint)"></span>
    </div>
  </aside>
</section>

<section class="band">
  <div class="row"><h2>Narrative Arc & Tension Curve</h2><span class="tag" id="arcStats"></span></div>
  <div class="curve-wrap" id="curveWrap"></div>
</section>

<section class="band">
  <div class="row"><h2>Complete Shot Board</h2><span class="tag">Click any plate to inspect</span></div>
  <div class="grid-shots" id="shotGrid"></div>
</section>

<section class="band">
  <div class="row"><h2>Verified Source Provenance & Claims</h2><span class="badge ok" id="provBadge"></span></div>
  <p class="subtitle" id="provMeta" style="margin-top:8px;font-size:13.5px"></p>
  <table class="claims-table">
    <thead><tr><th>ID</th><th>Category</th><th>Verified Claim</th><th>Source Anchor & Offset</th><th>Status</th></tr></thead>
    <tbody id="claimsBody"></tbody>
  </table>
</section>

<footer>
  <span id="footLeft"></span>
  <span id="footRight" class="mono"></span>
</footer>
</main>
<script>
const STORY = {payload};
const $ = id => document.getElementById(id);
let curShot = 0, curHook = 0, timer = null, notes = {{}};

function fmtTc(s) {{
  const m = Math.floor(s / 60), r = (s - m * 60).toFixed(1).padStart(4, '0');
  return String(m).padStart(2, '0') + ':' + r;
}}

function renderHeader() {{
  $('storyTitle').textContent = STORY.title;
  $('storySub').textContent = STORY.logline || STORY.subtitle;
  const p = STORY.provenance;
  $('topBadges').innerHTML = [
    `<span class="badge ok">✓ ${{p.verified_claim_count}}/${{p.total_claim_count}} Claims Verified</span>`,
    `<span class="badge">${{STORY.shots.length}} Shots · ${{STORY.total_duration_s.toFixed(1)}}s</span>`,
    `<span class="badge">${{STORY.hooks.length}} Hooks</span>`,
    `<span class="badge">${{p.source_license}}</span>`,
  ].join('');
  $('provBadge').textContent = p.all_claims_verified ? 'ALL CLAIMS SOURCE-ANCHORED' : 'REVIEW REQUIRED';
  $('provMeta').textContent = `${{p.attribution}} · SHA-256: ${{p.source_sha256}} · Source: ${{p.source_url || p.source_path}}`;
  $('footLeft').textContent = `Source: ${{STORY.source_title}} (${{p.source_license}})`;
  $('footRight').textContent = `Schema v${{STORY.schema_version}} · Generated ${{STORY.generated_at}}`;
}}

function renderHooks() {{
  const grid = $('hookGrid');
  grid.innerHTML = '';
  STORY.hooks.forEach((h, i) => {{
    const btn = document.createElement('button');
    btn.className = 'hook';
    btn.setAttribute('aria-pressed', String(i === curHook));
    btn.innerHTML = `<small>${{h.variant_id}} · ${{h.strategy}} · ${{h.duration_s}}s</small><strong>${{h.title}}</strong><p>“${{h.spoken_line}}”</p>`;
    btn.onclick = () => {{ curHook = i; renderHooks(); if (curShot === 0) selectShot(0); }};
    grid.appendChild(btn);
  }});
  const active = STORY.hooks[curHook];
  $('hookInfo').textContent = `Active Opener: ${{active.variant_id}} (${{active.visual_opener.slice(0, 72)}})`;
}}

function selectShot(i) {{
  curShot = Math.max(0, Math.min(STORY.shots.length - 1, i));
  const s = STORY.shots[curShot];
  $('mainFrame').src = s.frame_svg;
  $('shotCounter').textContent = `Shot ${{s.shot_number}} / ${{STORY.shots.length}} · Beat ${{s.beat_id}}`;
  $('shotTime').textContent = `${{fmtTc(s.in_s)}} – ${{fmtTc(s.out_s)}} (${{s.duration_s}}s)`;
  $('shotTitle').textContent = s.label;
  const spoken = (curShot === 0 && STORY.hooks[curHook]) ? STORY.hooks[curHook].spoken_line : s.narration;
  $('narrationBox').textContent = spoken ? `“${{spoken}}”` : '(Visual hold)';
  const lt = s.lower_third ? `${{s.lower_third.line1}} — ${{s.lower_third.line2}}${{s.lower_third.date_label ? ' (' + s.lower_third.date_label + ')' : ''}}` : 'None';
  $('shotMeta').innerHTML = `
    <div><b>Camera & Treatment</b>${{s.camera_move}} · ${{s.visual_treatment}}</div>
    <div><b>Visual Action</b>${{s.action}}</div>
    <div><b>Lower Third</b>${{lt}}</div>
    <div><b>Audio / SFX Cues</b>${{(s.sound_cues || []).join(' · ') || 'Room tone'}}</div>
    <div><b>Grounded Claims</b>${{(s.claim_ids || []).join(', ') || 'Establishing'}}</div>
  `;
  $('shotNote').value = notes[s.shot_number] || '';
  Array.from($('scrubber').children).forEach((el, idx) => el.setAttribute('aria-pressed', String(idx === curShot)));
  Array.from($('shotGrid').children).forEach((el, idx) => el.classList.toggle('active', idx === curShot));
}}

function renderTimeline() {{
  const sc = $('scrubber'), gr = $('shotGrid');
  sc.innerHTML = ''; gr.innerHTML = '';
  STORY.shots.forEach((s, idx) => {{
    const sb = document.createElement('button');
    sb.innerHTML = `<img src="${{s.frame_svg}}" alt="Shot ${{s.shot_number}}">#${{String(s.shot_number).padStart(2,'0')}} ${{s.label.slice(0,12)}}`;
    sb.onclick = () => selectShot(idx);
    sc.appendChild(sb);

    const card = document.createElement('article');
    card.className = 'shot-card';
    card.innerHTML = `<img src="${{s.frame_svg}}" alt="Shot ${{s.shot_number}}"><div class="body"><div class="row"><span class="tag">Shot ${{String(s.shot_number).padStart(2,'0')}}</span><span class="mono">${{fmtTc(s.in_s)}}–${{fmtTc(s.out_s)}}</span></div><h3>${{s.label}}</h3><p>${{s.action}}</p><p style="color:var(--mint);font-size:12.5px">${{(s.sound_cues || []).slice(0,2).join(' · ')}}</p></div>`;
    card.onclick = () => {{ selectShot(idx); window.scrollTo({{top: 220, behavior: 'smooth'}}); }};
    gr.appendChild(card);
  }});
}}

function renderCurve() {{
  const beats = STORY.beats;
  $('arcStats').textContent = `${{beats.length}} narrative beats · Peak tension ${{Math.round(Math.max(...beats.map(b => b.tension_score)) * 100)}}%`;
  const W = 900, H = 170, pad = 42;
  const pts = beats.map((b, i) => {{
    const x = pad + (beats.length === 1 ? (W - 2*pad)/2 : i * (W - 2*pad) / (beats.length - 1));
    const y = H - 36 - b.tension_score * (H - 66);
    return {{x, y, b}};
  }});
  const poly = pts.map(p => `${{p.x.toFixed(1)}},${{p.y.toFixed(1)}}`).join(' ');
  const dots = pts.map(p => `
    <circle cx="${{p.x.toFixed(1)}}" cy="${{p.y.toFixed(1)}}" r="5.5" fill="#ffbe73" stroke="#0d1017" stroke-width="2"/>
    <text x="${{p.x.toFixed(1)}}" y="${{H - 12}}" text-anchor="middle" fill="#aab6c8" font-size="11" font-family="Menlo,monospace">${{p.b.phase.toUpperCase()}}</text>
    <text x="${{p.x.toFixed(1)}}" y="${{(p.y - 12).toFixed(1)}}" text-anchor="middle" fill="#7ce8d5" font-size="11" font-family="Menlo,monospace">${{Math.round(p.b.tension_score*100)}}%</text>
  `).join('');
  $('curveWrap').innerHTML = `<svg viewBox="0 0 ${{W}} ${{H}}" style="width:100%;height:auto;display:block">
    <line x1="${{pad}}" y1="${{H-36}}" x2="${{W-pad}}" y2="${{H-36}}" stroke="#2d3646"/>
    <polyline fill="none" stroke="#7ce8d5" stroke-width="2.5" points="${{poly}}"/>
    ${{dots}}
  </svg>`;
}}

function renderClaims() {{
  const tb = $('claimsBody');
  tb.innerHTML = '';
  STORY.claims.forEach(c => {{
    const tr = document.createElement('tr');
    const offs = c.anchor.char_start >= 0 ? `chars ${{c.anchor.char_start}}–${{c.anchor.char_end}}` : 'normalized match';
    tr.innerHTML = `<td class="mono">${{c.claim_id}}</td><td class="mono">${{c.category}}</td><td>${{c.text}}</td><td><span class="mono" style="color:var(--cta)">${{c.anchor.locator}}</span> (${{offs}})<br><span style="color:var(--soft);font-size:12.5px">“${{c.anchor.quote_excerpt.slice(0,140)}}”</span></td><td><span class="badge ${{c.verified ? 'ok' : ''}}">${{c.verified ? '✓ VERIFIED' : 'UNVERIFIED'}}</span></td>`;
    tb.appendChild(tr);
  }});
}}

$('prevBtn').onclick = () => selectShot(curShot - 1);
$('nextBtn').onclick = () => selectShot(curShot + 1);
$('playBtn').onclick = () => {{
  if (timer) {{ clearInterval(timer); timer = null; $('playBtn').textContent = '▶ Auto-Step'; return; }}
  $('playBtn').textContent = '❚❚ Pause';
  timer = setInterval(() => selectShot((curShot + 1) % STORY.shots.length), 2400);
}};
$('shotNote').oninput = e => {{ notes[STORY.shots[curShot].shot_number] = e.target.value; }};
$('exportNotes').onclick = () => {{
  const blob = new Blob([JSON.stringify({{story_id: STORY.story_id, notes}}, null, 2)], {{type:'application/json'}});
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = STORY.story_id + '-notes.json'; a.click();
  $('noteStatus').textContent = 'Exported notes JSON';
}};
window.addEventListener('keydown', e => {{
  if (e.target.tagName === 'TEXTAREA') return;
  if (e.key === 'ArrowRight') selectShot(curShot + 1);
  if (e.key === 'ArrowLeft') selectShot(curShot - 1);
}});

renderHeader(); renderHooks(); renderTimeline(); renderCurve(); renderClaims(); selectShot(0);
</script>
</body>
</html>
"""


def export_story_package(
    package: StoryPackage,
    out_dir: Path,
    source_text: Optional[str] = None,
) -> Dict[str, object]:
    """Validate, audit provenance, render SVG frames, and write full storyboard bundle."""
    out_dir.mkdir(parents=True, exist_ok=True)
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    prov_report = audit_package_provenance(package, source_text) if source_text is not None else {
        "story_id": package.story_id,
        "harness": package.harness,
        "source_sha256": package.provenance.source_sha256,
        "total_claims": len(package.claims),
        "verified_claims": sum(1 for c in package.claims if c.verified),
        "all_passed": package.provenance.all_claims_verified,
    }

    errors = package.validate()
    if errors:
        raise ValueError(f"StoryPackage validation failed: {'; '.join(errors)}")

    for shot in package.shots:
        rel = f"frames/shot-{shot.shot_number:02d}.svg"
        shot.frame_svg = rel
        (out_dir / rel).write_text(render_shot_svg(shot, package), encoding="utf-8")

    (out_dir / "story.json").write_text(
        json.dumps(package.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (out_dir / "provenance.json").write_text(
        json.dumps(prov_report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    _write_hooks_md(package, out_dir / "hooks.md")
    (out_dir / "beat-sheet.md").write_text(build_beat_sheet_markdown(package), encoding="utf-8")
    (out_dir / "shot-list.json").write_text(
        json.dumps([s.__dict__ if not hasattr(s, "__dataclass_fields__") else package.to_dict()["shots"][i] for i, s in enumerate(package.shots)], indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    _write_shot_list_csv(package, out_dir / "shot-list.csv")
    (out_dir / "narration.md").write_text(build_narration_markdown(package), encoding="utf-8")
    (out_dir / "captions.en.srt").write_text(build_srt(package), encoding="utf-8")
    (out_dir / "captions.en.vtt").write_text(build_vtt(package), encoding="utf-8")
    (out_dir / "storyboard.html").write_text(_render_storyboard_html(package), encoding="utf-8")

    return {
        "out_dir": str(out_dir),
        "story_id": package.story_id,
        "shots": len(package.shots),
        "duration_s": package.total_duration_s,
        "provenance": prov_report,
    }
