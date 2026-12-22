"""Level 3 Content Fingerprint generation (Phase 10)."""

from __future__ import annotations

import hashlib
import re

from data_engineering.schemas.opportunity import OpportunitySchema

NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def _norm_token(value: str | None) -> str:
    if not value:
        return ""
    return NON_ALNUM_RE.sub(" ", value.lower()).strip()


def build_content_fingerprint(opp: OpportunitySchema) -> str:
    """Generate deterministic SHA-256 content fingerprint from normalized core attributes."""
    posted_day = opp.postedAt.strftime("%Y-%m-%d") if opp.postedAt else ""
    desc_prefix = _norm_token(opp.description)[:200]
    parts = [
        _norm_token(opp.organization),
        _norm_token(opp.title),
        _norm_token(opp.location),
        str(opp.category),
        posted_day,
        desc_prefix,
    ]
    joined = "|".join(parts)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()
