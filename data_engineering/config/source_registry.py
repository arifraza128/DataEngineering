"""Source Registry management (Phase 2.7).

Maintains all authorized sources, rate limits, license/attribution metadata,
enabled/disabled toggles, and last execution timestamps.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from data_engineering.schemas.source_record import SourceConfig, SourceType


DEFAULT_SOURCES: list[SourceConfig] = [
    SourceConfig(
        sourceId="greenhouse",
        sourceName="Greenhouse Job Board API",
        sourceType=SourceType.GREENHOUSE,
        enabled=True,
        supportedCategories=["full_time_job", "part_time_job", "internship"],
        endpoint="https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs",
        authConfigRef="GREENHOUSE_BOARDS",
        rateLimitPerMinute=60,
        attributionRequired=False,
        licenseNote="Published employer job boards; verify board terms.",
    ),
    SourceConfig(
        sourceId="lever",
        sourceName="Lever Postings API",
        sourceType=SourceType.LEVER,
        enabled=True,
        supportedCategories=["full_time_job", "part_time_job", "internship"],
        endpoint="https://api.lever.co/v0/postings/{site}",
        authConfigRef="LEVER_SITES",
        rateLimitPerMinute=60,
        attributionRequired=False,
        licenseNote="Published employer postings; availability depends on employer site.",
    ),
    SourceConfig(
        sourceId="adzuna",
        sourceName="Adzuna Jobs API",
        sourceType=SourceType.ADZUNA,
        enabled=True,
        supportedCategories=["full_time_job", "part_time_job", "internship"],
        endpoint="https://api.adzuna.com/v1/api/jobs/{country}/search/{page}",
        authConfigRef="ADZUNA_APP_ID,ADZUNA_APP_KEY",
        rateLimitPerMinute=25,
        attributionRequired=True,
        licenseNote="Authenticated API; obey plan, region, rate limit and display terms.",
    ),
    SourceConfig(
        sourceId="rss_feed",
        sourceName="Authorized RSS/Atom Feeds",
        sourceType=SourceType.RSS,
        enabled=True,
        supportedCategories=[
            "full_time_job",
            "internship",
            "hackathon",
            "technical_event",
            "workshop",
            "certification",
        ],
        endpoint=None,
        rateLimitPerMinute=30,
        attributionRequired=True,
        licenseNote="Only ingest authorized RSS/Atom feeds with clear attribution.",
    ),
    SourceConfig(
        sourceId="csv_import",
        sourceName="Authorized CSV/JSON Dataset Import",
        sourceType=SourceType.CSV,
        enabled=True,
        supportedCategories=[
            "full_time_job",
            "part_time_job",
            "internship",
            "hackathon",
            "competition",
            "technical_event",
            "workshop",
            "certification",
        ],
        rateLimitPerMinute=1000,
        attributionRequired=True,
        licenseNote="Verify dataset license (e.g., CC BY 4.0 / CC BY-NC-SA 4.0) before production use.",
    ),
    SourceConfig(
        sourceId="internship_feed",
        sourceName="Curated Internship Sources",
        sourceType=SourceType.INTERNSHIP,
        enabled=True,
        supportedCategories=["internship"],
        rateLimitPerMinute=60,
        attributionRequired=True,
        licenseNote="Authorized partner feeds or administrator-curated imports.",
    ),
    SourceConfig(
        sourceId="hackathon_feed",
        sourceName="Curated Hackathon & Competition Sources",
        sourceType=SourceType.HACKATHON,
        enabled=True,
        supportedCategories=["hackathon", "competition"],
        rateLimitPerMinute=60,
        attributionRequired=True,
        licenseNote="Authorized hackathon/competition APIs or CSV/JSON imports.",
    ),
    SourceConfig(
        sourceId="event_feed",
        sourceName="Curated Events, Workshops & Certifications",
        sourceType=SourceType.EVENT,
        enabled=True,
        supportedCategories=["technical_event", "workshop", "certification"],
        rateLimitPerMinute=60,
        attributionRequired=True,
        licenseNote="Authorized event/workshop/certification feeds or admin imports.",
    ),
    SourceConfig(
        sourceId="synthetic_generator",
        sourceName="Synthetic Opportunity Generator",
        sourceType=SourceType.SYNTHETIC,
        enabled=True,
        supportedCategories=[
            "full_time_job",
            "part_time_job",
            "internship",
            "hackathon",
            "competition",
            "technical_event",
            "workshop",
            "certification",
        ],
        rateLimitPerMinute=10000,
        attributionRequired=False,
        licenseNote="Test-only synthetic fixtures; strictly isolated from production.",
    ),
]


class SourceRegistry:
    """In-memory + JSON-persisted registry of data sources."""

    def __init__(
        self,
        sources: Iterable[SourceConfig] | None = None,
        registry_path: Path | None = None,
    ) -> None:
        self._registry_path = registry_path
        self._sources: dict[str, SourceConfig] = {}
        for src in sources if sources is not None else DEFAULT_SOURCES:
            self._sources[src.sourceId] = src.model_copy(deep=True)
        if registry_path and registry_path.exists():
            self.load(registry_path)

    def list_sources(self, enabled_only: bool = False) -> list[SourceConfig]:
        items = list(self._sources.values())
        if enabled_only:
            return [s for s in items if s.enabled]
        return items

    def get(self, source_id: str) -> SourceConfig | None:
        return self._sources.get(source_id)

    def register(self, source: SourceConfig) -> None:
        self._sources[source.sourceId] = source
        self._persist_if_configured()

    def set_enabled(self, source_id: str, enabled: bool) -> SourceConfig:
        if source_id not in self._sources:
            raise KeyError(f"Unknown sourceId: {source_id}")
        self._sources[source_id].enabled = enabled
        self._persist_if_configured()
        return self._sources[source_id]

    def record_success(self, source_id: str, when: datetime | None = None) -> None:
        if source_id in self._sources:
            self._sources[source_id].lastSuccessfulExecution = when or datetime.now(timezone.utc)
            self._sources[source_id].lastErrorMessage = None
            self._persist_if_configured()

    def record_failure(self, source_id: str, error_message: str, when: datetime | None = None) -> None:
        if source_id in self._sources:
            self._sources[source_id].lastFailure = when or datetime.now(timezone.utc)
            self._sources[source_id].lastErrorMessage = error_message[:500]
            self._persist_if_configured()

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = [src.model_dump(mode="json") for src in self._sources.values()]
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def load(self, path: Path) -> None:
        raw = json.loads(path.read_text(encoding="utf-8"))
        for item in raw:
            cfg = SourceConfig.model_validate(item)
            self._sources[cfg.sourceId] = cfg

    def _persist_if_configured(self) -> None:
        if self._registry_path is not None:
            self.save(self._registry_path)
