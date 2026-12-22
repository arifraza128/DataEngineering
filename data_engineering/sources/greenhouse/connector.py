"""Greenhouse Job Board API connector (Phase 2.1)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import datetime
from typing import Any

import httpx

from data_engineering.sources.base import BaseSourceConnector, RawOpportunityEnvelope


class GreenhouseConnector(BaseSourceConnector):
    """Fetches published jobs from configured Greenhouse employer board tokens."""

    source_id = "greenhouse"
    source_name = "Greenhouse Job Board API"
    default_category = "full_time_job"
    supports_date_filter = True

    def __init__(
        self,
        board_tokens: list[str] | None = None,
        http_get: Callable[..., Any] | None = None,
        timeout: float = 10.0,
        fixture_payloads: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        self.board_tokens = board_tokens or []
        self._http_get = http_get
        self.timeout = timeout
        self._fixture_payloads = fixture_payloads or {}

    def _fetch_board(self, board_token: str) -> dict[str, Any]:
        if board_token in self._fixture_payloads:
            return self._fixture_payloads[board_token]
        url = f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs"
        params = {"content": "true"}
        if self._http_get is not None:
            resp = self._http_get(url, params=params, timeout=self.timeout)
        else:
            resp = httpx.get(url, params=params, timeout=self.timeout)
        resp.raise_for_status()
        return resp.json()

    def fetch_records(
        self,
        *,
        limit: int | None = None,
        since: datetime | None = None,
        category: str | None = None,
    ) -> Iterator[RawOpportunityEnvelope]:
        count = 0
        for token in self.board_tokens:
            data = self._fetch_board(token)
            jobs = data.get("jobs", [])
            for job in jobs:
                updated_at = job.get("updated_at")
                if since and updated_at:
                    try:
                        parsed = datetime.fromisoformat(updated_at)
                        if parsed < since:
                            continue
                    except ValueError:
                        pass
                enriched = dict(job)
                enriched["_board_token"] = token
                yield RawOpportunityEnvelope(
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_category="jobs",
                    source_opportunity_id=f"{token}:{job.get('id', '')}",
                    payload=enriched,
                    source_url=job.get("absolute_url"),
                )
                count += 1
                if limit is not None and count >= limit:
                    return

    def map_to_canonical_dict(self, envelope: RawOpportunityEnvelope) -> dict[str, Any]:
        p = envelope.payload
        loc = p.get("location")
        location_name = loc.get("name") if isinstance(loc, dict) else loc
        depts = p.get("departments") or []
        sub_category = depts[0].get("name") if depts and isinstance(depts[0], dict) else None
        org = p.get("company_name") or p.get("_board_token") or "Unknown Organization"
        return {
            "sourceOpportunityId": envelope.source_opportunity_id,
            "sourceId": envelope.source_id,
            "sourceName": envelope.source_name,
            "sourceCategory": envelope.source_category,
            "title": p.get("title", ""),
            "organization": org,
            "description": p.get("content") or p.get("description") or p.get("title", ""),
            "category": self.default_category,
            "subCategory": sub_category,
            "location": location_name,
            "postedAt": p.get("updated_at") or p.get("first_published"),
            "applicationUrl": p.get("absolute_url"),
            "sourceUrl": p.get("absolute_url"),
            "isSynthetic": envelope.is_synthetic,
            "dataEnvironment": envelope.data_environment,
        }
