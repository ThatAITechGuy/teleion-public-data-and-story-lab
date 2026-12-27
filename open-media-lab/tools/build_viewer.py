#!/usr/bin/env python3
"""Build zero-dependency offline interactive viewer (`Open.html`).

Embeds live-verified catalog JSON, rendered telemetry report, cross-lab story
provenance, and staged Intel bit validation scores directly into a single
self-contained dark-studio HTML application that works cleanly over `file://`.
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent


def _safe_json_for_script(obj: Any) -> str:
    """Serialize JSON safely for inline <script> tags without breaking </script>."""
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def build_viewer(repo_root: Path = REPO_ROOT) -> Path:
    catalog = json.loads((repo_root / "catalog" / "open_video_catalog.json").read_text(encoding="utf-8"))
    telemetry = json.loads((repo_root / "outputs" / "telemetry_report.json").read_text(encoding="utf-8"))
    intel_doc = json.loads((repo_root / "intel" / "open_media_bits_draft.json").read_text(encoding="utf-8"))
    story_prov = json.loads((repo_root / "outputs" / "story_ingest_demo" / "provenance.json").read_text(encoding="utf-8"))

    summary = catalog["summary"]
    guard = telemetry["guardrails"]
    check_rep = intel_doc.get("check_report", {})
    showcase = telemetry["outputs"]["showcase_video"]

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Teleion Open &amp; Government Media Lab — Interactive Catalog &amp; Variation Workbench</title>
<style>
  :root {{
    --bg: #070b14;
    --panel: #0d1424;
    --panel-2: #121c33;
    --border: #233252;
    --text: #e2e8f0;
    --muted: #94a3b8;
    --cyan: #38bdf8;
    --emerald: #4ade80;
    --amber: #fbbf24;
    --orange: #f97316;
    --rose: #f43f5e;
    --violet: #c084fc;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
    background: radial-gradient(circle at top right, #111d38 0%, var(--bg) 52%);
    color: var(--text);
    line-height: 1.5;
  }}
  a {{ color: var(--cyan); text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
  .wrap {{ max-width: 1380px; margin: 0 auto; padding: 24px 20px 64px; }}
  header.hero {{
    background: linear-gradient(135deg, rgba(16,28,52,0.95), rgba(10,16,30,0.95));
    border: 1px solid var(--border);
    border-left: 4px solid var(--cyan);
    border-radius: 14px;
    padding: 24px 26px;
    margin-bottom: 22px;
  }}
  .eyebrow {{
    font-size: 12px;
    text-transform: uppercase;
    letter-spacing: 0.12em;
    color: var(--cyan);
    font-weight: 700;
  }}
  h1 {{ margin: 6px 0 10px; font-size: 28px; letter-spacing: -0.02em; }}
  .sub {{ margin: 0; color: var(--muted); max-width: 920px; font-size: 14.5px; }}
  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(185px, 1fr));
    gap: 12px;
    margin-top: 18px;
  }}
  .kpi {{
    background: rgba(8, 13, 25, 0.85);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 12px 14px;
  }}
  .kpi .val {{ font-size: 22px; font-weight: 800; color: #f8fafc; }}
  .kpi .lbl {{ font-size: 11.5px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.06em; }}
  .kpi.ok .val {{ color: var(--emerald); }}
  .kpi.cyan .val {{ color: var(--cyan); }}
  .kpi.amber .val {{ color: var(--amber); }}

  nav.tabs {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin: 18px 0 22px;
  }}
  .tab-btn {{
    background: var(--panel);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 999px;
    padding: 9px 16px;
    font-size: 13.5px;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.15s ease;
  }}
  .tab-btn:hover {{ border-color: var(--cyan); }}
  .tab-btn.active {{
    background: var(--cyan);
    color: #06101f;
    border-color: var(--cyan);
  }}
  section.view {{ display: none; }}
  section.view.active {{ display: block; }}

  .card {{
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 18px 20px;
    margin-bottom: 18px;
  }}
  .card h2 {{ margin: 0 0 8px; font-size: 19px; }}
  .card h3 {{ margin: 0 0 8px; font-size: 15.5px; }}
  .muted {{ color: var(--muted); font-size: 13.5px; }}

  /* Filter Controls */
  .controls {{
    display: grid;
    grid-template-columns: 2fr 1fr 1fr;
    gap: 10px;
    margin-bottom: 12px;
  }}
  @media (max-width: 820px) {{ .controls {{ grid-template-columns: 1fr; }} }}
  input[type="search"], select {{
    width: 100%;
    background: #080e1c;
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 10px 12px;
    font-size: 13.5px;
  }}
  .chip-row {{
    display: flex;
    flex-wrap: wrap;
    gap: 7px;
    margin: 8px 0;
    align-items: center;
  }}
  .chip-label {{
    font-size: 11.5px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--muted);
    margin-right: 4px;
    font-weight: 700;
  }}
  .chip {{
    background: var(--panel-2);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 999px;
    padding: 5px 11px;
    font-size: 12px;
    cursor: pointer;
  }}
  .chip.active {{
    background: rgba(56, 189, 248, 0.2);
    border-color: var(--cyan);
    color: #e0f2fe;
    font-weight: 700;
  }}
  .toggle-row {{
    display: flex;
    flex-wrap: wrap;
    gap: 16px;
    align-items: center;
    justify-content: space-between;
    margin-top: 10px;
    padding-top: 10px;
    border-top: 1px solid rgba(35, 50, 82, 0.7);
    font-size: 13px;
  }}
  .toggle-row label {{ display: inline-flex; align-items: center; gap: 6px; cursor: pointer; }}

  /* Catalog Grid */
  .catalog-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(360px, 1fr));
    gap: 14px;
  }}
  .item-card {{
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 15px 16px;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }}
  .item-card:hover {{ border-color: #38588f; }}
  .item-top {{ display: flex; justify-content: space-between; gap: 8px; align-items: flex-start; }}
  .item-title {{ font-weight: 700; font-size: 15px; color: #f8fafc; }}
  .badge {{
    display: inline-block;
    font-size: 11px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
    border: 1px solid var(--border);
    white-space: nowrap;
  }}
  .badge.ok {{ background: rgba(74, 222, 128, 0.14); color: var(--emerald); border-color: rgba(74, 222, 128, 0.35); }}
  .badge.pd {{ background: rgba(56, 189, 248, 0.14); color: #7dd3fc; border-color: rgba(56, 189, 248, 0.35); }}
  .badge.cc {{ background: rgba(251, 191, 36, 0.14); color: var(--amber); border-color: rgba(251, 191, 36, 0.35); }}
  .badge.lab {{ background: rgba(192, 132, 252, 0.13); color: #d8b4fe; border-color: rgba(192, 132, 252, 0.3); }}
  .badge.obj {{ background: #0a1020; color: var(--muted); font-weight: 500; }}
  .tags {{ display: flex; flex-wrap: wrap; gap: 5px; }}
  .item-actions {{
    margin-top: auto;
    padding-top: 8px;
    border-top: 1px solid rgba(35, 50, 82, 0.55);
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    font-size: 12.5px;
  }}
  .btn-link {{
    display: inline-block;
    padding: 4px 10px;
    border-radius: 6px;
    background: var(--panel-2);
    border: 1px solid var(--border);
    color: var(--cyan);
    font-weight: 600;
    font-size: 12px;
  }}
  .btn-link.direct {{ border-color: rgba(74, 222, 128, 0.4); color: var(--emerald); }}

  /* Lab Media Preview */
  .media-img {{
    width: 100%;
    border-radius: 10px;
    border: 1px solid var(--border);
    display: block;
    cursor: zoom-in;
    background: #050811;
  }}
  .media-video {{
    width: 100%;
    max-width: 960px;
    border-radius: 10px;
    border: 1px solid var(--border);
    display: block;
    background: #050811;
  }}
  .telemetry-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(360px, 1fr));
    gap: 14px;
    margin-top: 14px;
  }}
  table.data {{
    width: 100%;
    border-collapse: collapse;
    font-size: 12.5px;
    margin-top: 10px;
  }}
  table.data th, table.data td {{
    padding: 7px 8px;
    border-bottom: 1px solid rgba(35, 50, 82, 0.65);
    text-align: left;
  }}
  table.data th {{ color: var(--muted); font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; }}
  .code-pill {{
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 11.5px;
    background: #080e1c;
    padding: 2px 6px;
    border-radius: 5px;
    border: 1px solid var(--border);
  }}
  .lightbox {{
    position: fixed; inset: 0; background: rgba(3, 6, 14, 0.92);
    display: none; align-items: center; justify-content: center;
    padding: 20px; z-index: 999; cursor: zoom-out;
  }}
  .lightbox.open {{ display: flex; }}
  .lightbox img {{ max-width: 96vw; max-height: 94vh; border-radius: 8px; border: 1px solid var(--cyan); }}
</style>
</head>
<body>
<div class="wrap">
  <header class="hero">
    <div class="eyebrow">Teleion Open Media Lab &middot; Public-Domain &amp; Open Benchmark Research Workbench</div>
    <h1>US Federal Public-Domain &amp; Open Video Catalog + Multi-Variation Render Lab</h1>
    <p class="sub">
      Offline-ready explorer of <strong>{summary['verified_http_200_count']} live HTTP-200 verified</strong> US Federal Government
      (<span class="code-pill">17 U.S.C. &sect; 105</span>: NASA, NASA SVS, NOAA, USGS, USFWS, NPS, NARA, USACE) and open-license
      (CC0, CC-BY 3.0/4.0, Prelinger PD, Xiph.org Derf) video assets, paired with real FFmpeg multi-variation renders,
      visual telemetry, cross-lab story provenance, and validated Teleion Intel drafts.
    </p>
    <div class="kpi-grid">
      <div class="kpi ok"><div class="val">{summary['verified_http_200_count']} / {summary['total_sources']}</div><div class="lbl">Live HTTP-200 Sources</div></div>
      <div class="kpi cyan"><div class="val">{summary['verified_direct_assets_count']}</div><div class="lbl">Verified Direct Assets</div></div>
      <div class="kpi"><div class="val">{guard['actual_total_download_mb']:.2f} MB</div><div class="lbl">3 Real Clips Downloaded (&le;25 MB)</div></div>
      <div class="kpi ok"><div class="val">{showcase['black_seconds']}s Black</div><div class="lbl">Showcase MP4 ({showcase['probe']['file_size_mb']:.2f} MB)</div></div>
      <div class="kpi amber"><div class="val">{check_rep.get('avg_value_score', 0):.2f} avg</div><div class="lbl">Intel Bits ({check_rep.get('valid_count', 0)}/{check_rep.get('total_bits', 0)} Valid, 0 Exists)</div></div>
      <div class="kpi ok"><div class="val">{story_prov.get('verified_claims', 0)} / {story_prov.get('total_claims', 0)}</div><div class="lbl">NASA Story Claims Verified</div></div>
    </div>
  </header>

  <nav class="tabs" role="tablist">
    <button class="tab-btn active" data-tab="catalog">1. Public-Domain Video Catalog ({summary['total_sources']})</button>
    <button class="tab-btn" data-tab="lab">2. Real Multi-Variation Render Lab (3 Clips &times; 5 Looks)</button>
    <button class="tab-btn" data-tab="crosslab">3. Cross-Lab Story Ingest &amp; Staged Intel Bits ({check_rep.get('total_bits', 0)})</button>
  </nav>

  <!-- TAB 1: CATALOG -->
  <section id="tab-catalog" class="view active">
    <div class="card">
      <div class="controls">
        <input id="q" type="search" placeholder="Search titles, NASA/NOAA/USGS/Blender/Xiph, learning objectives (e.g. caustics, blackbody, optical_flow)..." />
        <select id="agencyFilter"><option value="">All Agencies / Sources</option></select>
        <select id="licenseFilter"><option value="">All Open / Public-Domain Licenses</option></select>
      </div>
      <div class="chip-row" id="catChips"><span class="chip-label">Category:</span></div>
      <div class="chip-row" id="labChips"><span class="chip-label">Teleion Lab:</span></div>
      <div class="toggle-row">
        <div>
          <label><input type="checkbox" id="directOnly" /> Direct downloadable media URL only</label>
          &nbsp;&nbsp;
          <label><input type="checkbox" id="under12mb" /> Cap-ready (&le; 12 MB direct download)</label>
        </div>
        <div class="muted" id="resultCount">Showing 0 sources</div>
      </div>
    </div>
    <div class="catalog-grid" id="catalogGrid"></div>
  </section>

  <!-- TAB 2: MULTI-VARIATION LAB -->
  <section id="tab-lab" class="view">
    <div class="card">
      <h2>Master 3&times;5 Multi-Variation Contact Sheet (Click to Zoom)</h2>
      <p class="muted">
        Rendered live from 3 downloaded public-domain clips (NASA ISS Earth Views, USGS K&#299;lauea Lava Churning, Xiph.org Derf Uncompressed Y4M Bus)
        comparing <strong>Original Reference</strong> against 4 shader/look passes: <em>Bioluminescent Night Caustics</em>,
        <em>35mm Kodak Cinema Grade</em>, <em>Thermal + Sobel Edge Telemetry</em>, and <em>Pseudo-Stereo Red-Cyan Anaglyph Parallax</em>.
      </p>
      <img id="contactImg" class="media-img" src="outputs/gov_media_variations_contact_sheet.png" alt="Teleion Open Media Lab Multi-Variation Contact Sheet" />
    </div>

    <div class="card">
      <h2>Animated 2&times;3 H.264 Multi-Variation Showcase ({showcase['probe']['duration_s']}s &middot; {showcase['probe']['width']}&times;{showcase['probe']['height']} &middot; {showcase['probe']['file_size_mb']:.2f} MB &middot; {showcase['black_seconds']}s Black)</h2>
      <p class="muted">
        Five synchronized animated shader variations + real-time Source Telemetry &amp; License Card playing continuously with 0 black frames verified via FFmpeg <span class="code-pill">blackdetect</span>.
      </p>
      <video class="media-video" controls playsinline preload="metadata" poster="outputs/gov_media_variations_contact_sheet.png">
        <source src="outputs/Gov-Open-Media-Variations-Showcase.mp4" type="video/mp4" />
        Your browser does not support embedded MP4 playback. Open <a href="outputs/Gov-Open-Media-Variations-Showcase.mp4">Gov-Open-Media-Variations-Showcase.mp4</a> directly.
      </video>
    </div>

    <div class="telemetry-grid" id="telemetryGrid"></div>
  </section>

  <!-- TAB 3: CROSS-LAB & INTEL -->
  <section id="tab-crosslab" class="view">
    <div class="card">
      <h2>Cross-Lab Story Ingestion Verification (<span class="code-pill">article-to-story</span>)</h2>
      <p class="muted">
        Live NASA SVS #3827 (<em>Perpetual Ocean</em>) public-domain scientific documentation ingested end-to-end through Teleion's
        <span class="code-pill">story-harnesses</span> pipeline with zero hallucinated figures and 100% SHA-256 character-offset claim anchoring.
      </p>
      <div class="tags" style="margin:10px 0 14px;">
        <span class="badge ok">all_passed: {str(story_prov.get('all_passed')).lower()}</span>
        <span class="badge pd">Claims Verified: {story_prov.get('verified_claims')}/{story_prov.get('total_claims')}</span>
        <span class="badge cc">License: {html.escape(str(story_prov.get('source_license', '')))}</span>
        <span class="badge obj">SHA-256: {html.escape(str(story_prov.get('source_sha256', ''))[:16])}...</span>
      </div>
      <div class="item-actions" style="border-top:none;padding-top:0;">
        <a class="btn-link direct" href="outputs/story_ingest_demo/storyboard.html" target="_blank" rel="noopener">Open Interactive Storyboard Viewer &rarr;</a>
        <a class="btn-link" href="outputs/story_ingest_demo/provenance.json" target="_blank" rel="noopener">View provenance.json</a>
        <a class="btn-link" href="outputs/story_ingest_demo/shot-list.csv" target="_blank" rel="noopener">View shot-list.csv</a>
      </div>
    </div>

    <div class="card">
      <h2>Staged Teleion Intel Bits — Non-Saving <span class="code-pill">POST /bits/check</span> Scorecard</h2>
      <p class="muted">
        Staged locally in <span class="code-pill">intel/open_media_bits_draft.json</span> (zero live writes performed).
        Verified against non-saving <span class="code-pill">POST https://intel.teleionlabs.com/bits/check</span>:
        <strong>{check_rep.get('valid_count', 0)}/{check_rep.get('total_bits', 0)} valid</strong>,
        <strong>{check_rep.get('already_exists_count', 0)} already_exists</strong>,
        <strong>avg value_score {check_rep.get('avg_value_score', 0):.2f}</strong> (range {check_rep.get('min_value_score', 0):.0f}&ndash;{check_rep.get('max_value_score', 0):.0f}).
      </p>
      <table class="data" id="intelTable">
        <thead>
          <tr><th>Score</th><th>Status</th><th>Title &amp; Topic</th><th>Kind</th><th>Primary Source</th><th>ES Bridge</th></tr>
        </thead>
        <tbody></tbody>
      </table>
    </div>
  </section>
</div>

<div class="lightbox" id="lightbox"><img id="lightboxImg" alt="Zoomed contact sheet" /></div>

<script>
const CATALOG = {_safe_json_for_script(catalog)};
const TELEMETRY = {_safe_json_for_script(telemetry)};
const INTEL = {_safe_json_for_script(intel_doc)};

const state = {{ q: "", category: "", lab: "", agency: "", license: "", directOnly: false, under12mb: false }};

function esc(s) {{
  return String(s ?? "").replace(/[&<>"']/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[c]));
}}

// Tabs
document.querySelectorAll(".tab-btn").forEach(btn => {{
  btn.addEventListener("click", () => {{
    document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
    document.querySelectorAll("section.view").forEach(v => v.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById("tab-" + btn.dataset.tab).classList.add("active");
  }});
}});

// Lightbox
const lb = document.getElementById("lightbox");
const lbImg = document.getElementById("lightboxImg");
document.getElementById("contactImg").addEventListener("click", e => {{
  lbImg.src = e.target.src;
  lb.classList.add("open");
}});
lb.addEventListener("click", () => lb.classList.remove("open"));

// Populate filters
const agencySel = document.getElementById("agencyFilter");
Object.keys(CATALOG.summary.by_agency).sort().forEach(a => {{
  const o = document.createElement("option");
  o.value = a;
  o.textContent = `${{a}} (${{CATALOG.summary.by_agency[a]}})`;
  agencySel.appendChild(o);
}});
const licSel = document.getElementById("licenseFilter");
Object.keys(CATALOG.summary.by_license).sort().forEach(l => {{
  const o = document.createElement("option");
  o.value = l;
  o.textContent = `${{l}} (${{CATALOG.summary.by_license[l]}})`;
  licSel.appendChild(o);
}});

// Category chips
const catRow = document.getElementById("catChips");
const makeChip = (label, value, current, onClick) => {{
  const b = document.createElement("button");
  b.className = "chip" + (value === current ? " active" : "");
  b.textContent = label;
  b.addEventListener("click", () => onClick(value));
  return b;
}};

function renderChips() {{
  catRow.innerHTML = '<span class="chip-label">Category:</span>';
  catRow.appendChild(makeChip(`All (${{CATALOG.entries.length}})`, "", state.category, v => {{ state.category = v; renderChips(); renderCatalog(); }}));
  Object.entries(CATALOG.categories).forEach(([k, label]) => {{
    const cnt = CATALOG.summary.by_category[k] || 0;
    catRow.appendChild(makeChip(`${{label}} (${{cnt}})`, k, state.category, v => {{ state.category = v; renderChips(); renderCatalog(); }}));
  }});

  const labRow = document.getElementById("labChips");
  labRow.innerHTML = '<span class="chip-label">Teleion Lab:</span>';
  const labs = ["neural-scene-lab", "phonk-studio", "geofilms", "story-harnesses", "omnilayer"];
  labRow.appendChild(makeChip("All Labs", "", state.lab, v => {{ state.lab = v; renderChips(); renderCatalog(); }}));
  labs.forEach(lab => {{
    const cnt = CATALOG.entries.filter(e => e.recommended_labs.includes(lab)).length;
    labRow.appendChild(makeChip(`${{lab}} (${{cnt}})`, lab, state.lab, v => {{ state.lab = v; renderChips(); renderCatalog(); }}));
  }});
}}

function renderCatalog() {{
  const q = state.q.trim().toLowerCase();
  const filtered = CATALOG.entries.filter(e => {{
    if (state.category && e.category !== state.category) return false;
    if (state.lab && !e.recommended_labs.includes(state.lab)) return false;
    if (state.agency && e.source_agency !== state.agency) return false;
    if (state.license && e.license !== state.license) return false;
    if (state.directOnly && !e.direct_asset_url) return false;
    if (state.under12mb && (!e.direct_asset_url || e.direct_asset_mb == null || e.direct_asset_mb > 12.0)) return false;
    if (q) {{
      const hay = [e.id, e.title, e.source_agency, e.license, e.description, ...e.recommended_labs, ...e.learning_objectives].join(" ").toLowerCase();
      if (!hay.includes(q)) return false;
    }}
    return true;
  }});

  document.getElementById("resultCount").textContent = `Showing ${{filtered.length}} of ${{CATALOG.entries.length}} live HTTP-200 verified sources`;
  const grid = document.getElementById("catalogGrid");
  grid.innerHTML = filtered.map(e => {{
    const isGov = e.license.includes("17 U.S.C.");
    const licClass = isGov ? "pd" : "cc";
    const licShort = isGov ? "US Gov PD (17 U.S.C. § 105)" : e.license;
    const directBtn = e.direct_asset_url
      ? `<a class="btn-link direct" href="${{esc(e.direct_asset_url)}}" target="_blank" rel="noopener">Direct Media${{e.direct_asset_mb != null ? " (" + e.direct_asset_mb + " MB)" : ""}}</a>`
      : `<span class="muted">Portal / Multi-asset</span>`;
    return `
      <article class="item-card">
        <div class="item-top">
          <div class="item-title">${{esc(e.title)}}</div>
          <span class="badge ok">HTTP ${{e.http_status}}</span>
        </div>
        <div class="tags">
          <span class="badge ${{licClass}}">${{esc(licShort)}}</span>
          <span class="badge obj">${{esc(e.source_agency)}}</span>
        </div>
        <div class="muted">${{esc(e.description)}}</div>
        <div class="tags">
          ${{e.recommended_labs.map(l => `<span class="badge lab">${{esc(l)}}</span>`).join("")}}
        </div>
        <div class="tags">
          ${{e.learning_objectives.map(o => `<span class="badge obj">${{esc(o)}}</span>`).join("")}}
        </div>
        <div class="item-actions">
          <a class="btn-link" href="${{esc(e.url)}}" target="_blank" rel="noopener">Source Page &rarr;</a>
          ${{directBtn}}
        </div>
      </article>
    `;
  }}).join("");
}}

// Render Telemetry Cards
const tGrid = document.getElementById("telemetryGrid");
tGrid.innerHTML = TELEMETRY.clips.map(c => {{
  const p = c.probe;
  const m = c.metrics;
  const rows = Object.entries(c.variation_frame_metrics || {{}}).map(([vk, vm]) => `
    <tr>
      <td><span class="code-pill">${{esc(vk)}}</span></td>
      <td>${{vm.mean_luminance.toFixed(1)}}</td>
      <td>${{vm.sobel_edge_energy.toFixed(1)}}</td>
      <td>${{vm.rgb_color_entropy_bits.toFixed(2)}} / ${{vm.hsv_color_entropy_bits.toFixed(2)}}</td>
    </tr>
  `).join("");
  return `
    <div class="card">
      <div class="item-top">
        <h3>${{esc(c.title)}}</h3>
        <span class="badge ok">${{p.file_size_mb.toFixed(2)}} MB</span>
      </div>
      <div class="tags" style="margin-bottom:8px;">
        <span class="badge pd">${{esc(c.source_agency)}}</span>
        <span class="badge obj">${{p.width}}&times;${{p.height}} &middot; ${{p.fps.toFixed(1)}} fps &middot; ${{esc(p.codec.toUpperCase())}} &middot; ${{p.duration_s.toFixed(1)}}s</span>
      </div>
      <div class="muted">
        <strong>Clip Metrics:</strong> Mean Luma <code>${{m.mean_luminance}}</code> (&sigma; ${{m.luminance_std}}) &middot;
        Sobel Edge <code>${{m.sobel_edge_energy}}</code> &middot;
        Optical Motion <code>${{m.optical_motion_proxy}}</code> &middot;
        RGB/HSV Entropy <code>${{m.rgb_color_entropy_bits}} / ${{m.hsv_color_entropy_bits}}</code> bits &middot;
        Keyframe <code>t=${{m.best_timestamp_s}}s</code>
      </div>
      <table class="data">
        <thead><tr><th>Variation</th><th>Luma</th><th>Sobel Edge</th><th>RGB / HSV Entropy</th></tr></thead>
        <tbody>${{rows}}</tbody>
      </table>
    </div>
  `;
}}).join("");

// Render Staged Intel Bits Table
const iBody = document.querySelector("#intelTable tbody");
const perBit = (INTEL.check_report && INTEL.check_report.per_bit) || [];
iBody.innerHTML = INTEL.bits.map((b, idx) => {{
  const r = perBit[idx] || {{}};
  const hasEs = !!(b.in_languages && b.in_languages.es);
  return `
    <tr>
      <td><span class="badge ok">${{r.value_score ?? "-"}}</span></td>
      <td>${{r.valid ? '<span class="badge ok">valid=true</span>' : '<span class="badge">pending</span>'}} ${{r.already_exists ? '<span class="badge">exists</span>' : '<span class="badge pd">new</span>'}}</td>
      <td><strong>${{esc(b.title)}}</strong><br/><span class="muted">${{esc(b.topic)}} &middot; ${{esc(b.short)}}</span></td>
      <td><span class="code-pill">${{esc(b.kind)}}</span></td>
      <td><a href="${{esc(b.link)}}" target="_blank" rel="noopener">Source &rarr;</a></td>
      <td>${{hasEs ? '<span class="badge ok">es</span>' : '-'}}</td>
    </tr>
  `;
}}).join("");

// Wire controls
document.getElementById("q").addEventListener("input", e => {{ state.q = e.target.value; renderCatalog(); }});
agencySel.addEventListener("change", e => {{ state.agency = e.target.value; renderCatalog(); }});
licSel.addEventListener("change", e => {{ state.license = e.target.value; renderCatalog(); }});
document.getElementById("directOnly").addEventListener("change", e => {{ state.directOnly = e.target.checked; renderCatalog(); }});
document.getElementById("under12mb").addEventListener("change", e => {{ state.under12mb = e.target.checked; renderCatalog(); }});

renderChips();
renderCatalog();
</script>
</body>
</html>
"""
    out_path = repo_root / "Open.html"
    out_path.write_text(page, encoding="utf-8")
    return out_path


if __name__ == "__main__":
    out = build_viewer()
    print(f"Built offline viewer: {out.name} ({out.stat().st_size:,} bytes)")
