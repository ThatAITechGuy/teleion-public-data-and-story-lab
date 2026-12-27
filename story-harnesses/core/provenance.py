"""Strict source provenance hashing, anchor locating, and claim verification."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

from .schema import ProvenanceRecord, SourceAnchor, StoryPackage, VerifiedClaim

_WS_RE = re.compile(r"\s+")
_NUM_RE = re.compile(r"\b\d[\d,\.]*%?\b")
_DATE_RE = re.compile(
    r"\b(?:"
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
    r"\s+\d{1,2},?\s+\d{4}"
    r"|(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
    r"\s+\d{4}"
    r"|(?:1[789]\d{2}|20[0-2]\d)"
    r")\b"
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> Tuple[str, int]:
    data = path.read_bytes()
    return sha256_bytes(data), len(data)


def normalize_ws(text: str) -> str:
    return _WS_RE.sub(" ", text).strip()


def extract_numbers(text: str) -> List[str]:
    return list(dict.fromkeys(_NUM_RE.findall(text)))


def extract_dates(text: str) -> List[str]:
    return list(dict.fromkeys(_DATE_RE.findall(text)))


def locate_anchor(
    source_text: str,
    excerpt: str,
    source_id: str,
    locator: str,
    url: str = "",
) -> SourceAnchor:
    """Locate an excerpt inside source_text and return exact character offsets."""
    clean_excerpt = normalize_ws(excerpt)
    idx = source_text.find(excerpt)
    if idx >= 0:
        return SourceAnchor(
            source_id=source_id,
            locator=locator,
            quote_excerpt=clean_excerpt[:260],
            char_start=idx,
            char_end=idx + len(excerpt),
            url=url,
        )

    # Whitespace-normalized search mapped back approximately to raw text
    norm_source = normalize_ws(source_text)
    probe = clean_excerpt[:140]
    nidx = norm_source.find(probe)
    if nidx >= 0:
        return SourceAnchor(
            source_id=source_id,
            locator=locator,
            quote_excerpt=clean_excerpt[:260],
            char_start=nidx,
            char_end=nidx + len(probe),
            url=url,
        )

    # Case-insensitive fallback on first 80 chars
    short = clean_excerpt[:80].lower()
    lidx = norm_source.lower().find(short)
    if lidx >= 0:
        return SourceAnchor(
            source_id=source_id,
            locator=locator,
            quote_excerpt=clean_excerpt[:260],
            char_start=lidx,
            char_end=lidx + len(short),
            url=url,
        )

    return SourceAnchor(
        source_id=source_id,
        locator=locator,
        quote_excerpt=clean_excerpt[:260],
        char_start=-1,
        char_end=-1,
        url=url,
    )


def verify_claim_against_source(claim: VerifiedClaim, source_text: str) -> bool:
    """Strictly verify that a claim's excerpt and numeric values exist in source_text."""
    norm_source = normalize_ws(source_text).lower()
    excerpt = normalize_ws(claim.anchor.quote_excerpt).lower()
    if not excerpt or len(excerpt) < 8:
        return False

    # Check primary excerpt slice (up to 120 chars) against normalized source text
    probe = excerpt[:120]
    if probe not in norm_source:
        # Try stripping punctuation quirks (smart quotes, dashes)
        def clean_punct(s: str) -> str:
            return re.sub(r"[^\w\s]", "", s)

        if clean_punct(probe[:80]) not in clean_punct(norm_source):
            return False

    # Every numeric token claimed must appear in the source text
    for num in claim.numeric_values:
        bare = num.rstrip("%")
        if bare not in source_text and bare.replace(",", "") not in source_text.replace(",", ""):
            return False

    return True


def audit_package_provenance(package: StoryPackage, source_text: str) -> Dict[str, object]:
    """Verify every claim in a StoryPackage against source_text and update provenance record."""
    verified = 0
    failed: List[str] = []
    for claim in package.claims:
        ok = verify_claim_against_source(claim, source_text)
        claim.verified = ok
        if ok:
            verified += 1
        else:
            failed.append(claim.claim_id)

    total = len(package.claims)
    package.provenance.verified_claim_count = verified
    package.provenance.total_claim_count = total
    package.provenance.failed_claim_ids = failed
    package.provenance.all_claims_verified = (total > 0 and len(failed) == 0)

    return {
        "story_id": package.story_id,
        "harness": package.harness,
        "source_path": package.provenance.source_path,
        "source_url": package.provenance.source_url,
        "source_sha256": package.provenance.source_sha256,
        "source_bytes": package.provenance.source_bytes,
        "source_license": package.provenance.source_license,
        "attribution": package.provenance.attribution,
        "ingested_at": package.provenance.ingested_at,
        "total_claims": total,
        "verified_claims": verified,
        "failed_claim_ids": failed,
        "coverage_ratio": round(verified / total, 4) if total else 0.0,
        "all_passed": package.provenance.all_claims_verified,
    }


def make_provenance(
    source_path: str,
    source_url: str,
    source_bytes: bytes,
    source_license: str,
    attribution: str,
) -> ProvenanceRecord:
    return ProvenanceRecord(
        source_path=source_path,
        source_url=source_url,
        source_sha256=sha256_bytes(source_bytes),
        source_bytes=len(source_bytes),
        source_license=source_license,
        attribution=attribution,
        ingested_at=utc_now_iso(),
    )
