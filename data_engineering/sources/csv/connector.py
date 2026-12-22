"""Generic CSV and JSON dataset connector (Phase 2.4 & Phase 3)."""

from __future__ import annotations

import csv
import json
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

from data_engineering.sources.base import BaseSourceConnector, RawOpportunityEnvelope

DEFAULT_FIELD_MAP: dict[str, list[str]] = {
    "sourceOpportunityId": ["sourceOpportunityId", "id", "job_id", "opportunity_id", "uid"],
    "title": ["title", "job_title", "position", "name"],
    "organization": ["organization", "company", "company_name", "employer", "organizer"],
    "description": ["description", "job_description", "details", "summary", "body"],
    "category": ["category", "opportunity_type", "type"],
    "subCategory": ["subCategory", "department", "industry", "domain"],
    "location": ["location", "city", "job_location"],
    "country": ["country", "country_code"],
    "workMode": ["workMode", "work_mode", "remote", "workplace_type"],
    "employmentType": ["employmentType", "employment_type", "contract_type"],
    "requiredSkills": ["requiredSkills", "skills", "required_skills"],
    "preferredSkills": ["preferredSkills", "preferred_skills"],
    "eligibility": ["eligibility", "requirements"],
    "experienceLevel": ["experienceLevel", "experience_level", "seniority"],
    "education": ["education", "required_education"],
    "salary": ["salary", "salary_range", "compensation"],
    "currency": ["currency"],
    "applicationDeadline": ["applicationDeadline", "deadline", "closing_date"],
    "postedAt": ["postedAt", "posted_at", "date_posted", "created_at"],
    "applicationUrl": ["applicationUrl", "apply_url", "url", "job_url", "link"],
    "sourceUrl": ["sourceUrl", "source_url", "url", "link"],
}


class CsvJsonConnector(BaseSourceConnector):
    """Ingests authorized CSV, JSON, or JSONL files with configurable column mapping."""

    source_id = "csv_import"
    source_name = "Authorized CSV/JSON Dataset Import"
    default_category = "full_time_job"
    supports_category_filter = True

    def __init__(
        self,
        file_path: Path | str,
        *,
        source_id: str | None = None,
        source_name: str | None = None,
        source_category: str = "jobs",
        field_mapping: dict[str, str] | None = None,
        is_synthetic: bool = False,
        data_environment: str = "production",
    ) -> None:
        self.file_path = Path(file_path)
        if source_id:
            self.source_id = source_id
        if source_name:
            self.source_name = source_name
        self.source_category = source_category
        self.field_mapping = field_mapping or {}
        self.is_synthetic = is_synthetic
        self.data_environment = data_environment

    def _iter_raw_rows(self) -> Iterator[dict[str, Any]]:
        suffix = self.file_path.suffix.lower()
        if suffix == ".csv":
            with self.file_path.open("r", encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                for row in reader:
                    yield dict(row)
        elif suffix == ".jsonl":
            with self.file_path.open("r", encoding="utf-8") as handle:
                for line in handle:
                    stripped = line.strip()
                    if stripped:
                        yield json.loads(stripped)
        elif suffix == ".json":
            data = json.loads(self.file_path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                yield from data
            elif isinstance(data, dict) and isinstance(data.get("records"), list):
                yield from data["records"]
            else:
                yield data
        else:
            raise ValueError(f"Unsupported dataset file format: {self.file_path.suffix}")

    def fetch_records(
        self,
        *,
        limit: int | None = None,
        since: datetime | None = None,
        category: str | None = None,
    ) -> Iterator[RawOpportunityEnvelope]:
        count = 0
        for idx, row in enumerate(self._iter_raw_rows(), start=1):
            if category and str(row.get("category", "")).lower() != category.lower():
                continue
            src_id = (
                self._extract(row, "sourceOpportunityId")
                or f"{self.file_path.stem}_{idx}"
            )
            yield RawOpportunityEnvelope(
                source_id=self.source_id,
                source_name=self.source_name,
                source_category=self.source_category,
                source_opportunity_id=str(src_id),
                payload=row,
                source_url=self._extract(row, "sourceUrl"),
                is_synthetic=bool(row.get("isSynthetic", self.is_synthetic)),
                data_environment=str(row.get("dataEnvironment", self.data_environment)),
            )
            count += 1
            if limit is not None and count >= limit:
                return

    def _extract(self, row: dict[str, Any], target_field: str) -> Any:
        if target_field in self.field_mapping:
            return row.get(self.field_mapping[target_field])
        for candidate in DEFAULT_FIELD_MAP.get(target_field, [target_field]):
            if candidate in row and row[candidate] not in (None, ""):
                return row[candidate]
        return None

    def map_to_canonical_dict(self, envelope: RawOpportunityEnvelope) -> dict[str, Any]:
        row = envelope.payload
        mapped: dict[str, Any] = {
            "sourceOpportunityId": envelope.source_opportunity_id,
            "sourceId": envelope.source_id,
            "sourceName": envelope.source_name,
            "sourceCategory": envelope.source_category,
            "isSynthetic": envelope.is_synthetic,
            "dataEnvironment": envelope.data_environment,
        }
        for field_name in DEFAULT_FIELD_MAP:
            if field_name == "sourceOpportunityId":
                continue
            val = self._extract(row, field_name)
            if val is not None:
                mapped[field_name] = val
        mapped.setdefault("category", self.default_category)
        mapped.setdefault("title", "")
        mapped.setdefault("organization", "")
        mapped.setdefault("description", "")
        return mapped
