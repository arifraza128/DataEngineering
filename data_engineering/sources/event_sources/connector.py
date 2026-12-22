"""Authorized Technical Events, Workshops & Certifications connector (Phase 2.6)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Iterator

from data_engineering.sources.base import BaseSourceConnector, RawOpportunityEnvelope


class EventSourceConnector(BaseSourceConnector):
    """Connector interface for authorized events, workshops, and certification feeds."""

    source_id = "event_feed"
    source_name = "Curated Events, Workshops & Certifications"
    default_category = "technical_event"

    def __init__(self, records: list[dict[str, Any]] | None = None) -> None:
        self._records = records or []

    def fetch_records(
        self,
        *,
        limit: int | None = None,
        since: datetime | None = None,
        category: str | None = None,
    ) -> Iterator[RawOpportunityEnvelope]:
        count = 0
        for idx, rec in enumerate(self._records, start=1):
            yield RawOpportunityEnvelope(
                source_id=self.source_id,
                source_name=self.source_name,
                source_category="events",
                source_opportunity_id=str(rec.get("id") or f"event_{idx}"),
                payload=rec,
                source_url=rec.get("sourceUrl") or rec.get("applicationUrl"),
                is_synthetic=bool(rec.get("isSynthetic", False)),
                data_environment=str(rec.get("dataEnvironment", "production")),
            )
            count += 1
            if limit is not None and count >= limit:
                return

    def map_to_canonical_dict(self, envelope: RawOpportunityEnvelope) -> dict[str, Any]:
        p = dict(envelope.payload)
        p.setdefault("sourceOpportunityId", envelope.source_opportunity_id)
        p.setdefault("sourceId", envelope.source_id)
        p.setdefault("sourceName", envelope.source_name)
        p.setdefault("sourceCategory", envelope.source_category)
        p.setdefault("category", self.default_category)
        p.setdefault("employmentType", "event_based")
        p["isSynthetic"] = envelope.is_synthetic
        p["dataEnvironment"] = envelope.data_environment
        return p
