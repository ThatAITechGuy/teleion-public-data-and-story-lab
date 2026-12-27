---
name: newspaper-to-story
description: Convert a historical or modern newspaper clipping, public-affairs dispatch, or OCR broadsheet into an archival documentary StoryPackage separating masthead, headline, dateline, byline, verified facts, and direct quotes—complete with chronological evidence timeline, map-to-ground cue sheet, attribution cards, and interactive storyboard.
---

# Newspaper-to-Story Harness

## When to Use
Use this skill for digitized broadsheets (e.g., Chronicling America / Library of Congress), agency press releases (USACE, Census, DVIDS), or modern journalistic clippings that need tight chronological and geographic grounding.

## Archival Discipline Rules
1. **Strict structural separation**: Keep `masthead`, `headline`, `dateline_location`, `dateline_date`, and `byline` as distinct metadata fields.
2. **Map-to-ground interoperability**: Emit `render_manifest.map_to_ground_cue_sheet` with WGS84 coordinates and 5 USGS zoom spans (`1,980 km → 1.4 km`) ready for `geofilms/src/map_source.py`.
3. **Never conflate basemap dates with historical dates**: USGS composite tiles are labeled as basemap layers; archival capture dates attach strictly to the clipping and dated media.

## CLI Workflow
```bash
cd /Users/taylor/projects/teleion-generation/atlas/week/story_harnesses
python3 newspaper_to_story.py <clipping.html|txt|url> --out outputs/<slug> --masthead "<Publisher>" --coords "<lat,lon>"
```

## Outputs Produced
- `story.json` (including separated masthead/dateline/byline and `map_to_ground_cue_sheet`)
- `shot_list.csv`, `narration.md`, `captions.en.srt`, `captions.en.vtt`
- `frames/shot-01.svg`..`shot-05.svg` & `storyboard.html`
