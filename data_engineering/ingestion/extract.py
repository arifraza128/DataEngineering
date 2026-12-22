"""Extraction coordinator with unique run IDs (Phase 6)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from data_engineering.ingestion.source_manager import SourceManager
from data_engineering.sources.base import RawOpportunityEnvelope


def generate_run_id(sequence: int = 1, now: datetime | None = None) -> str:
    """Generate run_id matching specification format: ingestion_YYYYMMDD_NNN."""
    dt = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    return f"ingestion_{dt.strftime('%Y%m%d')}_{sequence:03d}"


def extract_sources(
    source_manager: SourceManager,
    source_ids: list[str],
    *,
    limit_per_source: int | None = None,
    since: datetime | None = None,
    category: str | None = None,
) -> tuple[dict[str, list[RawOpportunityEnvelope]], list[dict[str, Any]]]:
    """Extract raw envelopes from each source independently, collecting errors without aborting."""
    collected: dict[str, list[RawOpportunityEnvelope]] = {}
    errors: list[dict[str, Any]] = []

    for sid in source_ids:
        envelopes, err = source_manager.collect_from_source(
            sid,
            limit=limit_per_source,
            since=since,
            category=category,
        )
        collected[sid] = envelopes
        if err:
            errors.append({"sourceId": sid, "stage": "extract", "error": err})

    return collected, errors
