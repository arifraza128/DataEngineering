"""Base interface for all Job Master opportunity source connectors."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


@dataclass
class RawOpportunityEnvelope:
    """Wraps a raw payload fetched from a source before Silver transformation."""

    source_id: str
    source_name: str
    source_category: str
    source_opportunity_id: str
    payload: dict[str, Any]
    fetched_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    source_url: str | None = None
    is_synthetic: bool = False
    data_environment: str = "production"


class BaseSourceConnector(ABC):
    """Abstract base class for independent, failure-isolated source connectors."""

    source_id: str = ""
    source_name: str = ""
    default_category: str = "full_time_job"
    supports_date_filter: bool = False
    supports_category_filter: bool = False

    @abstractmethod
    def fetch_records(
        self,
        *,
        limit: int | None = None,
        since: datetime | None = None,
        category: str | None = None,
    ) -> Iterator[RawOpportunityEnvelope]:
        """Yield raw opportunity envelopes from this source."""

    @abstractmethod
    def map_to_canonical_dict(self, envelope: RawOpportunityEnvelope) -> dict[str, Any]:
        """Map a raw payload into an uncleaned dictionary matching unified schema field names."""
