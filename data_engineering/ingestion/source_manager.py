"""Source manager for failure-isolated multi-source execution (Phase 6)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from data_engineering.config.source_registry import SourceRegistry
from data_engineering.ingestion.retry_handler import execute_with_retry
from data_engineering.sources.base import BaseSourceConnector, RawOpportunityEnvelope


class SourceManager:
    """Registers connectors and executes them with fault isolation."""

    def __init__(self, registry: SourceRegistry | None = None) -> None:
        self.registry = registry or SourceRegistry()
        self._connectors: dict[str, BaseSourceConnector] = {}

    def register_connector(self, connector: BaseSourceConnector) -> None:
        self._connectors[connector.source_id] = connector

    def get_connector(self, source_id: str) -> BaseSourceConnector | None:
        return self._connectors.get(source_id)

    def list_connector_ids(self) -> list[str]:
        return list(self._connectors.keys())

    def collect_from_source(
        self,
        source_id: str,
        *,
        limit: int | None = None,
        since: datetime | None = None,
        category: str | None = None,
        max_retries: int = 2,
    ) -> tuple[list[RawOpportunityEnvelope], str | None]:
        """Collect records from one source; returns (envelopes, error_message_or_none)."""
        cfg = self.registry.get(source_id)
        if cfg is not None and not cfg.enabled:
            return [], f"Source '{source_id}' is disabled in source registry."

        connector = self._connectors.get(source_id)
        if connector is None:
            return [], f"No connector registered for source '{source_id}'."

        try:
            envelopes = execute_with_retry(
                lambda: list(connector.fetch_records(limit=limit, since=since, category=category)),
                max_attempts=max_retries,
                base_delay=0.05,
                max_delay=0.5,
            )
            self.registry.record_success(source_id)
            return envelopes, None
        except Exception as exc:  # noqa: BLE001
            err = f"{type(exc).__name__}: {exc}"
            self.registry.record_failure(source_id, err)
            return [], err

    def map_envelopes(
        self,
        source_id: str,
        envelopes: list[RawOpportunityEnvelope],
    ) -> list[dict[str, Any]]:
        connector = self._connectors[source_id]
        return [connector.map_to_canonical_dict(env) for env in envelopes]
