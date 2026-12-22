"""Adzuna Jobs API connector (Phase 2.3)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import datetime
from typing import Any

import httpx

from data_engineering.sources.base import BaseSourceConnector, RawOpportunityEnvelope


class AdzunaConnector(BaseSourceConnector):
    """Fetches job listings from Adzuna API with env-var credentials and pagination."""

    source_id = "adzuna"
    source_name = "Adzuna Jobs API"
    default_category = "full_time_job"
    supports_category_filter = True

    def __init__(
        self,
        app_id: str = "",
        app_key: str = "",
        country: str = "in",
        keywords: str | None = None,
        location: str | None = None,
        results_per_page: int = 50,
        max_pages: int = 5,
        http_get: Callable[..., Any] | None = None,
        timeout: float = 10.0,
        fixture_pages: list[dict[str, Any]] | None = None,
    ) -> None:
        self.app_id = app_id
        self.app_key = app_key
        self.country = country.lower()
        self.keywords = keywords
        self.location = location
        self.results_per_page = results_per_page
        self.max_pages = max_pages
        self._http_get = http_get
        self.timeout = timeout
        self._fixture_pages = fixture_pages

    def _fetch_page(self, page: int) -> dict[str, Any]:
        if self._fixture_pages is not None:
            idx = page - 1
            return self._fixture_pages[idx] if idx < len(self._fixture_pages) else {"results": []}
        if not self.app_id or not self.app_key:
            raise ValueError(
                "Adzuna credentials missing. Set ADZUNA_APP_ID and ADZUNA_APP_KEY in environment."
            )
        url = f"https://api.adzuna.com/v1/api/jobs/{self.country}/search/{page}"
        params: dict[str, Any] = {
            "app_id": self.app_id,
            "app_key": self.app_key,
            "results_per_page": self.results_per_page,
        }
        if self.keywords:
            params["what"] = self.keywords
        if self.location:
            params["where"] = self.location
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
        for page in range(1, self.max_pages + 1):
            data = self._fetch_page(page)
            results = data.get("results") or []
            if not results:
                break
            for item in results:
                yield RawOpportunityEnvelope(
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_category="jobs",
                    source_opportunity_id=str(item.get("id", "")),
                    payload=item,
                    source_url=item.get("redirect_url"),
                )
                count += 1
                if limit is not None and count >= limit:
                    return

    def map_to_canonical_dict(self, envelope: RawOpportunityEnvelope) -> dict[str, Any]:
        p = envelope.payload
        company = p.get("company") or {}
        location = p.get("location") or {}
        cat = p.get("category") or {}
        salary_min = p.get("salary_min")
        salary_max = p.get("salary_max")
        salary = None
        if salary_min is not None or salary_max is not None:
            salary = {"min": salary_min, "max": salary_max}
        return {
            "sourceOpportunityId": envelope.source_opportunity_id,
            "sourceId": envelope.source_id,
            "sourceName": envelope.source_name,
            "sourceCategory": envelope.source_category,
            "title": p.get("title", ""),
            "organization": company.get("display_name") or "Unknown Organization",
            "description": p.get("description") or p.get("title", ""),
            "category": p.get("contract_time") or self.default_category,
            "subCategory": cat.get("label"),
            "location": location.get("display_name"),
            "country": self.country.upper(),
            "employmentType": p.get("contract_time") or "unspecified",
            "salary": salary,
            "currency": "INR" if self.country == "in" else None,
            "postedAt": p.get("created"),
            "applicationUrl": p.get("redirect_url"),
            "sourceUrl": p.get("redirect_url"),
            "isSynthetic": envelope.is_synthetic,
            "dataEnvironment": envelope.data_environment,
        }
