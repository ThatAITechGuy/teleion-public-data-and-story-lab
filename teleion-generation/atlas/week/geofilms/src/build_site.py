"""Generate geofilms/index.html interactive documentary showcase from geofilms/board/manifest.json."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "board" / "manifest.json"
OUT = ROOT / "index.html"

TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark">
<title>Teleion Labs · GeoFilms Map-to-Ground Documentaries</title>
<style>
:root{--bg:#090d14;--panel:#111722;--rule:#273344;--ink:#faf6ea;--soft:#a7b5c6;--gold:#f5b041;--mint:#48d1b5;--mono:Menlo,"SF Mono",monospace}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.52 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
main{width:min(1480px,95%);margin:auto;padding:24px 6px 52px}
header,.row,.actions,.links,footer{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
header,.row,footer{justify-content:space-between}
header{border-bottom:1px solid var(--rule);padding-bottom:16px;margin-bottom:22px}
.brand,.tag,time{font:12px/1.4 var(--mono);text-transform:uppercase;letter-spacing:.09em}
.brand{font:700 14px -apple-system,sans-serif;letter-spacing:.14em}
.brand:before{content:'';display:inline-block;width:10px;height:10px;background:var(--gold);transform:rotate(45deg);margin:0 12px 1px 2px}
.tag{color:var(--soft)}
h1,h2,h3,p{margin:0}
h1,h2{font-family:Georgia,serif;font-weight:400;letter-spacing:-.035em;line-height:1.1}
h1{font-size:clamp(38px,4.5vw,66px)}h2{font-size:clamp(26px,3vw,40px)}
a{color:var(--gold);text-underline-offset:4px}
button,.btn{border:1px solid var(--rule);background:var(--panel);color:var(--ink);padding:9px 14px;border-radius:7px;font:14px/1.3 inherit;cursor:pointer;text-decoration:none}
button:hover,.btn:hover{border-color:var(--gold)}
.btn.primary{background:var(--gold);border-color:var(--gold);color:#141008;font-weight:650}
.tabs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:11px;margin:20px 0}
.tabs button{display:flex;align-items:center;gap:14px;padding:10px;text-align:left}
.tabs img{width:112px;aspect-ratio:16/9;object-fit:cover;border-radius:5px;flex-shrink:0}
.tabs button[aria-pressed=true]{background:#1b2330;border-color:var(--accent,var(--gold))}
.tabs small{display:block;font:12px/1.5 var(--mono);color:var(--soft);margin-top:3px}
.stage-grid{display:grid;grid-template-columns:minmax(0,2.35fr) minmax(310px,1fr);gap:18px;align-items:start}
.player-wrap{border:1px solid var(--rule);border-radius:10px;overflow:hidden;background:#05080d}
video{display:block;width:100%;aspect-ratio:16/9;background:#04070c}
.bar{padding:11px 16px;display:flex;align-items:center;justify-content:space-between;gap:10px;border-top:1px solid var(--rule);font:13px var(--mono);color:var(--soft)}
aside,.card{border:1px solid var(--rule);background:var(--panel);border-radius:10px;padding:20px}
aside h2{margin:8px 0 10px;font-size:28px}
aside p{color:#cfd9e4;margin-bottom:13px;font-size:15px}
.qa-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:14px 0}
.qa-box{background:#0b1019;border:1px solid #222e3e;border-radius:6px;padding:9px 11px}
.qa-box b{display:block;font:15px var(--mono);color:var(--ink)}
.qa-box span{font:11px var(--mono);color:var(--soft);text-transform:uppercase}
.beats{display:grid;grid-template-columns:repeat(auto-fit,minmax(265px,1fr));gap:14px;margin-top:18px}
.beat{background:var(--panel);border:1px solid var(--rule);border-radius:9px;overflow:hidden;cursor:pointer;transition:border-color .15s}
.beat:hover,.beat.active{border-color:var(--gold)}
.beat img{width:100%;aspect-ratio:16/9;object-fit:cover;display:block}
.beat .body{padding:14px}
.beat h3{font:600 17px/1.25 Georgia,serif;margin:5px 0 6px}
.beat p{font-size:13.5px;color:#bcc8d6;margin-bottom:7px}
.beat .src{font:11.5px/1.4 var(--mono);color:#87a2bd}
.sources{list-style:none;padding:0;margin:14px 0 0;display:grid;gap:8px}
.sources li{padding:10px 13px;background:#0c121b;border:1px solid #222f40;border-radius:7px;font-size:14px}
.sources a{display:block;font:12px var(--mono);margin-top:3px;word-break:break-all}
section{margin-top:30px;padding-top:24px;border-top:1px solid var(--rule)}
footer{margin-top:36px;padding-top:18px;border-top:1px solid var(--rule);color:var(--soft);font-size:14px}
@media(max-width:960px){.stage-grid{grid-template-columns:1fr}.tabs{grid-template-columns:1fr}}
</style>
</head>
<body>
<main>
<header>
  <span class="brand">Teleion Labs · GeoFilms</span>
  <div class="actions">
    <a class="btn" href="../publish/index.html">← Film Showcase</a>
    <a class="btn" href="../story_harnesses/index.html">Story Harnesses →</a>
    <a class="btn" href="source/broll-provenance.json" target="_blank">B-Roll Provenance JSON</a>
  </div>
</header>

<div class="row" style="margin-bottom:8px">
  <div>
    <span class="tag">Map-to-Ground Documentary Engine · USGS 3DEP + NASA + DVIDS</span>
    <h1 id="headline">GeoFilms Series</h1>
  </div>
  <span class="tag" id="coords"></span>
</div>

<nav class="tabs" id="tabs" aria-label="Select documentary"></nav>

<div class="stage-grid">
  <div>
    <div class="player-wrap">
      <video id="video" controls playsinline preload="metadata"></video>
      <div class="bar"><span id="location"></span><span id="timecode">00:00 / 00:30</span></div>
    </div>
    <p class="tag" style="margin-top:10px;text-transform:none;letter-spacing:0">
      Click any beat card below to jump directly to its timestamp. Turn on CC for synchronized narration captions.
    </p>
  </div>
  <aside>
    <span class="tag" id="eyebrow">1080p · 24 FPS · Stereo -16 LUFS</span>
    <h2 id="title"></h2>
    <p id="intro"></p>
    <div class="qa-grid" id="qa"></div>
    <div class="actions" style="margin-top:14px">
      <a class="btn primary" id="dl-mp4" target="_blank">Open MP4 ↗</a>
      <a class="btn" id="dl-srt" target="_blank">SRT</a>
      <a class="btn" id="dl-txt" target="_blank">Credits</a>
      <a class="btn" id="dl-qa" target="_blank">QA JSON</a>
    </div>
  </aside>
</div>

<section>
  <div class="row"><h2>Interactive Beat Sheet</h2><span class="tag">5-stage map-to-ground progression</span></div>
  <div class="beats" id="beats"></div>
</section>

<section>
  <div class="row"><h2>Narration &amp; Verified Primary Sources</h2><span class="tag">Public-domain U.S. government data</span></div>
  <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:18px;margin-top:16px">
    <div class="card">
      <span class="tag">Timed Documentary Narration</span>
      <div id="narration" style="margin-top:12px;display:grid;gap:12px"></div>
    </div>
    <div class="card">
      <span class="tag">Primary Source Attribution</span>
      <p id="extra" style="margin-top:10px;font-size:14px;color:#c2cfdc"></p>
      <ul class="sources" id="sources"></ul>
    </div>
  </div>
</section>

<footer>
  <span>Teleion Labs · Reusable Three.js 3DEP DEM + USGS Imagery + NASA/DVIDS Map-to-Ground Engine</span>
  <span>All elevation, satellite, and archival B-roll sources are U.S. public-domain records.</span>
</footer>
</main>
<script>
const FILMS = @@DATA@@;
const $ = id => document.getElementById(id);
const vid = $('video');
let cur = 0;

function loadFilm(idx) {
  cur = idx;
  const f = FILMS[idx];
  document.documentElement.style.setProperty('--accent', f.accent);
  Array.from($('tabs').children).forEach((b, i) => b.setAttribute('aria-pressed', String(i === idx)));
  $('headline').textContent = f.name;
  $('coords').textContent = f.coords;
  $('location').textContent = f.location;
  $('title').textContent = f.title;
  $('intro').textContent = f.intro;
  $('extra').textContent = f.extra;

  vid.pause();
  vid.replaceChildren();
  vid.src = 'films/' + f.file + '.mp4';
  vid.poster = 'films/' + f.file + '-cover.jpg';
  if (f.captions) {
    const tr = document.createElement('track');
    tr.kind = 'captions'; tr.srclang = 'en'; tr.label = 'English'; tr.src = f.captions;
    vid.appendChild(tr);
  }
  vid.load();

  $('dl-mp4').href = 'films/' + f.file + '.mp4';
  $('dl-srt').href = 'films/' + f.file + '.en.srt';
  $('dl-txt').href = 'films/' + f.file + '.txt';
  $('dl-qa').href = 'films/' + f.file + '.qa.json';

  const q = f.qa || {};
  const mb = f.bytes ? (f.bytes / 1e6).toFixed(2) + ' MB' : '—';
  $('qa').innerHTML = [
    ['File Size', mb],
    ['Loudness', q.loudness_lufs ? q.loudness_lufs + ' LUFS' : '—'],
    ['True Peak', q.true_peak_dbtp ? q.true_peak_dbtp + ' dBTP' : '—'],
    ['Frames', q.frame_count ? q.frame_count + ' @ 24fps' : '720 @ 24fps']
  ].map(([k, v]) => `<div class="qa-box"><span>${k}</span><b>${v}</b></div>`).join('');

  $('beats').innerHTML = f.boards.map((b, i) => `
    <article class="beat" data-in="${b.in_s}" data-idx="${i}">
      <img src="${b.image}" alt="${b.label}">
      <div class="body">
        <div class="row"><span class="tag">${b.at}</span><span class="tag" style="color:${f.accent}">${b.date}</span></div>
        <h3>${b.headline}</h3>
        <p>${b.subline}</p>
        <div class="src">${b.source}</div>
      </div>
    </article>`).join('');
  Array.from($('beats').children).forEach(card => {
    card.onclick = () => {
      vid.currentTime = parseFloat(card.dataset.in) + 0.05;
      vid.play().catch(() => {});
    };
  });

  $('narration').innerHTML = f.narration.map(n => `
    <div style="border-left:3px solid ${f.accent};padding-left:12px">
      <div class="tag">00:${String(Math.floor(n.start)).padStart(2, '0')}</div>
      <div style="font-family:Georgia,serif;font-size:16px;margin-top:2px">“${n.text}”</div>
    </div>`).join('');

  $('sources').innerHTML = f.sources.map(s => `
    <li><strong>${s.label}</strong><a href="${s.url}" target="_blank" rel="noreferrer">${s.url}</a></li>`).join('');
}

vid.ontimeupdate = () => {
  const f = FILMS[cur];
  const t = vid.currentTime || 0;
  $('timecode').textContent = `00:${String(Math.floor(t)).padStart(2,'0')} / 00:${String(f.duration).padStart(2,'0')}`;
  Array.from($('beats').children).forEach((el, i) => {
    const b = f.boards[i];
    el.classList.toggle('active', b && t >= b.in_s && t < b.out_s);
  });
};

FILMS.forEach((f, i) => {
  const btn = document.createElement('button');
  btn.innerHTML = `<img src="films/${f.file}-cover.jpg" alt=""><div><strong>${f.name}</strong><small>${f.coords} · ${f.duration}s</small></div>`;
  btn.onclick = () => { loadFilm(i); history.replaceState(null, '', '#' + f.slug); };
  $('tabs').appendChild(btn);
});

const startIdx = Math.max(0, FILMS.findIndex(f => f.slug === location.hash.slice(1)));
loadFilm(startIdx);
</script>
</body>
</html>
"""

def build():
    data = json.loads(MANIFEST.read_text())
    html = TEMPLATE.replace("@@DATA@@", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    OUT.write_text(html)
    print(f"Built {OUT} with {len(data)} GeoFilms")

if __name__ == "__main__":
    build()
