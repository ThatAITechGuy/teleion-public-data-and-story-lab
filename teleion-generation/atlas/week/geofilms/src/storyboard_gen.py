#!/usr/bin/env python3
"""storyboard_gen.py — Reusable Map-to-Ground Geofilm Storyboard Generator.

Generates schema-validated story.json specs (validated against story-harnesses/story_schema.json
and validate_story.py anti-date-conflation rules), CSV shot lists, SRT/VTT captions,
extracted keyframe boards, and the interactive geofilms/index.html screening & storyboard hub.
"""
from __future__ import annotations

import csv
import html
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
WEEK = ROOT.parent
HARNESS_DIR = WEEK / "story-harnesses"
sys.path.insert(0, str(HARNESS_DIR))

from story_core import (  # noqa: E402
    STYLE_META,
    assign_contiguous_timings,
    compute_visual_mix,
    export_csv,
    export_html,
    export_srt,
    export_vtt,
    fmt_tc,
    utc_now_iso,
)
from validate_story import validate_story  # noqa: E402

FFMPEG = "/opt/homebrew/bin/ffmpeg"


def build_geofilm_specs() -> List[Dict[str, Any]]:
    """Return the 3 complete, date-locked Map-to-Ground Geofilm story specs."""
    specs: List[Dict[str, Any]] = []

    # 1. LAKE MEAD
    lake_beats = [
        {
            "beat_id": "b01_hook",
            "act": "hook",
            "title": "The Mineral Ring",
            "duration_s": 5.0,
            "visual_style": "motion_plate",
            "transition_in": "fade_in",
            "camera_move": "Slow dramatic push-in over canyon shoreline silhouette with serif hook question.",
            "visual_prompt": "High-contrast Lake Mead canyon bathtub ring opening plate with coordinate ticker 36.069°N, 114.735°W.",
            "on_screen_label": "LAKE MEAD · NV / AZ · NASA & USGS RECORDS (2000–2022)",
            "narration": "Look at the pale mineral ring etched into Nevada's canyon rock. Where did half of America's largest reservoir go?",
            "audio_cue": {"music_mood": "Sparse low pulse with desert resonance", "sfx": "Soft sub-bass drop on question reveal", "voice_pacing": "hook_crisp"},
            "citation": {
                "source_url": "https://science.nasa.gov/earth/earth-observatory/lake-mead-keeps-dropping-150111/",
                "captured_date": "2000..2022",
                "attribution": "NASA Earth Observatory / USGS Landsat & USBR",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b02_us_map",
            "act": "setup",
            "title": "3D US Locator Dive",
            "duration_s": 5.5,
            "visual_style": "3d_map",
            "transition_in": "map_dive",
            "camera_move": "Tilted 3D extruded United States county relief diving onto Nevada-Arizona border beacon.",
            "visual_prompt": "3D extruded US county relief map (Census 2023 boundaries) spotlighting Lake Mead on the Colorado River.",
            "on_screen_label": "3D US LOCATOR · U.S. CENSUS 2023 BOUNDARIES · 36.069°N, 114.735°W",
            "narration": "Start at continental scale. Lake Mead sits where the Colorado River meets the Nevada-Arizona border.",
            "audio_cue": {"music_mood": "Warm harmonic bed enters behind narration", "sfx": "Airy map-sweep whoosh and location ping", "voice_pacing": "measured"},
            "citation": {
                "source_url": "https://www.census.gov/geographies/mapping-files/2023/geo/carto-boundary-file.html",
                "captured_date": "2023",
                "attribution": "U.S. Census Bureau Cartographic Boundaries (2023)",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b03_usgs_regional",
            "act": "setup",
            "title": "USGS Regional Descent",
            "duration_s": 5.0,
            "visual_style": "usgs_zoom",
            "transition_in": "map_dive",
            "camera_move": "Continuous log-scale aerial descent through USGS NAIP/3DEP spans 1,980 km -> 481 km -> 140 km.",
            "visual_prompt": "Multi-scale USGS NAIP imagery hillshaded with 3DEP Float32 elevation across the Colorado Plateau.",
            "on_screen_label": "USGS NATIONAL MAP (NAIP/3DEP) · COMPOSITE SERVICE MOSAIC · NOT SINGLE-DAY",
            "narration": "Drop from nineteen hundred kilometers down through the Colorado Plateau into the Black Canyon basin.",
            "audio_cue": {"music_mood": "Steady pulsing strings as altitude drops", "sfx": "Filtered altitude descent sweep", "voice_pacing": "measured"},
            "citation": {
                "source_url": "https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer",
                "captured_date": "composite-service-no-single-capture-date",
                "attribution": "USGS The National Map (NAIP Imagery + 3DEP Elevation)",
                "date_lock_note": "USGS National Map is a multi-date service mosaic, separate from single-day Landsat passes.",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b04_usgs_3d_terrain",
            "act": "evidence",
            "title": "3D Canyon Terrain Relief",
            "duration_s": 5.0,
            "visual_style": "usgs_zoom",
            "transition_in": "push_in",
            "camera_move": "Tilted 3D terrain orbit gliding over 3DEP elevation model (38 km -> 6.2 km span).",
            "visual_prompt": "3D perspective heightfield draped with NAIP orthophoto over Boulder Basin and Hoover Dam canyon walls.",
            "on_screen_label": "USGS 3DEP 3D TERRAIN · COMPOSITE SERVICE MOSAIC · 6.2 KM SPAN",
            "narration": "At six kilometers across, every cove and dry tributary arm stands out in three-dimensional elevation.",
            "audio_cue": {"music_mood": "Deep cinematic brass warmth beneath texture", "sfx": "Subtle canyon wind swell", "voice_pacing": "measured"},
            "citation": {
                "source_url": "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer",
                "captured_date": "composite-service-no-single-capture-date",
                "attribution": "USGS 3DEP 3D Elevation Program + NAIP",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b05_landsat_wipe",
            "act": "escalation",
            "title": "Landsat 2000 vs 2022 Wipe",
            "duration_s": 6.0,
            "visual_style": "satellite",
            "transition_in": "wipe_compare",
            "camera_move": "Animated vertical wipe sweeping from Landsat 7 (Jul 6, 2000) to Landsat 9 (Jul 3, 2022).",
            "visual_prompt": "Registered Landsat 7 (2000-07-06) and Landsat 9 (2022-07-03) natural-color comparison showing shoreline retreat.",
            "on_screen_label": "NASA LANDSAT 7 (2000-07-06) → LANDSAT 9 (2022-07-03) · 27% CAPACITY",
            "narration": "Compare July 2000 to July 2022. Water fell to twenty-seven percent of capacity—its lowest since 1937.",
            "audio_cue": {"music_mood": "Rhythmic urgency builds cleanly across wipe", "sfx": "Mechanical optical wipe sweep", "voice_pacing": "building"},
            "citation": {
                "source_url": "https://science.nasa.gov/earth/earth-observatory/lake-mead-keeps-dropping-150111/",
                "captured_date": "2000-07-06..2022-07-03",
                "attribution": "NASA Earth Observatory / Lauren Dauphin (USGS Landsat 7 & 9)",
                "date_lock_note": "Dated single-day Landsat acquisitions (July 6, 2000 and July 3, 2022), distinct from composite USGS basemap.",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b06_svs_timelapse",
            "act": "evidence",
            "title": "40-Year Landsat Time Series",
            "duration_s": 5.5,
            "visual_style": "satellite",
            "transition_in": "crossfade",
            "camera_move": "Full-frame NASA SVS 15010 multi-decade Landsat sequence playback with telemetry frame.",
            "visual_prompt": "NASA SVS #15010 Lake Mead Recedes 40-year Landsat time series showing progressive basin contraction.",
            "on_screen_label": "NASA SVS 15010 · 1984–2024+ LANDSAT TIME SERIES (PUBLISHED 2026-04-28)",
            "narration": "Forty years of Landsat imagery trace the shoreline pulling inward across decades of Western drought.",
            "audio_cue": {"music_mood": "Evolving synth pulse tracking multi-year cadence", "sfx": "Soft time-series shutter ticks", "voice_pacing": "measured"},
            "citation": {
                "source_url": "https://svs.gsfc.nasa.gov/15010/",
                "captured_date": "1984..2024",
                "attribution": "NASA Scientific Visualization Studio (#15010) / USGS Landsat",
                "date_lock_note": "40-year Landsat archive sequence (1984–2024+) distinct from single-day 2000/2022 stills.",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b07_ground_photo",
            "act": "turn",
            "title": "Ground Shoreline Proof",
            "duration_s": 4.5,
            "visual_style": "photo",
            "transition_in": "match_cut",
            "camera_move": "Gentle parallax push-in across USGS ground photo with Hoover Dam elevation gauge.",
            "visual_prompt": "USGS shoreline photograph of Lake Mead mineralized bathtub ring paired with 1,220 ft vs 1,041.3 ft USBR gauge.",
            "on_screen_label": "USGS GROUND PHOTO (LAKE MEAD) · USBR ELEVATION 1,041.3 FT (2022-07-18)",
            "narration": "On the ground, that drop leaves a bleached band—from twelve twenty feet full down to one thousand forty-one.",
            "audio_cue": {"music_mood": "Intimate felt piano and warm air bed", "sfx": "Soft desert air wash", "voice_pacing": "reflective"},
            "citation": {
                "source_url": "https://www.usgs.gov/media/images/lake-mead-1",
                "captured_date": "2022-07-18",
                "attribution": "U.S. Geological Survey photo; Bureau of Reclamation elevation (Jul 18, 2022)",
                "date_lock_note": "Ground shoreline view paired with USBR July 18, 2022 reading, separated from 1984–2024 timelapse.",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b08_synthesis",
            "act": "synthesis",
            "title": "Verified Dates & Credits",
            "duration_s": 3.5,
            "visual_style": "diagram_plate",
            "transition_in": "crossfade",
            "camera_move": "Clean hold assembling date-locked source ledger.",
            "visual_prompt": "Teleion closing citation plate listing Census 2023, USGS NAIP/3DEP composite, NASA Landsat 2000/2021/2022, SVS 15010, USGS photo.",
            "on_screen_label": "VERIFIED SOURCES · LAKE MEAD · 2000–2022 & 1984–2026 LEDGER",
            "narration": "Every zoom layer, satellite pass, and ground frame stays dated—so you see the whole basin clearly.",
            "audio_cue": {"music_mood": "Resolving major-ninth chord fading cleanly", "sfx": "Soft glass chime", "voice_pacing": "emphatic"},
            "citation": {
                "source_url": "https://science.nasa.gov/earth/earth-observatory/lake-mead-keeps-dropping-150111/",
                "captured_date": "2022-07-22",
                "attribution": "Teleion Labs Geography Series · Public-domain NASA/USGS/Census sources",
            },
            "factual_status": "quoted_primary",
        },
    ]
    assign_contiguous_timings(lake_beats)
    specs.append({
        "schema_version": "1.0.0",
        "story_id": "geofilm-lake-mead",
        "harness": "map-to-ground",
        "title": "Lake Mead: From Orbit to the Bathtub Ring",
        "subtitle": "Map-to-ground visual investigation of America's largest reservoir across 3D US relief, 5 USGS zoom scales, Landsat comparisons, and shoreline proof.",
        "created_at": utc_now_iso(),
        "aspect_ratio": "16:9",
        "duration_target_s": round(lake_beats[-1]["end_s"], 1),
        "source": {
            "title": "Lake Mead Keeps Dropping & Lake Mead Recedes",
            "author": "NASA Earth Observatory, NASA SVS #15010, USGS & USBR",
            "source_type": "geofilm_dossier",
            "source_url": "https://science.nasa.gov/earth/earth-observatory/lake-mead-keeps-dropping-150111/",
            "published_date": "2022-07-22",
            "captured_date": "2000-07-06..2022-07-03",
            "location_callout": "Lake Mead, Nevada / Arizona · 36.069°N, 114.735°W",
            "license_or_terms": "Public-domain NASA, USGS, USBR, and U.S. Census sources; credit describes source data with no agency endorsement.",
        },
        "hook": {
            "question_or_claim": "Where did half of America's largest reservoir go?",
            "hook_type": "question",
            "opening_visual": lake_beats[0]["visual_prompt"],
            "duration_s": lake_beats[0]["duration_s"],
            "payoff_beat_id": "b07_ground_photo",
        },
        "visual_mix_plan": compute_visual_mix(
            lake_beats,
            "Transitions seamlessly from hook plate -> 3D US county locator -> 5-scale USGS NAIP/3DEP zoom & 3D terrain -> Landsat wipe & 40-yr timelapse -> USGS ground photo -> citation ledger.",
        ),
        "timeline_notes": [
            "USGS National Map NAIP/3DEP tiles are explicitly marked as composite service mosaics (not single-day captures).",
            "Landsat single-day passes (2000-07-06, 2021-07-08, 2022-07-03) and SVS 15010 (1984–2024+) carry separate onscreen labels.",
            "Hoover Dam water elevation (1,041.30 ft / 317.4 m, 27% capacity) is anchored to USBR July 18, 2022 measurement.",
        ],
        "beats": lake_beats,
    })

    # 2. PORT OF LONG BEACH
    port_beats = [
        {
            "beat_id": "b01_hook",
            "act": "hook",
            "title": "White Specks Offshore",
            "duration_s": 5.0,
            "visual_style": "motion_plate",
            "transition_in": "fade_in",
            "camera_move": "Kinetic zoom over Landsat 8 coastal waters highlighting anchored ship silhouettes.",
            "visual_prompt": "Editorial question hook over San Pedro Bay ship queue with coordinate ticker 33.750°N, 118.201°W.",
            "on_screen_label": "PORT OF LONG BEACH · CA · NASA OCT 10, 2021 / CBP AUG 4, 2021",
            "narration": "Count the white specks outside Southern California's breakwater. Why were seventy cargo ships parked at sea?",
            "audio_cue": {"music_mood": "Taut maritime synth pulse with deep hull resonance", "sfx": "Soft radar ping and sub drop", "voice_pacing": "hook_crisp"},
            "citation": {
                "source_url": "https://science.nasa.gov/earth/earth-observatory/waiting-to-unload-148956/",
                "captured_date": "2021-10-10",
                "attribution": "NASA Earth Observatory (#148956) / Landsat 8 OLI",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b02_us_map",
            "act": "setup",
            "title": "3D US Pacific Gateway",
            "duration_s": 5.5,
            "visual_style": "3d_map",
            "transition_in": "map_dive",
            "camera_move": "3D extruded US county map sweeping west toward Los Angeles and Long Beach coast.",
            "visual_prompt": "3D extruded US county relief map highlighting Southern California's San Pedro Bay port complex.",
            "on_screen_label": "3D US LOCATOR · U.S. CENSUS 2023 BOUNDARIES · 33.750°N, 118.201°W",
            "narration": "Follow the Pacific trade gateway to San Pedro Bay, home to the two busiest container ports in America.",
            "audio_cue": {"music_mood": "Forward rhythmic pulse enters cleanly", "sfx": "Oceanic sweep and location lock", "voice_pacing": "measured"},
            "citation": {
                "source_url": "https://www.census.gov/geographies/mapping-files/2023/geo/carto-boundary-file.html",
                "captured_date": "2023",
                "attribution": "U.S. Census Bureau Cartographic Boundaries (2023)",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b03_usgs_regional",
            "act": "setup",
            "title": "USGS Coastline Descent",
            "duration_s": 5.0,
            "visual_style": "usgs_zoom",
            "transition_in": "map_dive",
            "camera_move": "Continuous multi-scale aerial zoom across USGS NAIP/3DEP spans 1,980 km -> 448 km -> 96 km.",
            "visual_prompt": "Nested USGS NAIP imagery + 3DEP hillshade dropping from Southwest coast into Los Angeles basin.",
            "on_screen_label": "USGS NATIONAL MAP (NAIP/3DEP) · COMPOSITE SERVICE MOSAIC · NOT SINGLE-DAY",
            "narration": "Descend from the Southwest coastline into the Los Angeles basin and the outer harbor breakwater.",
            "audio_cue": {"music_mood": "Crisp percussive pulse with shimmering pad", "sfx": "Altitude descent whoosh", "voice_pacing": "measured"},
            "citation": {
                "source_url": "https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer",
                "captured_date": "composite-service-no-single-capture-date",
                "attribution": "USGS The National Map (NAIP Imagery + 3DEP Elevation)",
                "date_lock_note": "USGS National Map is a multi-date service mosaic, separate from October 10, 2021 satellite queue.",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b04_usgs_3d_terminal",
            "act": "evidence",
            "title": "3D Container Piers",
            "duration_s": 5.0,
            "visual_style": "usgs_zoom",
            "transition_in": "push_in",
            "camera_move": "3D perspective glide over Port of Long Beach piers (15.4 km -> 4.85 km span).",
            "visual_prompt": "Tilted 3D USGS NAIP/3DEP perspective view over Long Beach container terminals, bridges, and channels.",
            "on_screen_label": "USGS 3DEP / NAIP · COMPOSITE SERVICE MOSAIC · 4.85 KM TERMINAL SPAN",
            "narration": "At under five kilometers wide, piers, rail yards, and container stacks resolve like a circuit board.",
            "audio_cue": {"music_mood": "Tight geometric synth texture", "sfx": "Subtle harbor hum", "voice_pacing": "measured"},
            "citation": {
                "source_url": "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer",
                "captured_date": "composite-service-no-single-capture-date",
                "attribution": "USGS 3DEP 3D Elevation Program + NAIP",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b05_landsat_queue",
            "act": "escalation",
            "title": "Landsat 8 Ship Queue",
            "duration_s": 5.5,
            "visual_style": "satellite",
            "transition_in": "match_cut",
            "camera_move": "Optical zoom into Landsat 8 OLI frame tracing anchored ships outside the breakwater.",
            "visual_prompt": "NASA Earth Observatory Landsat 8 OLI image (Oct 10, 2021) showing dozens of vessels waiting off San Pedro Bay.",
            "on_screen_label": "NASA LANDSAT 8 OLI · CAPTURED 2021-10-10 · SAN PEDRO BAY QUEUE",
            "narration": "On October tenth, 2021, Landsat 8 photographed dozens of container ships anchored across San Pedro Bay.",
            "audio_cue": {"music_mood": "Tension rises with sonar-like harmonic pings", "sfx": "Optical shutter & subtle ship horn swell", "voice_pacing": "building"},
            "citation": {
                "source_url": "https://science.nasa.gov/earth/earth-observatory/waiting-to-unload-148956/",
                "captured_date": "2021-10-10",
                "attribution": "NASA Earth Observatory (#148956) / USGS Landsat 8",
                "date_lock_note": "Single-day October 10, 2021 Landsat 8 acquisition, distinct from composite USGS basemap.",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b06_aster_multispectral",
            "act": "evidence",
            "title": "Terra ASTER 70+ Ships",
            "duration_s": 5.0,
            "visual_style": "satellite",
            "transition_in": "wipe_compare",
            "camera_move": "Animated wipe into NASA Terra ASTER false-color view zooming across anchorage rings.",
            "visual_prompt": "NASA/JPL Terra ASTER PIA24902 (Oct 10, 2021) showing over 70 vessels queued outside LA/Long Beach.",
            "on_screen_label": "NASA TERRA ASTER (PIA24902) · CAPTURED 2021-10-10 · 70+ SHIPS",
            "narration": "That same day, NASA's ASTER sensor mapped more than seventy vessels waiting for berth space and cranes.",
            "audio_cue": {"music_mood": "Crisp electronic telemetry arpeggio", "sfx": "Clean spectral wipe sweep", "voice_pacing": "measured"},
            "citation": {
                "source_url": "https://science.nasa.gov/photojournal/backup-at-ports-of-la-and-long-beach/",
                "captured_date": "2021-10-10",
                "attribution": "NASA/METI/AIST/Japan Space Systems & U.S./Japan ASTER Science Team (PIA24902)",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b07_dvids_broll",
            "act": "turn",
            "title": "Gantry Cranes Ground B-Roll",
            "duration_s": 5.5,
            "visual_style": "b_roll",
            "transition_in": "cut",
            "camera_move": "Direct cut to stabilized 1080p CBP/DVIDS dockside B-roll with unmistakable date-lock badge.",
            "visual_prompt": "Real public-domain DVIDS B-roll (ID 822461, filmed Aug 4, 2021) of container ships and cranes unloading at Long Beach.",
            "on_screen_label": "GROUND B-ROLL · FILMED 2021-08-04 · CBP/DVIDS 822461 (2 MOS BEFORE OCT QUEUE)",
            "narration": "On the docks—filmed two months earlier in August 2021—gantry cranes hoist steel boxes nonstop from deck to truck.",
            "audio_cue": {"music_mood": "Groove settles into warm industrial percussion", "sfx": "Low port machinery texture", "voice_pacing": "emphatic"},
            "citation": {
                "source_url": "https://www.dvidshub.net/video/822461/b-roll-long-beach-sea-port",
                "captured_date": "2021-08-04",
                "attribution": "Mani Albrecht, U.S. Customs and Border Protection, via DVIDS (ID 822461)",
                "date_lock_note": "Ground B-roll filmed August 4, 2021—explicitly labeled two months earlier than October 10, 2021 satellite queue so dates are never conflated.",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b08_synthesis",
            "act": "synthesis",
            "title": "Verified Dates & Credits",
            "duration_s": 3.5,
            "visual_style": "diagram_plate",
            "transition_in": "crossfade",
            "camera_move": "Clean editorial hold showing full date-locked timeline and credits.",
            "visual_prompt": "Closing card contrasting August 4, 2021 B-roll and October 10, 2021 Landsat/ASTER captures with full source links.",
            "on_screen_label": "VERIFIED SOURCES · PORT OF LONG BEACH · 2021 ARCHIVE LEDGER",
            "narration": "Orbit shows the queue; the dock shows the bottleneck—each frame locked to its own date.",
            "audio_cue": {"music_mood": "Resolved warm chord fading cleanly", "sfx": "Soft closing resonance", "voice_pacing": "reflective"},
            "citation": {
                "source_url": "https://science.nasa.gov/earth/earth-observatory/waiting-to-unload-148956/",
                "captured_date": "2021-10-15",
                "attribution": "Teleion Labs Geography Series · NASA, USGS, Census, CBP/DVIDS (no DoD endorsement)",
            },
            "factual_status": "quoted_primary",
        },
    ]
    assign_contiguous_timings(port_beats)
    specs.append({
        "schema_version": "1.0.0",
        "story_id": "geofilm-long-beach-port",
        "harness": "map-to-ground",
        "title": "Port of Long Beach: Seventy Ships Waiting",
        "subtitle": "Map-to-ground breakdown transitioning from 3D US relief and 5 USGS scales to October 2021 NASA ship-queue imagery and August 2021 CBP dockside B-roll.",
        "created_at": utc_now_iso(),
        "aspect_ratio": "16:9",
        "duration_target_s": round(port_beats[-1]["end_s"], 1),
        "source": {
            "title": "Waiting to Unload & Long Beach Sea Port B-Roll",
            "author": "NASA Earth Observatory, NASA/JPL ASTER, USGS, CBP via DVIDS",
            "source_type": "geofilm_dossier",
            "source_url": "https://science.nasa.gov/earth/earth-observatory/waiting-to-unload-148956/",
            "published_date": "2021-10-15",
            "captured_date": "2021-08-04..2021-10-10",
            "location_callout": "Port of Long Beach, California · 33.750°N, 118.201°W",
            "license_or_terms": "Public-domain NASA, USGS, Census, and CBP/DVIDS media; DoD visual information does not imply endorsement.",
        },
        "hook": {
            "question_or_claim": "Why were seventy cargo ships parked outside Southern California's breakwater?",
            "hook_type": "question",
            "opening_visual": port_beats[0]["visual_prompt"],
            "duration_s": port_beats[0]["duration_s"],
            "payoff_beat_id": "b07_dvids_broll",
        },
        "visual_mix_plan": compute_visual_mix(
            port_beats,
            "Combines hook plate -> 3D US locator -> 5-scale USGS NAIP/3DEP zoom & 3D piers -> Oct 2021 Landsat & ASTER satellite -> Aug 2021 DVIDS ground B-roll -> citation ledger.",
        ),
        "timeline_notes": [
            "DVIDS B-roll (ID 822461, Aug 4, 2021) was filmed two months BEFORE the Oct 10, 2021 Landsat 8 and Terra ASTER ship-queue captures; both dates are locked onscreen.",
            "USGS National Map tiles are labeled as composite service mosaics (not single-day captures).",
        ],
        "beats": port_beats,
    })

    # 3. CHICAGO HARBOR LOCK
    lock_beats = [
        {
            "beat_id": "b01_hook",
            "act": "hook",
            "title": "The Narrow Gate",
            "duration_s": 5.0,
            "visual_style": "motion_plate",
            "transition_in": "fade_in",
            "camera_move": "Smooth dramatic push over Chicago shoreline mouth with hook title card.",
            "visual_prompt": "Opening question plate over Lake Michigan / Chicago River gateway with coordinate ticker 41.8884°N, 87.6064°W.",
            "on_screen_label": "CHICAGO HARBOR LOCK · IL · ISS 2014 / USACE OPENING DAY 2026",
            "narration": "One narrow chamber separates Lake Michigan from downtown Chicago. What happens the morning its gates swing open?",
            "audio_cue": {"music_mood": "Crisp architectural synth pulse over subtle water tone", "sfx": "Deep steel-gate resonance", "voice_pacing": "hook_crisp"},
            "citation": {
                "source_url": "https://www.dvidshub.net/video/1002692/chicago-harbor-lock-opening-day-2026",
                "captured_date": "2014..2026",
                "attribution": "NASA ISS Expedition 41 (2014) & USACE Chicago District via DVIDS (2026)",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b02_us_map",
            "act": "setup",
            "title": "3D Great Lakes Locator",
            "duration_s": 5.5,
            "visual_style": "3d_map",
            "transition_in": "map_dive",
            "camera_move": "3D extruded US county map sweeping cleanly toward Lake Michigan and Chicago's Loop.",
            "visual_prompt": "3D extruded US county relief map highlighting Cook County and the Chicago River mouth.",
            "on_screen_label": "3D US LOCATOR · U.S. CENSUS 2023 BOUNDARIES · 41.8884°N, 87.6064°W",
            "narration": "Zero in on the southwestern edge of Lake Michigan, where Great Lakes shipping meets the Chicago River.",
            "audio_cue": {"music_mood": "Warm rhythmic momentum builds", "sfx": "Airy map zoom and beacon tick", "voice_pacing": "measured"},
            "citation": {
                "source_url": "https://www.census.gov/geographies/mapping-files/2023/geo/carto-boundary-file.html",
                "captured_date": "2023",
                "attribution": "U.S. Census Bureau Cartographic Boundaries (2023)",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b03_usgs_regional",
            "act": "setup",
            "title": "USGS Midwest Descent",
            "duration_s": 5.0,
            "visual_style": "usgs_zoom",
            "transition_in": "map_dive",
            "camera_move": "Continuous multi-scale aerial zoom through USGS NAIP/3DEP spans 1,980 km -> 440 km -> 76 km.",
            "visual_prompt": "Nested USGS NAIP + 3DEP hillshaded layers descending from Midwest plains to Chicago's shoreline grid.",
            "on_screen_label": "USGS NATIONAL MAP (NAIP/3DEP) · COMPOSITE SERVICE MOSAIC · NOT SINGLE-DAY",
            "narration": "Zoom from the Midwest plains across the shoreline grid down to Chicago's downtown Loop.",
            "audio_cue": {"music_mood": "Steady pulsing strings with soft woodblock", "sfx": "Altitude descent tone", "voice_pacing": "measured"},
            "citation": {
                "source_url": "https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer",
                "captured_date": "composite-service-no-single-capture-date",
                "attribution": "USGS The National Map (NAIP Imagery + 3DEP Elevation)",
                "date_lock_note": "USGS National Map is a multi-date service mosaic, distinct from 2014 ISS photography and 2026 B-roll.",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b04_usgs_3d_harbor",
            "act": "evidence",
            "title": "3D Navy Pier & Lock Mouth",
            "duration_s": 5.0,
            "visual_style": "usgs_zoom",
            "transition_in": "push_in",
            "camera_move": "Ultra-close 3D perspective glide over Navy Pier and the 1.37 km Chicago Harbor Lock tile.",
            "visual_prompt": "Tilted 3D perspective heightfield draped with NAIP imagery directly over Navy Pier and the harbor lock chamber.",
            "on_screen_label": "USGS 3DEP / NAIP · COMPOSITE SERVICE MOSAIC · 1.37 KM LOCK SPAN",
            "narration": "At thirteen hundred meters across, Navy Pier and the harbor lock sit right at the river mouth.",
            "audio_cue": {"music_mood": "Focused architectural pulse", "sfx": "Subtle harbor water shimmer", "voice_pacing": "measured"},
            "citation": {
                "source_url": "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer",
                "captured_date": "composite-service-no-single-capture-date",
                "attribution": "USGS 3DEP 3D Elevation Program + NAIP",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b05_iss_overview",
            "act": "evidence",
            "title": "ISS Astronaut View (2014)",
            "duration_s": 5.5,
            "visual_style": "satellite",
            "transition_in": "crossfade",
            "camera_move": "Smooth orbital pan across 26 km of Lake Michigan shoreline captured from the ISS.",
            "visual_prompt": "ISS Expedition 41 photograph ISS041-E-103791 (Oct 28, 2014, Nikon D4 800mm) of Chicago shoreline & Navy Pier.",
            "on_screen_label": "NASA ISS EXPEDITION 41 · CAPTURED 2014-10-28 · ARCHIVAL ORBITAL PHOTO",
            "narration": "From orbit in October 2014, astronauts captured twenty-six kilometers of shoreline converging on Navy Pier.",
            "audio_cue": {"music_mood": "Spacious high-altitude harmonic strings", "sfx": "Camera shutter click", "voice_pacing": "measured"},
            "citation": {
                "source_url": "https://science.nasa.gov/earth/earth-observatory/chicago-and-its-loop-84943/",
                "captured_date": "2014-10-28",
                "attribution": "ISS Expedition 41 Crew / NASA Earth Observatory (#84943)",
                "date_lock_note": "Archival ISS astronaut photo captured October 28, 2014—explicitly separated from composite USGS map and 2026 ground B-roll.",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b06_iss_loop_callout",
            "act": "escalation",
            "title": "River & Rail Convergence",
            "duration_s": 4.5,
            "visual_style": "satellite",
            "transition_in": "push_in",
            "camera_move": "Tight zoom on the ISS photograph highlighting the Loop, river branches, and 1916 pier node.",
            "visual_prompt": "Close orbital crop of ISS041-E-103791 calling out Chicago Loop, North/South river branches, and Navy Pier.",
            "on_screen_label": "NASA ISS PHOTO DETAIL · 2014-10-28 · LOOP & CHICAGO RIVER MOUTH",
            "narration": "Highways, rail lines, and barge branches all trace back to this single engineered river gateway.",
            "audio_cue": {"music_mood": "Percussion tightens anticipating ground cut", "sfx": "Subtle telemetry lock tone", "voice_pacing": "building"},
            "citation": {
                "source_url": "https://science.nasa.gov/earth/earth-observatory/chicago-and-its-loop-84943/",
                "captured_date": "2014-10-28",
                "attribution": "ISS Expedition 41 Crew / NASA Earth Observatory (#84943)",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b07_dvids_opening_day",
            "act": "turn",
            "title": "Opening Day 2026 B-Roll",
            "duration_s": 6.0,
            "visual_style": "b_roll",
            "transition_in": "cut",
            "camera_move": "Direct cut to 1080p USACE Opening Day 2026 footage with explicit 12-year date-lock badge.",
            "visual_prompt": "Real public-domain USACE DVIDS B-roll (ID 1002692, filmed April 15, 2026) of Chicago Harbor Lock reopening.",
            "on_screen_label": "GROUND B-ROLL · FILMED 2026-04-15 · USACE/DVIDS 1002692 (12 YRS AFTER 2014 ISS)",
            "narration": "Twelve years later—on April fifteenth, 2026—Army Corps crews reopened the lock after winter concrete repairs.",
            "audio_cue": {"music_mood": "Bright lifting chord opening into spring harbor motion", "sfx": "Gentle lock water rush", "voice_pacing": "emphatic"},
            "citation": {
                "source_url": "https://www.dvidshub.net/video/1002692/chicago-harbor-lock-opening-day-2026",
                "captured_date": "2026-04-15",
                "attribution": "Emily Helton, U.S. Army Corps of Engineers Chicago District, via DVIDS (ID 1002692)",
                "date_lock_note": "Ground B-roll filmed April 15, 2026—explicitly separated by 12 years from the October 28, 2014 ISS photograph.",
            },
            "factual_status": "measured_fact",
        },
        {
            "beat_id": "b08_synthesis",
            "act": "synthesis",
            "title": "Verified Dates & Credits",
            "duration_s": 3.5,
            "visual_style": "diagram_plate",
            "transition_in": "crossfade",
            "camera_move": "Clean hold summarizing 2014 orbital view vs 2026 ground reopening and public sources.",
            "visual_prompt": "Closing Teleion citation ledger listing Census 2023, USGS NAIP/3DEP composite, NASA ISS 2014, and USACE DVIDS 2026.",
            "on_screen_label": "VERIFIED SOURCES · CHICAGO HARBOR LOCK · 2014 & 2026 LEDGER",
            "narration": "From space station lens to harbor lock gate—twelve years apart, each moment dated and verified.",
            "audio_cue": {"music_mood": "Resolving harmonic chord fading cleanly", "sfx": "Soft steel bell tail", "voice_pacing": "reflective"},
            "citation": {
                "source_url": "https://www.dvidshub.net/video/1002692/chicago-harbor-lock-opening-day-2026",
                "captured_date": "2026-04-15",
                "attribution": "Teleion Labs Geography Series · NASA, USGS, Census, USACE/DVIDS (no DoD endorsement)",
            },
            "factual_status": "quoted_primary",
        },
    ]
    assign_contiguous_timings(lock_beats)
    specs.append({
        "schema_version": "1.0.0",
        "story_id": "geofilm-chicago-harbor-lock",
        "harness": "map-to-ground",
        "title": "Chicago Harbor Lock: Lake to River Gateway",
        "subtitle": "Map-to-ground journey from 3D US relief and 1.37 km USGS harbor detail to 2014 ISS astronaut photography and April 15, 2026 USACE reopening footage.",
        "created_at": utc_now_iso(),
        "aspect_ratio": "16:9",
        "duration_target_s": round(lock_beats[-1]["end_s"], 1),
        "source": {
            "title": "Chicago and Its Loop (ISS 2014) & Chicago Harbor Lock Opening Day 2026",
            "author": "NASA ISS Expedition 41, USGS, USACE Chicago District via DVIDS",
            "source_type": "geofilm_dossier",
            "source_url": "https://www.dvidshub.net/video/1002692/chicago-harbor-lock-opening-day-2026",
            "published_date": "2026-04-15",
            "captured_date": "2014-10-28..2026-04-15",
            "location_callout": "Chicago Harbor Lock, Illinois · 41.8884°N, 87.6064°W",
            "license_or_terms": "Public-domain NASA, USGS, Census, and USACE/DVIDS media; DoD visual information does not imply endorsement.",
        },
        "hook": {
            "question_or_claim": "What happens the morning Chicago Harbor Lock's gates swing open between Lake Michigan and the Loop?",
            "hook_type": "question",
            "opening_visual": lock_beats[0]["visual_prompt"],
            "duration_s": lock_beats[0]["duration_s"],
            "payoff_beat_id": "b07_dvids_opening_day",
        },
        "visual_mix_plan": compute_visual_mix(
            lock_beats,
            "Flows from hook plate -> 3D US locator -> 5-scale USGS NAIP/3DEP zoom & 1.37 km harbor mesh -> 2014 ISS astronaut photography -> 2026 USACE opening-day B-roll -> citation ledger.",
        ),
        "timeline_notes": [
            "ISS astronaut photograph ISS041-E-103791 was acquired October 28, 2014; USACE Opening Day B-roll (DVIDS 1002692) was filmed April 15, 2026—explicitly separated by 12 years onscreen.",
            "USGS National Map tiles are marked as composite service mosaics (not single-day captures).",
        ],
        "beats": lock_beats,
    })

    return specs


FILM_META = [
    ("lake", "geofilm-lake-mead", "Lake-Mead.mp4"),
    ("port", "geofilm-long-beach-port", "Long-Beach-Port.mp4"),
    ("lock", "geofilm-chicago-harbor-lock", "Chicago-Harbor-Lock-M2G.mp4"),
]


def extract_board_frames(specs: List[Dict[str, Any]]) -> None:
    """If rendered MP4s exist in geofilms/films/, sample one crisp storyboard still per beat."""
    board_dir = ROOT / "board"
    board_dir.mkdir(parents=True, exist_ok=True)
    for (slug, _, mp4_name), story in zip(FILM_META, specs):
        mp4 = ROOT / "films" / mp4_name
        if not mp4.is_file():
            continue
        for b in story["beats"]:
            mid = round((b["start_s"] + b["end_s"]) * 0.5, 2)
            out_jpg = board_dir / f"{slug}-{b['index']:02d}.jpg"
            subprocess.run(
                [
                    FFMPEG, "-nostdin", "-v", "error", "-y",
                    "-ss", str(mid),
                    "-i", str(mp4),
                    "-vf", "scale=640:360",
                    "-frames:v", "1", "-q:v", "3",
                    str(out_jpg),
                ],
                check=True,
            )
            b["image_preview"] = f"board/{out_jpg.name}"


def write_master_shot_list(specs: List[Dict[str, Any]], out_csv: Path) -> None:
    fields = [
        "film", "index", "beat_id", "act", "in_s", "out_s", "timecode", "duration_s",
        "title", "visual_style", "transition_in", "on_screen_label",
        "captured_date", "source_url", "date_lock_note", "narration", "image",
    ]
    with out_csv.open("w", newline="", encoding="utf-8") as fp:
        w = csv.DictWriter(fp, fieldnames=fields)
        w.writeheader()
        for story in specs:
            for b in story["beats"]:
                w.writerow({
                    "film": story["title"],
                    "index": b["index"],
                    "beat_id": b["beat_id"],
                    "act": b["act"],
                    "in_s": b["start_s"],
                    "out_s": b["end_s"],
                    "timecode": f"{fmt_tc(b['start_s'])} – {fmt_tc(b['end_s'])}",
                    "duration_s": b["duration_s"],
                    "title": b["title"],
                    "visual_style": b["visual_style"],
                    "transition_in": b["transition_in"],
                    "on_screen_label": b["on_screen_label"],
                    "captured_date": b["citation"]["captured_date"],
                    "source_url": b["citation"]["source_url"],
                    "date_lock_note": b["citation"].get("date_lock_note", ""),
                    "narration": b["narration"],
                    "image": b.get("image_preview", ""),
                })


def build_geofilms_index(specs: List[Dict[str, Any]]) -> Path:
    """Build interactive geofilms/index.html screening room + synchronized beat storyboard viewer."""
    payload = []
    for (slug, _, mp4_name), story in zip(FILM_META, specs):
        mp4 = ROOT / "films" / mp4_name
        qa_path = ROOT / "films" / (Path(mp4_name).stem + ".qa.json")
        qa = json.loads(qa_path.read_text(encoding="utf-8")) if qa_path.is_file() else None
        payload.append({
            "slug": slug,
            "mp4": f"films/{mp4_name}" if mp4.is_file() else "",
            "srt": f"films/{Path(mp4_name).stem}.en.srt",
            "vtt": f"films/{Path(mp4_name).stem}.en.vtt",
            "story_json": f"board/{slug}-story.json",
            "standalone_board": f"board/{slug}-storyboard.html",
            "qa": qa,
            "story": story,
        })

    data_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    style_meta_json = json.dumps(STYLE_META, ensure_ascii=False)

    page = f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark">
<title>Teleion Labs · Map-to-Ground Geofilms</title>
<style>
:root{{--bg:#0b1014;--card:#11181e;--rule:#2c3640;--text:#faf5e9;--muted:#a4b2ba;--gold:#fac585;--mono:Menlo,ui-monospace,monospace}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--text);font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}}
main{{width:min(1440px,95%);margin:0 auto;padding:24px 0 60px}}
header,.row{{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}}
header{{border-bottom:1px solid var(--rule);padding-bottom:14px}}
.logo{{font:700 13px var(--mono);letter-spacing:.14em;text-transform:uppercase}}.logo:before{{content:"";display:inline-block;width:9px;height:9px;background:var(--gold);transform:rotate(45deg);margin-right:10px}}
h1,h2,h3{{font-family:Georgia,serif;font-weight:400;margin:0}}
h1{{font-size:clamp(34px,4.5vw,56px);margin-top:16px}}
.lead{{color:var(--muted);margin:6px 0 18px;max-width:860px}}
.nav-tabs{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:16px 0 20px}}
.tab{{background:#141c23;border:1px solid var(--rule);border-radius:10px;padding:14px;text-align:left;color:var(--text);cursor:pointer;display:flex;flex-direction:column;gap:4px}}
.tab b{{font-size:17px;font-family:Georgia,serif;font-weight:400}}.tab small{{font:11px var(--mono);color:var(--muted)}}
.tab[aria-pressed=true]{{border-color:var(--gold);background:#241f17}}.tab[aria-pressed=true] small{{color:var(--gold)}}
.stage-grid{{display:grid;grid-template-columns:minmax(0,2.1fr) minmax(320px,1fr);gap:20px;align-items:start}}
.video-wrap{{background:#05080b;border:1px solid var(--rule);border-radius:12px;overflow:hidden;aspect-ratio:16/9}}
video{{width:100%;height:100%;display:block;object-fit:contain}}
aside,.panel{{background:var(--card);border:1px solid var(--rule);border-radius:12px;padding:18px}}
.eyebrow{{font:11px var(--mono);text-transform:uppercase;color:var(--gold);letter-spacing:.1em}}
.hook{{font:italic 20px/1.35 Georgia,serif;color:#fff6e2;margin:10px 0}}
.stats{{font:12px/1.7 var(--mono);color:#b5d3d7;margin:8px 0 12px}}
.btn{{display:inline-block;background:#172028;color:var(--text);border:1px solid var(--rule);border-radius:6px;padding:8px 12px;font:12px var(--mono);text-decoration:none;cursor:pointer}}
.btn.main{{background:var(--gold);color:#111;border-color:var(--gold);font-weight:700}}
.btn-row{{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}}
.notes{{margin:14px 0 0;padding-left:18px;color:#c7d3da;font-size:13px}}
.board-head{{margin:26px 0 12px;display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:10px}}
.shot-grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(310px,1fr));gap:14px}}
.shot{{background:var(--card);border:1px solid var(--rule);border-radius:10px;overflow:hidden;cursor:pointer;transition:border-color .15s}}
.shot:hover,.shot.active{{border-color:var(--gold)}}
.shot img{{width:100%;aspect-ratio:16/9;object-fit:cover;display:block;background:#070b0f}}
.shot-body{{padding:12px}}
.shot-top{{display:flex;justify-content:space-between;align-items:center;gap:6px;font:11px var(--mono);margin-bottom:6px}}
.pill{{border:1px solid;padding:1px 6px;border-radius:4px;font-size:10px;text-transform:uppercase}}
.shot h3{{font-size:18px;margin-bottom:6px}}
.shot .vo{{font-size:13px;color:#e7ecee;margin:0 0 8px}}
.shot .lbl{{font:11px var(--mono);color:#e4cfa6;background:#0d1319;padding:6px;border-radius:5px;margin-bottom:6px}}
.shot .cite{{font:11px var(--mono);color:var(--muted)}}
.shot .dlock{{font:11px var(--mono);color:#ffd28e;margin-top:5px}}
footer{{margin-top:28px;border-top:1px solid var(--rule);padding-top:16px;font-size:13px;color:var(--muted);display:flex;justify-content:space-between;flex-wrap:wrap;gap:10px}}
a{{color:var(--gold)}}
@media(max-width:960px){{.stage-grid,.nav-tabs{{grid-template-columns:1fr}}}}
</style></head><body><main>
<header>
  <span class="logo">Teleion Labs · Map-to-Ground Geofilms</span>
  <div class="row">
    <a class="btn" href="Shot-list.csv">Shot-list.csv ↓</a>
    <a class="btn" href="../story-harnesses/index.html">4 Story Harnesses ↗</a>
    <a class="btn" href="../publish/index.html">Publish Hub (13 Films) ↗</a>
  </div>
</header>
<h1>Map-to-Ground Geofilms</h1>
<p class="lead">Three mixed-style 1080p geography films transitioning cleanly from <strong>Question Hook → 3D US Locator Map → 5-Scale USGS NAIP/3DEP Zoom &amp; 3D Terrain → Dated Satellite Sequence → Ground Photo / Public-Domain B-Roll</strong>. Every shot carries an explicit on-screen date and source label so separate years are never conflated.</p>

<nav class="nav-tabs" id="tabs" aria-label="Choose a geofilm"></nav>

<section class="stage-grid">
  <div>
    <div class="video-wrap"><video id="player" controls playsinline preload="metadata"></video></div>
    <p style="font-size:13px;color:var(--muted);margin-top:8px">Click any storyboard card below to jump directly to that beat's exact timestamp in the film.</p>
  </div>
  <aside>
    <div class="eyebrow" id="loc"></div>
    <h2 id="ftitle" style="margin-top:6px"></h2>
    <div class="hook" id="fhook"></div>
    <div class="stats" id="fstats"></div>
    <div class="btn-row">
      <a class="btn main" id="openMp4" target="_blank">Open 1080p MP4 ↗</a>
      <a class="btn" id="openBoard" target="_blank">Full Storyboard ↗</a>
      <a class="btn" id="openJson" target="_blank">story.json</a>
      <a class="btn" id="openSrt" download>SRT</a>
    </div>
    <ul class="notes" id="fnotes"></ul>
  </aside>
</section>

<div class="board-head">
  <h2>Synchronized 8-Beat Storyboard</h2>
  <span class="eyebrow" id="mixSummary"></span>
</div>
<section class="shot-grid" id="shots"></section>

<footer>
  <span>Teleion Labs · Mixed-Style Map-to-Ground Geography Series · All public-domain NASA, USGS, U.S. Census, and DVIDS visual sources verified &amp; date-locked.</span>
  <span>Audio: local macOS speech synthesis narration + procedural NumPy ambient score (disclosed as synthetic audio).</span>
</footer>
</main>
<script>
const FILMS = {data_json};
const STYLES = {style_meta_json};
let activeIdx = 0;
const $ = id => document.getElementById(id);
const player = $('player');

function renderTabs() {{
  const tabs = $('tabs');
  tabs.innerHTML = '';
  FILMS.forEach((f, i) => {{
    const b = document.createElement('button');
    b.className = 'tab';
    b.setAttribute('aria-pressed', String(i === activeIdx));
    const dur = f.qa ? f.qa.duration.toFixed(1) + 's' : f.story.duration_target_s + 's';
    const sz = f.qa ? (f.qa.bytes / 1e6).toFixed(1) + ' MB' : 'pending';
    b.innerHTML = `<b>${{f.story.title}}</b><small>${{f.story.beats.length}} beats · ${{dur}} · ${{sz}} · ${{f.story.visual_mix_plan.distinct_styles}} styles</small>`;
    b.onclick = () => selectFilm(i);
    tabs.append(b);
  }});
}}

function selectFilm(i) {{
  activeIdx = i;
  renderTabs();
  const f = FILMS[i], s = f.story, q = f.qa;
  player.pause();
  player.src = f.mp4;
  player.load();
  $('loc').textContent = s.source.location_callout;
  $('ftitle').textContent = s.title;
  $('fhook').textContent = '“' + s.hook.question_or_claim + '”';
  $('fstats').textContent = q
    ? `${{q.resolution[0]}}×${{q.resolution[1]}} · ${{parseInt(q.fps)}} fps · ${{q.duration.toFixed(1)}}s · ${{(q.bytes/1e6).toFixed(1)}} MB · ${{q.loudness_lufs}} LUFS · Peak ${{q.true_peak_dbtp}} dBTP · SHA ${{q.sha256.slice(0,10)}}`
    : `Target ${{s.duration_target_s}}s · ${{s.beats.length}} beats`;
  $('openMp4').href = f.mp4;
  $('openBoard').href = f.standalone_board;
  $('openJson').href = f.story_json;
  $('openSrt').href = f.srt;
  $('fnotes').innerHTML = (s.timeline_notes || []).map(n => `<li>${{n}}</li>`).join('');
  $('mixSummary').textContent = Object.entries(s.visual_mix_plan.counts_by_style)
    .map(([k, v]) => `${{(STYLES[k]||[k])[0]}}: ${{v}}`).join('  ·  ');

  const grid = $('shots');
  grid.innerHTML = '';
  s.beats.forEach((b, idx) => {{
    const [stLabel, stColor] = STYLES[b.visual_style] || [b.visual_style, '#fac585'];
    const card = document.createElement('article');
    card.className = 'shot';
    card.dataset.start = b.start_s;
    card.dataset.end = b.end_s;
    const imgHtml = b.image_preview ? `<img src="${{b.image_preview}}" alt="${{b.title}}" loading="lazy">` : '';
    const dlock = b.citation.date_lock_note ? `<div class="dlock">DATE-LOCK: ${{b.citation.date_lock_note}}</div>` : '';
    card.innerHTML = `${{imgHtml}}<div class="shot-body">
      <div class="shot-top"><span>#${{String(b.index).padStart(2,'0')}} · ${{b.start_s.toFixed(1)}}s–${{b.end_s.toFixed(1)}}s</span><span class="pill" style="border-color:${{stColor}};color:${{stColor}}">${{stLabel}}</span></div>
      <h3>${{b.title}}</h3>
      <p class="vo">“${{b.narration}}”</p>
      <div class="lbl">${{b.on_screen_label}}</div>
      <div class="cite">Captured: <strong>${{b.citation.captured_date}}</strong> · ${{b.citation.attribution}}</div>
      ${{dlock}}
    </div>`;
    card.onclick = () => {{
      if (f.mp4) {{ player.currentTime = b.start_s + 0.05; player.play().catch(()=>{{}}); }}
    }};
    grid.append(card);
  }});
}}

player.addEventListener('timeupdate', () => {{
  const t = player.currentTime;
  document.querySelectorAll('.shot').forEach(card => {{
    const a = parseFloat(card.dataset.start), b = parseFloat(card.dataset.end);
    card.classList.toggle('active', t >= a && t < b);
  }});
}});

selectFilm(0);
</script>
</body></html>"""
    out = ROOT / "index.html"
    out.write_text(page, encoding="utf-8")
    return out


def generate_all(extract_frames: bool = True) -> List[Dict[str, Any]]:
    specs = build_geofilm_specs()
    board_dir = ROOT / "board"
    films_dir = ROOT / "films"
    board_dir.mkdir(parents=True, exist_ok=True)
    films_dir.mkdir(parents=True, exist_ok=True)

    if extract_frames:
        extract_board_frames(specs)

    for (slug, _, mp4_name), story in zip(FILM_META, specs):
        ok, errs, warns = validate_story(story)
        if not ok:
            raise ValueError(f"Geofilm story '{slug}' failed validation: {errs}")
        stem = Path(mp4_name).stem
        (board_dir / f"{slug}-story.json").write_text(
            json.dumps(story, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        export_csv(story, board_dir / f"{slug}-shot-list.csv")
        export_html(story, board_dir / f"{slug}-storyboard.html")
        export_srt(story, films_dir / f"{stem}.en.srt")
        export_vtt(story, films_dir / f"{stem}.en.vtt")
        print(f"OK storyboard [{slug}]: {len(story['beats'])} beats, {story['duration_target_s']}s, {len(warns)} warning(s)")

    write_master_shot_list(specs, ROOT / "Shot-list.csv")
    idx_path = build_geofilms_index(specs)
    print(f"OK built {idx_path} and {ROOT / 'Shot-list.csv'}")
    return specs


if __name__ == "__main__":
    generate_all(extract_frames="--no-frames" not in sys.argv)
