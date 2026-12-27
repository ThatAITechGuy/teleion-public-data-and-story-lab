#!/usr/bin/env python3
"""Live-Verified Public-Domain & Open-Source Video Catalog Scout.

Queries official US Federal Government (17 U.S.C. § 105) and open-license
(CC0, CC-BY 3.0/4.0, Prelinger PD, Xiph.org Open Benchmark) video endpoints,
verifies live HTTP 200 status for every catalog page and direct media asset,
and writes `catalog/open_video_catalog.json` + `catalog/OPEN_MEDIA_CATALOG.md`.

Zero external Python dependencies (standard library only).
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

USER_AGENT = "TeleionOpenMediaLab/1.0 (https://teleionlabs.com; open-research-scout)"
REPO_ROOT = Path(__file__).resolve().parent.parent

ALLOWED_LICENSES = frozenset({
    "US Federal Government Public Domain (17 U.S.C. § 105)",
    "CC0 1.0 Universal",
    "CC-BY 4.0",
    "CC-BY 3.0",
    "Public Domain (Prelinger / Internet Archive)",
    "Xiph.org Open Research Test Media (BSD-like / Academic)",
})

VALID_CATEGORIES = {
    "earth_space_motion_optics": "Earth & Space Motion / Optics",
    "water_bioluminescence_fluids": "Water, Bioluminescence & Fluid Physics",
    "lava_terrain_weather_volcanology": "Lava, Terrain, Weather & Volcanology",
    "wildlife_organic_motion": "Wildlife & Organic Motion",
    "3d_ground_truth_codec_benchmarks": "3D Ground-Truth & Video Codec Benchmarks",
    "historical_archival_film": "Historical / Archival Film",
}

VALID_LABS = frozenset({
    "neural-scene-lab",
    "phonk-studio",
    "geofilms",
    "story-harnesses",
    "omnilayer",
})


def _http_probe(url: str, timeout: int = 15) -> dict[str, Any]:
    """Verify live HTTP status via HEAD with automatic ranged-GET fallback."""
    headers = {"User-Agent": USER_AGENT}
    for method in ("HEAD", "GET"):
        req_headers = dict(headers)
        if method == "GET":
            req_headers["Range"] = "bytes=0-1023"
        req = urllib.request.Request(url, headers=req_headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status = getattr(resp, "status", 200)
                if status in (200, 206):
                    cl_raw = resp.headers.get("Content-Length")
                    cr = resp.headers.get("Content-Range", "")
                    total_bytes = None
                    if "/" in cr:
                        tail = cr.rsplit("/", 1)[-1].strip()
                        if tail.isdigit():
                            total_bytes = int(tail)
                    if total_bytes is None and cl_raw and cl_raw.isdigit():
                        total_bytes = int(cl_raw)
                    return {
                        "status": 200,
                        "raw_status": status,
                        "final_url": resp.geturl(),
                        "content_type": (resp.headers.get("Content-Type") or "").split(";")[0].strip(),
                        "content_length_bytes": total_bytes,
                    }
        except urllib.error.HTTPError as exc:
            if method == "HEAD" and exc.code in (403, 405, 406, 501):
                continue
            return {"status": exc.code, "error": str(exc)}
        except Exception as exc:
            if method == "HEAD":
                continue
            return {"status": 0, "error": str(exc)}
    return {"status": 0, "error": "probe_failed"}


def _fetch_json(url: str, timeout: int = 15) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _resolve_nasa_direct_mp4(nasa_id: str, prefer_tags: tuple[str, ...] = ("~mobile.mp4", "~preview.mp4", "~small.mp4")) -> str | None:
    """Resolve compact direct MP4 URL from NASA Images API asset manifest."""
    try:
        asset_url = "https://images-api.nasa.gov/asset/" + urllib.parse.quote(nasa_id)
        data = _fetch_json(asset_url)
        items = data.get("collection", {}).get("items", [])
        mp4s = [it.get("href", "") for it in items if str(it.get("href", "")).lower().endswith(".mp4")]
        for tag in prefer_tags:
            for href in mp4s:
                if tag in href:
                    return href.replace("http://", "https://").replace(" ", "%20")
        if mp4s:
            return mp4s[0].replace("http://", "https://").replace(" ", "%20")
    except Exception:
        return None
    return None


def _resolve_archive_direct_mp4(identifier: str) -> str | None:
    """Resolve smallest MP4 derivative from Archive.org metadata endpoint."""
    try:
        data = _fetch_json(f"https://archive.org/metadata/{urllib.parse.quote(identifier)}")
        files = data.get("files", [])
        mp4s = [
            (f.get("name"), int(f.get("size", 0) or 0))
            for f in files
            if str(f.get("name", "")).lower().endswith(".mp4") and int(f.get("size", 0) or 0) > 100_000
        ]
        if not mp4s:
            return None
        mp4s.sort(key=lambda pair: pair[1])
        fname = mp4s[0][0]
        return f"https://archive.org/download/{urllib.parse.quote(identifier)}/{urllib.parse.quote(fname)}"
    except Exception:
        return None


CANDIDATE_SOURCES: list[dict[str, Any]] = [
    # =========================================================================
    # 1. EARTH & SPACE MOTION / OPTICS (7)
    # =========================================================================
    {
        "id": "nasa-iss-earth-views-2019",
        "title": "Earth Views from the International Space Station",
        "category": "earth_space_motion_optics",
        "source_agency": "NASA",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.nasa.gov/nasa-brand-center/images-and-media/",
        "url": "https://images.nasa.gov/details/Earth%20Views%20from%20the%20International%20Space%20Station",
        "nasa_id": "Earth Views from the International Space Station",
        "prefer_nasa_tags": ("~mobile.mp4", "~preview.mp4"),
        "discovery_endpoint": "https://images-api.nasa.gov/search?media_type=video&q=International+Space+Station+Earth",
        "recommended_labs": ["geofilms", "omnilayer", "neural-scene-lab", "phonk-studio"],
        "learning_objectives": ["orbital_parallax", "atmospheric_limb_scattering", "optical_flow_tracking", "depth_dibr_vr"],
        "description": "High-definition ISS orbital flyover of Earth's curved limb, atmospheric Rayleigh glow, cloud tops, and surface relief.",
    },
    {
        "id": "nasa-artemis-i-launch-collage",
        "title": "Artemis I Launch Collage",
        "category": "earth_space_motion_optics",
        "source_agency": "NASA",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.nasa.gov/nasa-brand-center/images-and-media/",
        "url": "https://images.nasa.gov/details/A1Launch",
        "nasa_id": "A1Launch",
        "prefer_nasa_tags": ("~preview.mp4", "~mobile.mp4"),
        "discovery_endpoint": "https://images-api.nasa.gov/search?media_type=video&q=Artemis+launch",
        "recommended_labs": ["omnilayer", "phonk-studio", "story-harnesses"],
        "learning_objectives": ["emissive_blackbody", "volumetric_plume_smoke", "high_dynamic_range_bloom", "motion_blur_tracking"],
        "description": "Multi-angle night launch montage of NASA's Space Launch System (SLS) rocket for Artemis I with intense exhaust illumination and shock plumes.",
    },
    {
        "id": "nasa-aurora-steve-2018",
        "title": "The Aurora Named STEVE (Strong Thermal Emission Velocity Enhancement)",
        "category": "earth_space_motion_optics",
        "source_agency": "NASA Goddard",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.nasa.gov/nasa-brand-center/images-and-media/",
        "url": "https://images.nasa.gov/details/GSFC_20180314_Aurora_m12865_Steve",
        "nasa_id": "GSFC_20180314_Aurora_m12865_Steve",
        "prefer_nasa_tags": ("~mobile.mp4", "~preview.mp4"),
        "discovery_endpoint": "https://images-api.nasa.gov/search?media_type=video&q=aurora",
        "recommended_labs": ["phonk-studio", "omnilayer", "geofilms"],
        "learning_objectives": ["bioluminescent_spectral_glow", "low_light_denoising", "volumetric_ribbons"],
        "description": "NASA Goddard visualization and night-sky optical footage of purple/emerald STEVE sub-auroral atmospheric plasma emissions.",
    },
    {
        "id": "nasa-jpl-ingenuity-first-flight",
        "title": "Ingenuity Mars Helicopter First Flight",
        "category": "earth_space_motion_optics",
        "source_agency": "NASA JPL",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.jpl.nasa.gov/jpl-image-use-policy/",
        "url": "https://images.nasa.gov/details/JPL-20210323-TECHf-0001-Helicopter%20First%20Flight%20VF",
        "nasa_id": "JPL-20210323-TECHf-0001-Helicopter First Flight VF",
        "prefer_nasa_tags": ("~mobile.mp4", "~preview.mp4"),
        "discovery_endpoint": "https://images-api.nasa.gov/search?media_type=video&q=Mars+Ingenuity+helicopter",
        "recommended_labs": ["story-harnesses", "geofilms", "neural-scene-lab"],
        "learning_objectives": ["dust_particle_optics", "planetary_regolith_shading", "optical_flow_tracking"],
        "description": "JPL video documenting Ingenuity's powered aerodynamic flight in Jezero Crater's thin Martian atmosphere.",
    },
    {
        "id": "nasa-jpl-perseverance-drives-mars",
        "title": "How Perseverance Drives on Mars",
        "category": "earth_space_motion_optics",
        "source_agency": "NASA JPL",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.jpl.nasa.gov/jpl-image-use-policy/",
        "url": "https://images.nasa.gov/details/JPL-20220405-M2020f-0001-How%20Perseverance%20Drives%20on%20Mars-1080cc",
        "nasa_id": "JPL-20220405-M2020f-0001-How Perseverance Drives on Mars-1080cc",
        "prefer_nasa_tags": ("~mobile.mp4", "~preview.mp4"),
        "discovery_endpoint": "https://images-api.nasa.gov/search?media_type=video&q=Perseverance+Mars",
        "recommended_labs": ["neural-scene-lab", "geofilms", "story-harnesses"],
        "learning_objectives": ["stereo_navcam_depth", "terrain_slam_reconstruction", "depth_dibr_vr"],
        "description": "Autonomous Martian navigation and stereo-camera hazard avoidance demonstration from NASA's Perseverance rover.",
    },
    {
        "id": "nasa-svs-sdo-decade-of-sun",
        "title": "A Decade of Sun (Solar Dynamics Observatory 4K Corona)",
        "category": "earth_space_motion_optics",
        "source_agency": "NASA SVS",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://svs.gsfc.nasa.gov/help/",
        "url": "https://svs.gsfc.nasa.gov/13641/",
        "direct_asset_url": "https://svs.gsfc.nasa.gov/vis/a010000/a013600/a013641/SDO_10_Year_Sun_4k_100mbps.mp4",
        "discovery_endpoint": "https://svs.gsfc.nasa.gov/13641/",
        "recommended_labs": ["omnilayer", "phonk-studio", "geofilms"],
        "learning_objectives": ["emissive_blackbody", "plasma_filament_turbulence", "temporal_denoising"],
        "description": "Extreme-ultraviolet (17.1 nm) time-lapse of solar corona loops, coronal mass ejections, and sunspot cycles captured by SDO.",
    },
    {
        "id": "nasa-svs-cgi-moon-kit",
        "title": "NASA SVS CGI Moon Kit (Lunar Libration & Optical Relief)",
        "category": "earth_space_motion_optics",
        "source_agency": "NASA SVS",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://svs.gsfc.nasa.gov/help/",
        "url": "https://svs.gsfc.nasa.gov/4720/",
        "discovery_endpoint": "https://svs.gsfc.nasa.gov/4720/",
        "recommended_labs": ["neural-scene-lab", "omnilayer", "geofilms"],
        "learning_objectives": ["displacement_heightmaps", "lunar_brdf_albedo", "depth_dibr_vr"],
        "description": "Lunar Reconnaissance Orbiter (LRO) color and laser-altimetry displacement assets for physically accurate lunar rendering.",
    },

    # =========================================================================
    # 2. WATER, BIOLUMINESCENCE & FLUID PHYSICS (7)
    # =========================================================================
    {
        "id": "noaa-okeanos-ancient-coral-garden",
        "title": "Okeanos Explorer ROV: Ancient Coral Garden (EX1907)",
        "category": "water_bioluminescence_fluids",
        "source_agency": "NOAA Ocean Exploration",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://oceanexplorer.noaa.gov/about/copyright.html",
        "url": "https://oceanexplorer.noaa.gov/multimedia/okeanos-explorations-ex1907-dailyupdates-coral-garden-coral-garden/",
        "direct_asset_url": "https://oceanexplorer.noaa.gov/wp-content/uploads/2019/11/coral-garden-640x360-1.mp4",
        "discovery_endpoint": "https://oceanexplorer.noaa.gov/multimedia/",
        "recommended_labs": ["phonk-studio", "neural-scene-lab", "omnilayer"],
        "learning_objectives": ["underwater_light_attenuation", "caustics_shader", "marine_snow_denoising", "depth_dibr_vr"],
        "description": "Deep Discoverer ROV video illuminating dense abyssal coral gardens with ROV LED spotlights and suspended particulate backscatter.",
    },
    {
        "id": "noaa-okeanos-alaska-changing-colors",
        "title": "Okeanos Explorer Seascape Alaska Dive 08: Changing Colors",
        "category": "water_bioluminescence_fluids",
        "source_agency": "NOAA Ocean Exploration",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://oceanexplorer.noaa.gov/about/copyright.html",
        "url": "https://oceanexplorer.noaa.gov/multimedia/okeanos-explorations-seascape-alaska-ex2306-gallery-media-dive08-changingcolors/",
        "direct_asset_url": "https://oceanexplorer.noaa.gov/wp-content/uploads/2023/10/dive08-changingColors-640x360-1.mp4",
        "discovery_endpoint": "https://oceanexplorer.noaa.gov/multimedia/",
        "recommended_labs": ["phonk-studio", "neural-scene-lab", "omnilayer"],
        "learning_objectives": ["bioluminescence_iridescence", "subsurface_scattering", "caustics_shader", "non_human_pose_elasticity"],
        "description": "Deep-sea ROV observation from Seascape Alaska 2023 capturing dynamic benthic coloration, translucent tissue optics, and fluid suspension.",
    },
    {
        "id": "noaa-ocean-bioluminescence-portal",
        "title": "NOAA Ocean Exploration Bioluminescence Reference & Media",
        "category": "water_bioluminescence_fluids",
        "source_agency": "NOAA Ocean Exploration",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://oceanexplorer.noaa.gov/about/copyright.html",
        "url": "https://oceanexplorer.noaa.gov/facts/bioluminescence.html",
        "discovery_endpoint": "https://oceanexplorer.noaa.gov/facts/bioluminescence.html",
        "recommended_labs": ["phonk-studio", "story-harnesses", "omnilayer"],
        "learning_objectives": ["bioluminescent_spectral_glow", "caustics_shader", "emissive_blue_green_palette"],
        "description": "Authoritative NOAA marine optics reference explaining 440-490 nm deep-sea blue-green bioluminescence emission physics.",
    },
    {
        "id": "noaa-ncei-okeanos-rov-waf",
        "title": "NOAA NCEI Okeanos Explorer ROV Cruises Archive (WAF)",
        "category": "water_bioluminescence_fluids",
        "source_agency": "NOAA NCEI",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.ncei.noaa.gov/about/policies",
        "url": "https://www.ncei.noaa.gov/waf/okeanos-rov-cruises/",
        "discovery_endpoint": "https://www.ncei.noaa.gov/waf/okeanos-rov-cruises/",
        "recommended_labs": ["neural-scene-lab", "geofilms", "phonk-studio"],
        "learning_objectives": ["rov_camera_calibration", "bathymetric_depth_fusion", "underwater_optical_flow"],
        "description": "Web Accessible Folder indexing multi-year NOAA Ship Okeanos Explorer ROV dive telemetry, navigation metadata, and video logs.",
    },
    {
        "id": "nasa-svs-perpetual-ocean",
        "title": "NASA SVS Perpetual Ocean (ECCO2 Global Surface Currents)",
        "category": "water_bioluminescence_fluids",
        "source_agency": "NASA SVS",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://svs.gsfc.nasa.gov/help/",
        "url": "https://svs.gsfc.nasa.gov/3827/",
        "discovery_endpoint": "https://svs.gsfc.nasa.gov/3827/",
        "recommended_labs": ["phonk-studio", "geofilms", "omnilayer"],
        "learning_objectives": ["fluid_turbulence", "curl_noise_streamlines", "caustics_shader", "optical_flow_tracking"],
        "description": "Iconic ECCO2 global ocean surface current streamline simulation showing Gulf Stream, Kuroshio, and Agulhas eddies.",
    },
    {
        "id": "nasa-goddard-el-nino-3d-ocean",
        "title": "A 3D Look at the 2015 El Niño Ocean Currents",
        "category": "water_bioluminescence_fluids",
        "source_agency": "NASA Goddard",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.nasa.gov/nasa-brand-center/images-and-media/",
        "url": "https://images.nasa.gov/details/GSFC_20170526_ElNino_m12601_3D",
        "nasa_id": "GSFC_20170526_ElNino_m12601_3D",
        "prefer_nasa_tags": ("~preview.mp4", "~mobile.mp4"),
        "discovery_endpoint": "https://images-api.nasa.gov/search?media_type=video&q=ocean+currents",
        "recommended_labs": ["geofilms", "phonk-studio", "omnilayer"],
        "learning_objectives": ["thermal_fluid_advection", "volumetric_ocean_slices", "caustics_shader"],
        "description": "3D volumetric visualization of Pacific thermocline temperature anomalies and equatorial current dynamics.",
    },
    {
        "id": "nasa-msfc-iss-laminar-flow",
        "title": "Demonstration of Laminar Flow in a Liquid Onboard ISS (MSFC-0601215)",
        "category": "water_bioluminescence_fluids",
        "source_agency": "NASA Marshall",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.nasa.gov/nasa-brand-center/images-and-media/",
        "url": "https://archive.org/details/MSFC-0601215",
        "archive_id": "MSFC-0601215",
        "discovery_endpoint": "https://archive.org/advancedsearch.php?q=collection:nasa+AND+mediatype:movies",
        "recommended_labs": ["phonk-studio", "neural-scene-lab", "omnilayer"],
        "learning_objectives": ["fluid_turbulence", "refraction_caustics", "microgravity_surface_tension"],
        "description": "Microgravity fluid-mechanics experiment filmed aboard ISS demonstrating laminar dye-stream reversibility and liquid refraction.",
    },

    # =========================================================================
    # 3. LAVA, TERRAIN, WEATHER & VOLCANOLOGY (8)
    # =========================================================================
    {
        "id": "usgs-kilauea-lava-churning",
        "title": "USGS Kīlauea Lava Churning (Hawaiian Volcano Observatory)",
        "category": "lava_terrain_weather_volcanology",
        "source_agency": "USGS",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits",
        "url": "https://archive.org/details/LavaChurning_16",
        "archive_id": "LavaChurning_16",
        "discovery_endpoint": "https://archive.org/advancedsearch.php?q=USGS+AND+lava+AND+mediatype:movies",
        "recommended_labs": ["geofilms", "omnilayer", "phonk-studio"],
        "learning_objectives": ["emissive_blackbody", "viscous_magma_flow", "thermal_crust_fracturing"],
        "description": "Public-domain USGS Hawaiian Volcano Observatory footage of incandescent molten lava churning beneath cooling basaltic crust.",
    },
    {
        "id": "usgs-kilauea-puu-oo-lava-fountain",
        "title": "USGS Kīlauea Puʻu ʻŌʻō MLK Lava Fountain (Feb 2005)",
        "category": "lava_terrain_weather_volcanology",
        "source_agency": "USGS",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits",
        "url": "https://commons.wikimedia.org/wiki/File:Kilauea_-_Pu%27u_O%27o_-_MLK_lava_fountain_video_-_9-10_February_2005.ogv",
        "direct_asset_url": "https://upload.wikimedia.org/wikipedia/commons/9/97/Kilauea_-_Pu%27u_O%27o_-_MLK_lava_fountain_video_-_9-10_February_2005.ogv",
        "discovery_endpoint": "https://commons.wikimedia.org/w/api.php?action=query&generator=categorymembers&gcmtitle=Category:Videos_by_the_United_States_Geological_Survey",
        "recommended_labs": ["geofilms", "omnilayer", "phonk-studio"],
        "learning_objectives": ["emissive_blackbody", "ballistic_spatter_particles", "night_hdr_bloom"],
        "description": "Compact 2.7 MB USGS eruption clip capturing glowing orange-gold basalt lava fountains at Puʻu ʻŌʻō vent on Kīlauea.",
    },
    {
        "id": "usgs-hawaiian-volcano-ash-event",
        "title": "USGS Video of a Hawaiian Volcano Ash Event (GMM-10398)",
        "category": "lava_terrain_weather_volcanology",
        "source_agency": "USGS",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits",
        "url": "https://archive.org/details/GMM-10398",
        "archive_id": "GMM-10398",
        "discovery_endpoint": "https://archive.org/advancedsearch.php?q=USGS+AND+volcano+AND+mediatype:movies",
        "recommended_labs": ["geofilms", "story-harnesses", "omnilayer"],
        "learning_objectives": ["volumetric_plume_smoke", "pyroclastic_dispersion", "optical_flow_tracking"],
        "description": "USGS summit camera documentation of an August 2008 explosive ash plume at Halemaʻumaʻu crater.",
    },
    {
        "id": "usgs-kilauea-multimedia-portal",
        "title": "USGS Kīlauea Volcano Multimedia Archive",
        "category": "lava_terrain_weather_volcanology",
        "source_agency": "USGS",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits",
        "url": "https://www.usgs.gov/volcanoes/kilauea/multimedia",
        "discovery_endpoint": "https://www.usgs.gov/volcanoes/kilauea/multimedia",
        "recommended_labs": ["geofilms", "story-harnesses", "omnilayer"],
        "learning_objectives": ["emissive_blackbody", "caldera_terrain_photogrammetry", "thermal_ir_imagery"],
        "description": "Official USGS Volcano Hazards multimedia hub hosting ongoing Kīlauea eruption videos, thermal imagery, and lava lake time-lapses.",
    },
    {
        "id": "usgs-mt-st-helens-runaway-glacier",
        "title": "USGS Mount St. Helens Runaway Glacier Time-Lapse",
        "category": "lava_terrain_weather_volcanology",
        "source_agency": "USGS",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits",
        "url": "https://commons.wikimedia.org/wiki/File:Mount_St._Helens%27_Runaway_Glacier_-_A_time-lapse_video_of_Crater_Glacier_Quicktime.ogv",
        "direct_asset_url": "https://upload.wikimedia.org/wikipedia/commons/2/24/Mount_St._Helens%27_Runaway_Glacier_-_A_time-lapse_video_of_Crater_Glacier_Quicktime.ogv",
        "discovery_endpoint": "https://commons.wikimedia.org/w/api.php?action=query&generator=categorymembers&gcmtitle=Category:Videos_by_the_United_States_Geological_Survey",
        "recommended_labs": ["geofilms", "neural-scene-lab", "story-harnesses"],
        "learning_objectives": ["glacier_deformation_flow", "temporal_timelapse_stabilization", "terrain_depth_parallax"],
        "description": "Multi-year USGS time-lapse capturing rapid Crater Glacier growth around the lava dome inside Mount St. Helens.",
    },
    {
        "id": "nasa-landsat-columbia-glacier",
        "title": "NASA Landsat: Columbia Glacier, Alaska (1986–2011 Time-Lapse)",
        "category": "lava_terrain_weather_volcanology",
        "source_agency": "NASA / USGS Landsat",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.nasa.gov/nasa-brand-center/images-and-media/",
        "url": "https://images.nasa.gov/details/GSFC_20120723_Landsat_m11030_Columbia_Timelapse",
        "nasa_id": "GSFC_20120723_Landsat_m11030_Columbia_Timelapse",
        "prefer_nasa_tags": ("~small.mp4", "~mobile.mp4"),
        "discovery_endpoint": "https://images-api.nasa.gov/search?media_type=video&q=glacier",
        "recommended_labs": ["geofilms", "story-harnesses", "omnilayer"],
        "learning_objectives": ["multispectral_satellite_grading", "geomorphic_change_detection", "temporal_denoising"],
        "description": "25-year false-color Landsat satellite sequence visualizing the retreat of Alaska's tidewater Columbia Glacier.",
    },
    {
        "id": "nasa-svs-hurricane-ian-clouds",
        "title": "NASA SVS: Hurricane Ian Clouds, Lightning, Humidity & Winds",
        "category": "lava_terrain_weather_volcanology",
        "source_agency": "NASA SVS",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://svs.gsfc.nasa.gov/help/",
        "url": "https://svs.gsfc.nasa.gov/5131/",
        "discovery_endpoint": "https://svs.gsfc.nasa.gov/5131/",
        "recommended_labs": ["geofilms", "omnilayer", "phonk-studio"],
        "learning_objectives": ["volumetric_clouds", "cyclone_vortex_motion", "lightning_emissive_flash"],
        "description": "Multi-instrument atmospheric visualization combining GOES cloud imagery, lightning flashes, moisture transport, and wind fields.",
    },
    {
        "id": "wikimedia-cc0-mt-hood-aerial",
        "title": "Mount Hood Aerial Glacier & Alpine Terrain Flyover (CC0)",
        "category": "lava_terrain_weather_volcanology",
        "source_agency": "Wikimedia Commons (CC0)",
        "license": "CC0 1.0 Universal",
        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
        "url": "https://commons.wikimedia.org/wiki/File:Mt_Hood_Aerial_View.webm",
        "direct_asset_url": "https://upload.wikimedia.org/wikipedia/commons/9/99/Mt_Hood_Aerial_View.webm",
        "discovery_endpoint": "https://commons.wikimedia.org/w/api.php?action=query&generator=search&gsrsearch=glacier+filetype:video",
        "recommended_labs": ["geofilms", "neural-scene-lab", "omnilayer"],
        "learning_objectives": ["depth_dibr_vr", "alpine_snow_specular", "aerial_camera_parallax"],
        "description": "4.0 MB CC0 aerial flyover of snow-covered Mount Hood stratovolcano ridges, ideal for depth-parallax and 35mm cinema grading.",
    },

    # =========================================================================
    # 4. WILDLIFE & ORGANIC MOTION (7)
    # =========================================================================
    {
        "id": "usfws-bald-eagle-flight",
        "title": "USFWS Bald Eagle (Haliaeetus leucocephalus) Wildlife Footage",
        "category": "wildlife_organic_motion",
        "source_agency": "USFWS",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.fws.gov/guidance/policies-and-regulations",
        "url": "https://archive.org/details/BaldEaglehaliaeetusLeucocephalus",
        "archive_id": "BaldEaglehaliaeetusLeucocephalus",
        "discovery_endpoint": "https://archive.org/advancedsearch.php?q=creator:%22U.S.+Fish+and+Wildlife+Service%22+AND+mediatype:movies",
        "recommended_labs": ["neural-scene-lab", "geofilms", "story-harnesses"],
        "learning_objectives": ["non_human_pose_elasticity", "avian_wing_optical_flow", "feather_detail_denoising"],
        "description": "Public-domain U.S. Fish and Wildlife Service natural-history video of Bald Eagle perched and airborne organic motion.",
    },
    {
        "id": "usfws-cabeza-prieta-refuge",
        "title": "USFWS Cabeza Prieta National Wildlife Refuge Desert Wilderness",
        "category": "wildlife_organic_motion",
        "source_agency": "USFWS",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.fws.gov/guidance/policies-and-regulations",
        "url": "https://archive.org/details/gov.fws.aws.3.6",
        "archive_id": "gov.fws.aws.3.6",
        "discovery_endpoint": "https://archive.org/advancedsearch.php?q=creator:%22U.S.+Fish+and+Wildlife+Service%22+AND+mediatype:movies",
        "recommended_labs": ["geofilms", "neural-scene-lab", "story-harnesses"],
        "learning_objectives": ["desert_wildlife_tracking", "heat_shimmer_optics", "natural_lighting_grading"],
        "description": "USFWS documentary showcasing Sonoran desert pronghorn, bighorn sheep, and arid canyon terrain.",
    },
    {
        "id": "usfws-wildlife-refuge-system",
        "title": "USFWS National Wildlife Refuge System Documentary",
        "category": "wildlife_organic_motion",
        "source_agency": "USFWS",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.fws.gov/guidance/policies-and-regulations",
        "url": "https://archive.org/details/gov.fws.aws.2.3",
        "archive_id": "gov.fws.aws.2.3",
        "discovery_endpoint": "https://archive.org/advancedsearch.php?q=creator:%22U.S.+Fish+and+Wildlife+Service%22+AND+mediatype:movies",
        "recommended_labs": ["geofilms", "story-harnesses", "neural-scene-lab"],
        "learning_objectives": ["wetland_waterfowl_flocking", "non_human_pose_elasticity", "editorial_story_beats"],
        "description": "Public-domain USFWS survey of wetlands, migratory waterfowl flocks, and coastal sanctuaries.",
    },
    {
        "id": "nps-denali-wilderness",
        "title": "NPS Denali Wilderness (Subarctic Wildlife & Alpine Motion)",
        "category": "wildlife_organic_motion",
        "source_agency": "NPS",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.nps.gov/aboutus/disclaimer.htm",
        "url": "https://archive.org/details/denaliwilderness",
        "archive_id": "denaliwilderness",
        "discovery_endpoint": "https://archive.org/advancedsearch.php?q=creator:%22National+Park+Service%22+AND+mediatype:movies",
        "recommended_labs": ["geofilms", "neural-scene-lab", "story-harnesses"],
        "learning_objectives": ["quadruped_gait_tracking", "tundra_lighting_variation", "depth_dibr_vr"],
        "description": "National Park Service film featuring Alaskan wildlife movement across alpine tundra, braided glacial rivers, and mountains.",
    },
    {
        "id": "nps-california-gray-whale",
        "title": "NPS The California Gray Whale (Marine Migration & Fluid Motion)",
        "category": "wildlife_organic_motion",
        "source_agency": "NPS",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.nps.gov/aboutus/disclaimer.htm",
        "url": "https://archive.org/details/gov.ntis.ava01336vnb1",
        "archive_id": "gov.ntis.ava01336vnb1",
        "discovery_endpoint": "https://archive.org/advancedsearch.php?q=creator:%22National+Park+Service%22+AND+whale+AND+mediatype:movies",
        "recommended_labs": ["neural-scene-lab", "phonk-studio", "geofilms"],
        "learning_objectives": ["marine_mammal_fluid_interaction", "non_human_pose_elasticity", "ocean_surface_spray"],
        "description": "National Park Service coastal marine documentary following gray whale surfacing, fluke hydrodynamics, and kelp ecosystems.",
    },
    {
        "id": "nps-mount-rainier-fire-and-ice",
        "title": "NPS Mount Rainier: Fire and Ice",
        "category": "wildlife_organic_motion",
        "source_agency": "NPS",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.nps.gov/aboutus/disclaimer.htm",
        "url": "https://archive.org/details/WaSeUMC8399FireandIceCorrected",
        "archive_id": "WaSeUMC8399FireandIceCorrected",
        "discovery_endpoint": "https://archive.org/advancedsearch.php?q=creator:%22National+Park+Service%22+AND+glacier+AND+mediatype:movies",
        "recommended_labs": ["geofilms", "story-harnesses", "omnilayer"],
        "learning_objectives": ["subalpine_ecology_motion", "glacier_meltwater_flow", "cinema_color_grading"],
        "description": "National Park Service film spanning volcanic geology, alpine meadows, glacial melt streams, and Pacific Northwest fauna.",
    },
    {
        "id": "nasa-iss-bird-migrations",
        "title": "NASA: Space Station Images Trace Bird Migrations",
        "category": "wildlife_organic_motion",
        "source_agency": "NASA",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.nasa.gov/nasa-brand-center/images-and-media/",
        "url": "https://images.nasa.gov/details/jsc2021m000152_Space_Station_Images_Trace_Bird_Migrations-MP4",
        "nasa_id": "jsc2021m000152_Space_Station_Images_Trace_Bird_Migrations-MP4",
        "prefer_nasa_tags": ("~mobile.mp4", "~preview.mp4"),
        "discovery_endpoint": "https://images-api.nasa.gov/search?media_type=video&q=Earth+from+Space+ISS",
        "recommended_labs": ["geofilms", "story-harnesses", "neural-scene-lab"],
        "learning_objectives": ["ecological_remote_sensing", "avian_flocking_motion", "multisource_compositing"],
        "description": "NASA Johnson Space Center feature connecting ISS orbital Earth observations with seasonal bird migration corridors.",
    },

    # =========================================================================
    # 5. 3D GROUND-TRUTH & VIDEO CODEC BENCHMARKS (10)
    # =========================================================================
    {
        "id": "blender-studio-big-buck-bunny",
        "title": "Blender Studio Open Movie: Big Buck Bunny",
        "category": "3d_ground_truth_codec_benchmarks",
        "source_agency": "Blender Studio",
        "license": "CC-BY 3.0",
        "license_url": "https://creativecommons.org/licenses/by/3.0/",
        "url": "https://studio.blender.org/films/big-buck-bunny/",
        "discovery_endpoint": "https://studio.blender.org/films/",
        "recommended_labs": ["neural-scene-lab", "omnilayer", "phonk-studio"],
        "learning_objectives": ["3d_fur_foliage_ground_truth", "codec_rate_distortion", "stereo_parallax"],
        "description": "Canonical CC-BY 3.0 open-source 3D animated short with downloadable .blend assets, grass/fur geometry, and 60fps 4K masters.",
    },
    {
        "id": "blender-studio-sintel",
        "title": "Blender Studio Open Movie: Sintel",
        "category": "3d_ground_truth_codec_benchmarks",
        "source_agency": "Blender Studio",
        "license": "CC-BY 3.0",
        "license_url": "https://creativecommons.org/licenses/by/3.0/",
        "url": "https://studio.blender.org/films/sintel/",
        "discovery_endpoint": "https://studio.blender.org/films/",
        "recommended_labs": ["neural-scene-lab", "omnilayer", "story-harnesses"],
        "learning_objectives": ["optical_flow_tracking", "depth_dibr_vr", "volumetric_snow_and_fire"],
        "description": "Foundation dataset behind the MPI-Sintel optical flow and stereo depth benchmark; full 3D production scenes licensed CC-BY 3.0.",
    },
    {
        "id": "blender-studio-tears-of-steel",
        "title": "Blender Studio Open Movie: Tears of Steel (Live-Action + 3D VFX)",
        "category": "3d_ground_truth_codec_benchmarks",
        "source_agency": "Blender Studio",
        "license": "CC-BY 3.0",
        "license_url": "https://creativecommons.org/licenses/by/3.0/",
        "url": "https://studio.blender.org/films/tears-of-steel/",
        "discovery_endpoint": "https://studio.blender.org/films/",
        "recommended_labs": ["omnilayer", "neural-scene-lab", "phonk-studio"],
        "learning_objectives": ["live_action_cg_compositing", "camera_tracking_ground_truth", "35mm_cinema_grading"],
        "description": "4K live-action sci-fi short with open VFX plates, motion-tracking cameras, and Blender CGI overlays under CC-BY 3.0.",
    },
    {
        "id": "blender-studio-spring",
        "title": "Blender Studio Open Movie: Spring",
        "category": "3d_ground_truth_codec_benchmarks",
        "source_agency": "Blender Studio",
        "license": "CC-BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "url": "https://studio.blender.org/films/spring/",
        "discovery_endpoint": "https://studio.blender.org/films/",
        "recommended_labs": ["neural-scene-lab", "omnilayer", "phonk-studio"],
        "learning_objectives": ["volumetric_fog_scattering", "character_rig_deformations", "depth_dibr_vr"],
        "description": "CC-BY 4.0 Blender 2.8+ showcase featuring dense misty hills, stylized foliage wind dynamics, and clean expressive rigging.",
    },
    {
        "id": "blender-studio-charge",
        "title": "Blender Studio Open Movie: Charge",
        "category": "3d_ground_truth_codec_benchmarks",
        "source_agency": "Blender Studio",
        "license": "CC-BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "url": "https://studio.blender.org/films/charge/",
        "discovery_endpoint": "https://studio.blender.org/films/",
        "recommended_labs": ["omnilayer", "neural-scene-lab", "phonk-studio"],
        "learning_objectives": ["emissive_pbr_lighting", "cloth_and_spark_dynamics", "hyper_real_shader_eval"],
        "description": "Photorealistic dark-factory action short rendered in Cycles under CC-BY 4.0, ideal for hyper-real lighting & emissive neural shaders.",
    },
    {
        "id": "blender-studio-sprite-fright",
        "title": "Blender Studio Open Movie: Sprite Fright",
        "category": "3d_ground_truth_codec_benchmarks",
        "source_agency": "Blender Studio",
        "license": "CC-BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "url": "https://studio.blender.org/films/sprite-fright/",
        "discovery_endpoint": "https://studio.blender.org/films/",
        "recommended_labs": ["neural-scene-lab", "omnilayer", "story-harnesses"],
        "learning_objectives": ["night_forest_bioluminescence", "stylized_subsurface_skin", "multi_character_motion"],
        "description": "CC-BY 4.0 nocturnal woodland comedy-horror short with glowing sprites, dense foliage, and expressive multi-character animation.",
    },
    {
        "id": "xiph-derf-bus-qcif-15fps",
        "title": "Xiph.org Derf Benchmark: Bus (QCIF 15fps Uncompressed Y4M)",
        "category": "3d_ground_truth_codec_benchmarks",
        "source_agency": "Xiph.org",
        "license": "Xiph.org Open Research Test Media (BSD-like / Academic)",
        "license_url": "https://media.xiph.org/video/derf/",
        "url": "https://media.xiph.org/video/derf/#bus",
        "direct_asset_url": "https://media.xiph.org/video/derf/y4m/bus_qcif_15fps.y4m",
        "discovery_endpoint": "https://media.xiph.org/video/derf/",
        "recommended_labs": ["omnilayer", "neural-scene-lab"],
        "learning_objectives": ["optical_flow_tracking", "codec_rate_distortion", "camera_pan_motion_vectors"],
        "description": "Compact 2.85 MB uncompressed YUV4MPEG2 (.y4m) sequence tracking a fast-moving bus across high-frequency fence textures.",
    },
    {
        "id": "xiph-derf-coastguard-qcif",
        "title": "Xiph.org Derf Benchmark: Coastguard (Uncompressed Y4M)",
        "category": "3d_ground_truth_codec_benchmarks",
        "source_agency": "Xiph.org",
        "license": "Xiph.org Open Research Test Media (BSD-like / Academic)",
        "license_url": "https://media.xiph.org/video/derf/",
        "url": "https://media.xiph.org/video/derf/#coastguard",
        "direct_asset_url": "https://media.xiph.org/video/derf/y4m/coastguard_qcif.y4m",
        "discovery_endpoint": "https://media.xiph.org/video/derf/",
        "recommended_labs": ["omnilayer", "phonk-studio", "neural-scene-lab"],
        "learning_objectives": ["water_specular_ripples", "optical_flow_tracking", "codec_rate_distortion"],
        "description": "Standard uncompressed Y4M water-surface and dual-vessel pan sequence widely used for PSNR/VMAF and temporal denoising benchmarks.",
    },
    {
        "id": "xiph-derf-ducks-take-off-720p50",
        "title": "Xiph.org Derf Benchmark: Ducks Take Off (720p50 4:2:0 Y4M)",
        "category": "3d_ground_truth_codec_benchmarks",
        "source_agency": "Xiph.org",
        "license": "Xiph.org Open Research Test Media (BSD-like / Academic)",
        "license_url": "https://media.xiph.org/video/derf/",
        "url": "https://media.xiph.org/video/derf/#ducks_take_off",
        "direct_asset_url": "https://media.xiph.org/video/derf/y4m/ducks_take_off_420_720p50.y4m",
        "discovery_endpoint": "https://media.xiph.org/video/derf/",
        "recommended_labs": ["phonk-studio", "omnilayer", "neural-scene-lab"],
        "learning_objectives": ["caustics_shader", "high_entropy_water_splashes", "codec_rate_distortion"],
        "description": "Notoriously difficult 50 fps SVT/Xiph uncompressed water-ripple and wing-splash test sequence for encoder and neural denoiser stress testing.",
    },
    {
        "id": "xiph-derf-crowd-run-1080p50",
        "title": "Xiph.org Derf Benchmark: Crowd Run (1080p50 Uncompressed Y4M)",
        "category": "3d_ground_truth_codec_benchmarks",
        "source_agency": "Xiph.org",
        "license": "Xiph.org Open Research Test Media (BSD-like / Academic)",
        "license_url": "https://media.xiph.org/video/derf/",
        "url": "https://media.xiph.org/video/derf/#crowd_run",
        "direct_asset_url": "https://media.xiph.org/video/derf/y4m/crowd_run_1080p50.y4m",
        "discovery_endpoint": "https://media.xiph.org/video/derf/",
        "recommended_labs": ["neural-scene-lab", "omnilayer"],
        "learning_objectives": ["multi_human_occlusion_tracking", "optical_flow_tracking", "codec_rate_distortion"],
        "description": "1080p50 uncompressed crowd-motion reference sequence testing dense multi-person motion vectors, occlusions, and temporal stability.",
    },

    # =========================================================================
    # 6. HISTORICAL / ARCHIVAL FILM (7)
    # =========================================================================
    {
        "id": "nara-moonwalk-one-1970",
        "title": "NARA: Moonwalk One (ca. 1970, 35mm Archival Apollo Film)",
        "category": "historical_archival_film",
        "source_agency": "NARA",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.archives.gov/research/motion-pictures",
        "url": "https://archive.org/details/gov.archives.arc.1257628",
        "archive_id": "gov.archives.arc.1257628",
        "discovery_endpoint": "https://archive.org/advancedsearch.php?q=creator:%22National+Archives%22+AND+mediatype:movies",
        "recommended_labs": ["story-harnesses", "omnilayer", "geofilms"],
        "learning_objectives": ["film_grain_restoration", "35mm_photochemical_color", "archival_lower_thirds"],
        "description": "National Archives 35mm NASA/USIA documentary of Apollo 11 featuring authentic celluloid halation, grain structure, and archival telemetry.",
    },
    {
        "id": "nara-story-of-hoover-dam",
        "title": "NARA: The Story of Hoover Dam (Archival Engineering Film)",
        "category": "historical_archival_film",
        "source_agency": "NARA",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.archives.gov/research/motion-pictures",
        "url": "https://archive.org/details/gov.archives.arc.37058",
        "archive_id": "gov.archives.arc.37058",
        "discovery_endpoint": "https://archive.org/advancedsearch.php?q=creator:%22National+Archives%22+AND+mediatype:movies",
        "recommended_labs": ["story-harnesses", "geofilms", "omnilayer"],
        "learning_objectives": ["film_grain_restoration", "monochrome_contrast_grading", "archival_lower_thirds"],
        "description": "National Archives black-and-white civil engineering chronicle of Colorado River diversion tunnels and concrete dam construction.",
    },
    {
        "id": "nara-battle-of-midway-1942",
        "title": "NARA: The Battle of Midway (1942 Archival 16mm Kodachrome)",
        "category": "historical_archival_film",
        "source_agency": "NARA",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.archives.gov/research/motion-pictures",
        "url": "https://archive.org/details/gov.archives.arc.13196",
        "archive_id": "gov.archives.arc.13196",
        "discovery_endpoint": "https://archive.org/advancedsearch.php?q=creator:%22National+Archives%22+AND+mediatype:movies",
        "recommended_labs": ["story-harnesses", "omnilayer"],
        "learning_objectives": ["kodachrome_color_restoration", "film_grain_restoration", "temporal_flicker_removal"],
        "description": "U.S. Navy / NARA 1942 Kodachrome archival documentary exhibiting classic 16mm dye-coupler color response and optical weave.",
    },
    {
        "id": "nasa-apollo11-16mm-onboard",
        "title": "NASA Apollo 11 16mm Onboard DAC Flight Film",
        "category": "historical_archival_film",
        "source_agency": "NASA",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.nasa.gov/nasa-brand-center/images-and-media/",
        "url": "https://archive.org/details/Apollo1116mmOnboardFilm",
        "archive_id": "Apollo1116mmOnboardFilm",
        "discovery_endpoint": "https://archive.org/advancedsearch.php?q=collection:nasa+AND+mediatype:movies",
        "recommended_labs": ["story-harnesses", "geofilms", "omnilayer"],
        "learning_objectives": ["16mm_low_fps_interpolation", "film_grain_restoration", "lunar_descent_parallax"],
        "description": "Raw 16mm Data Acquisition Camera footage shot through the Lunar Module window during Apollo 11 descent and docking.",
    },
    {
        "id": "prelinger-about-bananas-1935",
        "title": "Prelinger Archives: About Bananas (1935 Public Domain Film)",
        "category": "historical_archival_film",
        "source_agency": "Prelinger Archives (Internet Archive)",
        "license": "Public Domain (Prelinger / Internet Archive)",
        "license_url": "https://creativecommons.org/licenses/publicdomain/",
        "url": "https://archive.org/details/AboutBan1935",
        "archive_id": "AboutBan1935",
        "discovery_endpoint": "https://archive.org/advancedsearch.php?q=collection:prelinger+AND+mediatype:movies+AND+licenseurl:*publicdomain*",
        "recommended_labs": ["story-harnesses", "omnilayer"],
        "learning_objectives": ["film_grain_restoration", "archival_scratch_inpainting", "archival_lower_thirds"],
        "description": "1935 Castle Films public-domain educational reel from the Prelinger collection demonstrating early 16mm monochrome tone curves.",
    },
    {
        "id": "prelinger-doctor-in-industry-1946",
        "title": "Prelinger Archives: Doctor in Industry (1946 Public Domain Film)",
        "category": "historical_archival_film",
        "source_agency": "Prelinger Archives (Internet Archive)",
        "license": "Public Domain (Prelinger / Internet Archive)",
        "license_url": "https://creativecommons.org/licenses/publicdomain/",
        "url": "https://archive.org/details/Doctorin1946",
        "archive_id": "Doctorin1946",
        "discovery_endpoint": "https://archive.org/advancedsearch.php?q=collection:prelinger+AND+mediatype:movies+AND+licenseurl:*publicdomain*",
        "recommended_labs": ["story-harnesses", "omnilayer"],
        "learning_objectives": ["film_grain_restoration", "studio_chiaroscuro_lighting", "archival_lower_thirds"],
        "description": "1946 Jam Handy industrial drama in the Prelinger public-domain archive with high-contrast monochrome tungsten lighting.",
    },
    {
        "id": "usace-success-story-archival",
        "title": "USACE: Success Story (U.S. Army Corps of Engineers Archival Film)",
        "category": "historical_archival_film",
        "source_agency": "USACE",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.usace.army.mil/Media/",
        "url": "https://archive.org/details/0859_Success_Story_10_33_22_18",
        "archive_id": "0859_Success_Story_10_33_22_18",
        "discovery_endpoint": "https://archive.org/advancedsearch.php?q=creator:%22U.S.+Army+Corps+of+Engineers%22+AND+mediatype:movies",
        "recommended_labs": ["story-harnesses", "geofilms"],
        "learning_objectives": ["archival_hydrology_footage", "film_grain_restoration", "archival_lower_thirds"],
        "description": "Public-domain U.S. Army Corps of Engineers documentary chronicling civil infrastructure and river-basin engineering.",
    },
    {
        "id": "nara-motion-pictures-portal",
        "title": "NARA Moving Image and Sound Holdings Reference Portal",
        "category": "historical_archival_film",
        "source_agency": "NARA",
        "license": "US Federal Government Public Domain (17 U.S.C. § 105)",
        "license_url": "https://www.archives.gov/research/motion-pictures",
        "url": "https://www.archives.gov/research/motion-pictures",
        "discovery_endpoint": "https://www.archives.gov/research/motion-pictures",
        "recommended_labs": ["story-harnesses", "geofilms", "omnilayer"],
        "learning_objectives": ["archival_provenance_verification", "film_grain_restoration", "newspaper_documentary_broll"],
        "description": "Official National Archives guide to public-domain US federal motion pictures, newsreels, and digitized archival film holdings.",
    },
]


def verify_entry(raw: dict[str, Any]) -> dict[str, Any]:
    """Resolve direct asset URL (if dynamic) and verify live HTTP 200 status."""
    entry = {k: v for k, v in raw.items() if k not in ("nasa_id", "prefer_nasa_tags", "archive_id")}
    if entry["license"] not in ALLOWED_LICENSES:
        raise ValueError(f"Disallowed license for {entry['id']}: {entry['license']}")
    if entry["category"] not in VALID_CATEGORIES:
        raise ValueError(f"Invalid category for {entry['id']}: {entry['category']}")
    if not set(entry["recommended_labs"]).issubset(VALID_LABS):
        raise ValueError(f"Invalid recommended_labs for {entry['id']}: {entry['recommended_labs']}")

    direct_url = entry.get("direct_asset_url")
    if not direct_url and raw.get("nasa_id"):
        direct_url = _resolve_nasa_direct_mp4(raw["nasa_id"], raw.get("prefer_nasa_tags", ("~mobile.mp4", "~preview.mp4", "~small.mp4")))
    elif not direct_url and raw.get("archive_id"):
        direct_url = _resolve_archive_direct_mp4(raw["archive_id"])

    # Probe landing URL (strip fragment for HTTP request)
    probe_url = entry["url"].split("#", 1)[0]
    page_probe = _http_probe(probe_url)
    entry["http_status"] = page_probe.get("status", 0)
    entry["verified_at"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    if direct_url:
        asset_probe = _http_probe(direct_url)
        if asset_probe.get("status") == 200:
            entry["direct_asset_url"] = direct_url
            entry["direct_asset_http_status"] = 200
            if asset_probe.get("content_type"):
                entry["direct_asset_content_type"] = asset_probe["content_type"]
            if asset_probe.get("content_length_bytes") is not None:
                entry["direct_asset_bytes"] = asset_probe["content_length_bytes"]
                entry["direct_asset_mb"] = round(asset_probe["content_length_bytes"] / (1024 * 1024), 2)
        else:
            entry["direct_asset_url"] = None
            entry["direct_asset_http_status"] = asset_probe.get("status", 0)
    else:
        entry["direct_asset_url"] = None
        entry["direct_asset_http_status"] = None

    return entry


def build_markdown(catalog: dict[str, Any]) -> str:
    """Render human-readable catalog documentation (`catalog/OPEN_MEDIA_CATALOG.md`)."""
    lines: list[str] = [
        "# Teleion Open & Government Public-Domain Video Catalog",
        "",
        f"- **Generated (UTC):** `{catalog['generated_at']}`",
        f"- **Total Verified HTTP-200 Sources:** `{catalog['summary']['verified_http_200_count']}` / `{catalog['summary']['total_sources']}`",
        f"- **Direct Downloadable Asset URLs Verified (HTTP 200):** `{catalog['summary']['verified_direct_assets_count']}`",
        "- **License Guardrail:** 100% US Federal Government Public Domain (`17 U.S.C. § 105`), `CC0 1.0`, `CC-BY 3.0/4.0`, Prelinger Public Domain, or Xiph.org Open Benchmark Media.",
        "",
        "## Category Breakdown",
        "",
        "| Category | Sources | Direct Assets | Target Teleion Labs |",
        "|---|---:|---:|---|",
    ]
    entries = catalog["entries"]
    for cat_key, cat_label in VALID_CATEGORIES.items():
        cat_items = [e for e in entries if e["category"] == cat_key]
        direct_cnt = sum(1 for e in cat_items if e.get("direct_asset_http_status") == 200)
        labs = sorted({lab for e in cat_items for lab in e["recommended_labs"]})
        lines.append(f"| {cat_label} | {len(cat_items)} | {direct_cnt} | `{', '.join(labs)}` |")

    lines.append("")
    for cat_key, cat_label in VALID_CATEGORIES.items():
        cat_items = [e for e in entries if e["category"] == cat_key]
        lines.extend([
            f"## {cat_label} ({len(cat_items)})",
            "",
            "| ID | Title | Agency | License | Page | Direct Asset | Labs | Learning Objectives |",
            "|---|---|---|---|---|---|---|---|",
        ])
        for e in cat_items:
            page_md = f"[HTTP {e['http_status']}]({e['url']})"
            if e.get("direct_asset_url"):
                sz = f" ({e['direct_asset_mb']} MB)" if e.get("direct_asset_mb") is not None else ""
                asset_md = f"[Direct{sz}]({e['direct_asset_url']})"
            else:
                asset_md = "Portal / Multi-file"
            labs_md = ", ".join(f"`{l}`" for l in e["recommended_labs"])
            obj_md = ", ".join(f"`{o}`" for o in e["learning_objectives"][:3])
            lines.append(
                f"| `{e['id']}` | {e['title']} | {e['source_agency']} | {e['license']} | {page_md} | {asset_md} | {labs_md} | {obj_md} |"
            )
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def run_scout(output_json: Path, output_md: Path, max_workers: int = 8) -> dict[str, Any]:
    verified: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        results = list(pool.map(verify_entry, CANDIDATE_SOURCES))

    for res in results:
        if res["http_status"] == 200:
            verified.append(res)
        else:
            dropped.append({"id": res["id"], "url": res["url"], "http_status": res["http_status"]})

    by_category = {k: sum(1 for e in verified if e["category"] == k) for k in VALID_CATEGORIES}
    by_agency: dict[str, int] = {}
    by_license: dict[str, int] = {}
    for e in verified:
        by_agency[e["source_agency"]] = by_agency.get(e["source_agency"], 0) + 1
        by_license[e["license"]] = by_license.get(e["license"], 0) + 1

    catalog = {
        "schema_version": "1.0.0",
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "license_policy": "US Federal Government Public Domain (17 U.S.C. § 105), CC0, CC-BY 3.0/4.0, Prelinger PD, and Xiph.org Open Benchmark Media only.",
        "categories": VALID_CATEGORIES,
        "summary": {
            "total_sources": len(verified),
            "verified_http_200_count": sum(1 for e in verified if e["http_status"] == 200),
            "verified_direct_assets_count": sum(1 for e in verified if e.get("direct_asset_http_status") == 200),
            "dropped_non_200_count": len(dropped),
            "by_category": by_category,
            "by_agency": dict(sorted(by_agency.items())),
            "by_license": dict(sorted(by_license.items())),
        },
        "dropped": dropped,
        "entries": verified,
    }

    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    output_md.write_text(build_markdown(catalog), encoding="utf-8")
    return catalog


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build and live-verify the public-domain & open-source video catalog.")
    parser.add_argument("--out-json", type=Path, default=REPO_ROOT / "catalog" / "open_video_catalog.json")
    parser.add_argument("--out-md", type=Path, default=REPO_ROOT / "catalog" / "OPEN_MEDIA_CATALOG.md")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args(argv)

    catalog = run_scout(args.out_json, args.out_md, max_workers=args.workers)
    s = catalog["summary"]
    print(
        f"Catalog verified: {s['verified_http_200_count']}/{s['total_sources']} HTTP 200 | "
        f"direct_assets={s['verified_direct_assets_count']} | dropped={s['dropped_non_200_count']}"
    )
    print("By category:", json.dumps(s["by_category"]))
    if catalog["dropped"]:
        print("Dropped:", json.dumps(catalog["dropped"], indent=2))
    return 0 if s["verified_http_200_count"] >= 35 else 1


if __name__ == "__main__":
    raise SystemExit(main())
