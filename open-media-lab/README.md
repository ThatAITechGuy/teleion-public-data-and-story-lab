# Teleion Open Media Lab

Live-verified US Federal Government public-domain (`17 U.S.C. § 105`) and open-license (`CC0`, `CC-BY 3.0/4.0`, Prelinger Public Domain, Xiph.org Derf) video catalog, visual telemetry harness, and real multi-variation shader rendering testbench.

## Quick Start

```bash
# 1. Open the zero-dependency offline catalog & lab workbench
open Open.html

# 2. Re-verify all 47 live HTTP-200 public-domain & open-source video endpoints
python3 tools/scout_catalog.py

# 3. Run cap-enforced download, telemetry extraction, and multi-variation rendering
python3 tools/media_lab_runner.py \
  --ids nasa-iss-earth-views-2019,usgs-kilauea-lava-churning,xiph-derf-bus-qcif-15fps \
  --max-clip-mb 12 \
  --max-total-download-mb 25

# 4. Rebuild offline interactive HTML viewer
python3 tools/build_viewer.py

# 5. Validate staged Intel bit drafts against non-saving POST /bits/check
python3 tools/validate_intel_bits.py

# 6. Run full unit test suite (zero third-party Python dependencies)
python3 -m unittest -v tests/test_open_media_lab.py
```

## Key Deliverables

- **`catalog/open_video_catalog.json` & `catalog/OPEN_MEDIA_CATALOG.md`** — 47 live-verified HTTP-200 video sources (34 with verified HTTP-200 direct media assets) across 6 research categories: Earth & Space Optics, Water/Bioluminescence & Fluid Physics, Lava/Terrain & Volcanology, Wildlife & Organic Motion, 3D Ground-Truth & Codec Benchmarks, and Historical/Archival Film.
- **`tools/media_lab_runner.py`** — Zero-dependency Python 3 + FFmpeg/FFprobe harness enforcing strict license allowlisting and per-clip (`<= 12 MB`) / total (`<= 25 MB`) download caps, extracting Rec.709 luminance, 3×3 Sobel edge energy, inter-frame optical motion proxy, and RGB/HSV Shannon color entropy, and rendering 5 synchronized looks (*Original Reference*, *Bioluminescent Night Caustics*, *35mm Kodak Cinema Grade*, *Thermal + Sobel Edge Telemetry*, *Pseudo-Stereo Red-Cyan Anaglyph Parallax*).
- **`outputs/gov_media_variations_contact_sheet.png`** — High-resolution 3×5 visual comparison matrix across 3 real downloaded public-domain clips (NASA ISS Earth Views, USGS Kīlauea Lava Churning, Xiph.org Derf Uncompressed Y4M Bus).
- **`outputs/Gov-Open-Media-Variations-Showcase.mp4`** — Compact 1280×720 H.264 2×3 animated showcase clip (`2.92 MB`, `<= 8 MB`, `0.0s` black frames verified via FFmpeg `blackdetect`).
- **`outputs/story_ingest_demo/`** — Cross-lab `article-to-story` ingestion run on live NASA SVS #3827 (*Perpetual Ocean*), `8/8` claims source-anchored (`all_passed: true`).
- **`Open.html`** — Zero-dependency offline searchable explorer filtering all 47 verified sources by category, agency, license, and target Teleion lab (`neural-scene-lab`, `phonk-studio`, `geofilms`, `story-harnesses`, `omnilayer`).
- **`intel/open_media_bits_draft.json`** — 8 staged high-value Teleion Intel Bit drafts validated against non-saving `POST https://intel.teleionlabs.com/bits/check` (`8/8 valid=True`, `0 already_exists`, `avg value_score = 89.88`).

## License & Compliance Guardrails

- **Strict License Allowlist:** Only US Federal Government Public Domain (`17 U.S.C. § 105`), `CC0 1.0 Universal`, `CC-BY 3.0/4.0`, Prelinger Public Domain, and Xiph.org Open Research Test Media are permitted.
- **Disk Hygiene:** Raw downloaded clips stay under `fetched_sources/` (`<= 12 MB` per clip, `<= 25 MB` cumulative) and temporary frames are cleaned up automatically via `tempfile.TemporaryDirectory`.
- **Zero PII / Zero Secrets / Zero Hardcoded Home Paths:** Verified clean against `sanitizer.py --strict-paths`.
