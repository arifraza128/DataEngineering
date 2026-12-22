"""Lever Postings API connector (Phase 2.2)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any

import httpx

from data_engineering.sources.base import BaseSourceConnector, RawOpportunityEnvelope


class LeverConnector(BaseSourceConnector):
    """Fetches published job postings from configured Lever employer sites."""

    source_id = "lever"
    source_name = "Lever Postings API"
    default_category = "full_time_job"
    supports_date_filter = True

    def __init__(
        self,
        sites: list[str] | None = None,
        http_get: Callable[..., Any] | None = None,
        timeout: float = 10.0,
        fixture_payloads: dict[str, list[dict[str, Any]]] | None = None,
    ) -> None:
        self.sites = sites or []
        self._http_get = http_get
        self.timeout = timeout
        self._fixture_payloads = fixture_payloads or {}

    def _fetch_site(self, site: str) -> list[dict[str, Any]]:
        if site in self._fixture_payloads:
            return self._fixture_payloads[site]
        url = f"https://api.lever.co/v0/postings/{site}"
        params = {"mode": "json"}
        if self._http_get is not None:
            resp = self._http_get(url, params=params, timeout=self.timeout)
        else:
            resp = httpx.get(url, params=params, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, list) else []

    def fetch_records(
        self,
        *,
        limit: int | None = None,
        since: datetime | None = None,
        category: str | None = None,
    ) -> Iterator[RawOpportunityEnvelope]:
        count = 0
        for site in self.sites:
            postings = self._fetch_site(site)
            for item in postings:
                created_ms = item.get("createdAt")
                if since and isinstance(created_ms, (int, float)):
                    created_dt = datetime.fromtimestamp(created_ms / 1000.0, tz=UTC)
                    if created_dt < since:
                        continue
                enriched = dict(item)
                enriched["_site"] = site
                yield RawOpportunityEnvelope(
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_category="jobs",
                    source_opportunity_id=f"{site}:{item.get('id', '')}",
                    payload=enriched,
                    source_url=item.get("hostedUrl") or item.get("applyUrl"),
                )
                count += 1
                if limit is not None and count >= limit:
                    return

    def map_to_canonical_dict(self, envelope: RawOpportunityEnvelope) -> dict[str, Any]:
        p = envelope.payload
        cats = p.get("categories") or {}
        created_ms = p.get("createdAt")
        posted_at = (
            datetime.fromtimestamp(created_ms / 1000.0, tz=UTC)
            if isinstance(created_ms, (int, float))
            else None
        )
        return {
            "sourceOpportunityId": envelope.source_opportunity_id,
            "sourceId": envelope.source_id,
            "sourceName": envelope.source_name,
            "sourceCategory": envelope.source_category,
            "title": p.get("text", ""),
            "organization": p.get("company") or p.get("_site") or "Unknown Organization",
            "description": p.get("descriptionPlain") or p.get("description") or p.get("text", ""),
            "category": cats.get("commitment") or self.default_category,
            "subCategory": cats.get("department") or cats.get("team"),
            "location": cats.get("location"),
            "workMode": p.get("workplaceType") or "unspecified",
            "employmentType": cats.get("commitment") or "unspecified",
            "postedAt": posted_at,
            "applicationUrl": p.get("applyUrl") or p.get("hostedUrl"),
            "sourceUrl": p.get("hostedUrl"),
            "isSynthetic": envelope.is_synthetic,
            "dataEnvironment": envelope.data_environment,
        }
