"""Canonical schema and validation for Content-to-Story harnesses."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

SCHEMA_VERSION = "1.0.0"


@dataclass
class SourceAnchor:
    source_id: str
    locator: str
    quote_excerpt: str
    char_start: int = -1
    char_end: int = -1
    url: str = ""


@dataclass
class VerifiedClaim:
    claim_id: str
    text: str
    category: str  # fact | metric | quote | date | architecture | scene
    anchor: SourceAnchor
    numeric_values: List[str] = field(default_factory=list)
    date_mentions: List[str] = field(default_factory=list)
    verified: bool = True


@dataclass
class HookVariant:
    variant_id: str
    strategy: str  # contrarian_metric | curiosity_gap | visual_immersion
    title: str
    spoken_line: str
    visual_opener: str
    duration_s: float
    claim_ids: List[str] = field(default_factory=list)


@dataclass
class LowerThird:
    line1: str
    line2: str
    date_label: str = ""
    source_credit: str = ""
    style: str = "documentary"  # documentary | archival | literary | technical


@dataclass
class AudioCue:
    cue_type: str  # music | sfx | ambience | voice_direction | pause
    timestamp_s: float
    duration_s: float
    description: str
    level_db: float = -18.0


@dataclass
class VisualAsset:
    asset_id: str
    kind: str  # photo | map | diagram | archival_scan | code_card | svg_frame | video
    path_or_url: str
    caption: str
    credit: str
    license: str = "Public Domain"


@dataclass
class Beat:
    beat_id: str
    phase: str  # hook | setup | escalation | pivot | proof | climax | resolution
    title: str
    summary: str
    target_duration_s: float
    tension_score: float  # 0.0 to 1.0
    claim_ids: List[str] = field(default_factory=list)


@dataclass
class Shot:
    shot_number: int
    beat_id: str
    label: str
    in_s: float
    out_s: float
    duration_s: float
    camera_move: str
    visual_treatment: str
    action: str
    narration: str
    sound_cues: List[str] = field(default_factory=list)
    lower_third: Optional[LowerThird] = None
    asset_ref: str = ""
    frame_svg: str = ""
    claim_ids: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ProvenanceRecord:
    source_path: str
    source_url: str
    source_sha256: str
    source_bytes: int
    source_license: str
    attribution: str
    ingested_at: str
    verified_claim_count: int = 0
    total_claim_count: int = 0
    all_claims_verified: bool = True
    failed_claim_ids: List[str] = field(default_factory=list)


@dataclass
class StoryPackage:
    harness: str
    story_id: str
    title: str
    subtitle: str
    logline: str
    source_title: str
    generated_at: str
    total_duration_s: float
    hooks: List[HookVariant]
    beats: List[Beat]
    claims: List[VerifiedClaim]
    shots: List[Shot]
    audio_map: List[AudioCue]
    assets: List[VisualAsset]
    provenance: ProvenanceRecord
    schema_version: str = SCHEMA_VERSION
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def validate(self) -> List[str]:
        errors: List[str] = []
        if not self.story_id or not self.title:
            errors.append("story_id and title must be non-empty")
        if len(self.hooks) < 3:
            errors.append(f"expected at least 3 hook variants, got {len(self.hooks)}")
        strategies = {h.strategy for h in self.hooks}
        if len(strategies) < 3:
            errors.append(f"hook variants must use 3 distinct strategies, got {sorted(strategies)}")
        if not self.claims:
            errors.append("claims list must be non-empty")
        claim_ids = {c.claim_id for c in self.claims}
        if not self.beats:
            errors.append("beats list must be non-empty")
        beat_ids = {b.beat_id for b in self.beats}
        if not self.shots:
            errors.append("shots list must be non-empty")

        prev_out = 0.0
        for idx, s in enumerate(self.shots, 1):
            if s.shot_number != idx:
                errors.append(f"shot {idx} has mismatched shot_number={s.shot_number}")
            if s.beat_id not in beat_ids:
                errors.append(f"shot {idx} references unknown beat_id={s.beat_id}")
            if s.duration_s <= 0:
                errors.append(f"shot {idx} has non-positive duration {s.duration_s}")
            if s.in_s < prev_out - 1e-3:
                errors.append(f"shot {idx} overlaps previous shot ({s.in_s} < {prev_out})")
            if abs((s.out_s - s.in_s) - s.duration_s) > 0.05:
                errors.append(f"shot {idx} duration mismatch: out-in={s.out_s - s.in_s:.3f} vs {s.duration_s:.3f}")
            for cid in s.claim_ids:
                if cid not in claim_ids:
                    errors.append(f"shot {idx} references unknown claim_id={cid}")
            prev_out = s.out_s

        if abs(self.total_duration_s - prev_out) > 0.15:
            errors.append(f"total_duration_s={self.total_duration_s} does not match final shot out_s={prev_out}")

        if len(self.provenance.source_sha256) != 64:
            errors.append("provenance.source_sha256 must be a 64-char SHA-256 hex digest")

        return errors
