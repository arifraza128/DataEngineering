"""Level 1 & Level 2 Exact & Canonical URL duplicate matching (Phase 10)."""

from __future__ import annotations

from data_engineering.schemas.opportunity import OpportunitySchema
from data_engineering.transformation.clean import canonicalize_url


def source_identity_key(opp: OpportunitySchema) -> str:
    """Stable Level 1 source key."""
    return f"{opp.sourceId.strip().lower()}::{opp.sourceOpportunityId.strip()}"


def canonical_url_key(opp: OpportunitySchema) -> str | None:
    """Stable Level 2 normalized URL key (strips tracking params/fragments only)."""
    url = opp.canonicalUrl or opp.applicationUrl
    return canonicalize_url(url) if url else None
