"""Multi-strategy hook generator grounded strictly in verified claims."""

from __future__ import annotations

import re
from typing import Dict, List

from .schema import HookVariant, VerifiedClaim


def _spoken_duration(text: str, wpm: float = 145.0) -> float:
    words = len(re.findall(r"\S+", text))
    return round(max(2.5, (words / wpm) * 60.0 + 0.6), 1)


def _trim_sentence(text: str, max_chars: int = 135) -> str:
    t = re.sub(r"\s+", " ", text).strip()
    if len(t) <= max_chars:
        return t
    cut = t[:max_chars].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + "..."


def generate_hooks(
    title: str,
    claims: List[VerifiedClaim],
    medium: str,
    context: Dict[str, str] | None = None,
) -> List[HookVariant]:
    """Generate 3 distinct source-anchored hook variants:
    1. contrarian_metric (lead with a surprising number, date, or scale)
    2. curiosity_gap (pose the central mystery or structural question)
    3. visual_immersion (drop immediately into the defining image or scene)
    """
    ctx = context or {}
    metric_claims = [c for c in claims if c.numeric_values or c.date_mentions]
    quote_claims = [c for c in claims if c.category == "quote"]
    lead_claim = claims[0] if claims else None
    metric_claim = metric_claims[0] if metric_claims else lead_claim
    second_claim = claims[1] if len(claims) > 1 else lead_claim

    # 1. Contrarian / Metric Hook
    if medium == "article" and metric_claim:
        metric_line = ctx.get("metric_hook") or _trim_sentence(metric_claim.text, 140)
        metric_visual = ctx.get(
            "metric_visual",
            "Split-screen comparison with animated data counter locking onto the headline figure.",
        )
    elif medium == "book" and lead_claim:
        metric_line = ctx.get("metric_hook") or (
            f"Before a single machine moves, {title} sets its central wager: {_trim_sentence(lead_claim.text, 110)}"
        )
        metric_visual = ctx.get(
            "metric_visual",
            "Tight macro push-in on a ticking brass dial before cutting wide to the opening room.",
        )
    elif medium == "newspaper" and metric_claim:
        dateline = ctx.get("dateline", "Archive Edition")
        metric_line = ctx.get("metric_hook") or (
            f"{dateline}. Front-page type announces what nobody could ignore: {_trim_sentence(metric_claim.text, 110)}"
        )
        metric_visual = ctx.get(
            "metric_visual",
            "Rapid archival macro pan across newsprint halftone dots, snapping sharp onto the banner headline.",
        )
    elif medium == "github" and metric_claim:
        metric_line = ctx.get("metric_hook") or _trim_sentence(metric_claim.text, 138)
        metric_visual = ctx.get(
            "metric_visual",
            "Terminal benchmark bar chart filling live beside the rendered visual output.",
        )
    else:
        metric_line = _trim_sentence(metric_claim.text if metric_claim else title, 135)
        metric_visual = "Clean opening title plate overlaid on primary source imagery."

    # 2. Curiosity Gap Hook
    curiosity_line = ctx.get("curiosity_hook") or (
        f"Look closely at {title}. {_trim_sentence((second_claim or lead_claim).text, 118) if (second_claim or lead_claim) else ''}"
    ).strip()
    curiosity_visual = ctx.get(
        "curiosity_visual",
        "Hold on an unlabeled detail for two seconds before pulling back to reveal full scale.",
    )

    # 3. Visual Immersion Hook (always distinct from Hook 1 & Hook 2)
    third_claim = claims[2] if len(claims) > 2 else (second_claim or lead_claim)
    if quote_claims and not ctx.get("visual_hook"):
        q = quote_claims[0]
        visual_line = f"In the source's own words: {_trim_sentence(q.text, 122)}"
        visual_ids = [q.claim_id]
    elif medium == "article" and third_claim:
        visual_line = ctx.get("visual_hook") or (
            f"Picture the scene from above before a single chart appears: {_trim_sentence(third_claim.text, 118)}"
        )
        visual_ids = [third_claim.claim_id]
    elif medium == "github" and third_claim:
        visual_line = ctx.get("visual_hook") or (
            f"Skip the slides and watch what runs locally on one machine: {_trim_sentence(third_claim.text, 116)}"
        )
        visual_ids = [third_claim.claim_id]
    else:
        visual_line = ctx.get("visual_hook") or (
            f"Step inside the frame first: {_trim_sentence((third_claim.text if third_claim else title), 118)}"
        )
        visual_ids = [third_claim.claim_id] if third_claim else []
    visual_opener = ctx.get(
        "visual_opener",
        "Slow, uninterrupted establishing push-in with ambient room tone before voice enters.",
    )

    return [
        HookVariant(
            variant_id="H-01",
            strategy="contrarian_metric",
            title="Anchor With The Hard Figure",
            spoken_line=metric_line,
            visual_opener=metric_visual,
            duration_s=_spoken_duration(metric_line),
            claim_ids=[metric_claim.claim_id] if metric_claim else [],
        ),
        HookVariant(
            variant_id="H-02",
            strategy="curiosity_gap",
            title="Withhold Then Reveal",
            spoken_line=curiosity_line,
            visual_opener=curiosity_visual,
            duration_s=_spoken_duration(curiosity_line),
            claim_ids=[c.claim_id for c in [lead_claim, second_claim] if c][:2],
        ),
        HookVariant(
            variant_id="H-03",
            strategy="visual_immersion",
            title="Drop Straight Into The Frame",
            spoken_line=visual_line,
            visual_opener=visual_opener,
            duration_s=_spoken_duration(visual_line),
            claim_ids=visual_ids,
        ),
    ]
