"""Transparent data quality scoring and rule checks (Phase 9)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse


@dataclass
class QualityAssessment:
    status: str  # "valid", "warning", "rejected"
    score: float
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def evaluate_quality_rules(record: dict[str, Any]) -> QualityAssessment:
    """Evaluate transparent quality rules without rejecting for missing optional fields."""
    errors: list[str] = []
    warnings: list[str] = []
    score = 100.0

    # Required fields
    title = (record.get("title") or "").strip()
    if len(title) < 2:
        errors.append("missing_or_short_title")

    org = (record.get("organization") or "").strip()
    if len(org) < 1:
        errors.append("missing_organization")

    desc = (record.get("description") or "").strip()
    if len(desc) < 10:
        errors.append("description_too_short")
    elif len(desc) < 40:
        warnings.append("brief_description")
        score -= 10.0

    if not record.get("sourceId") or not record.get("sourceOpportunityId"):
        errors.append("missing_source_identifiers")

    if not record.get("category"):
        errors.append("missing_category")

    # URL validation if present
    app_url = record.get("applicationUrl")
    if app_url:
        parsed = urlparse(str(app_url))
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            errors.append("invalid_application_url")
    else:
        warnings.append("missing_application_url")
        score -= 15.0

    # Date sanity
    posted = record.get("postedAt")
    deadline = record.get("applicationDeadline")
    if posted and deadline and deadline < posted:
        warnings.append("deadline_before_posted_date")
        score -= 10.0

    # Optional enrichment scoring (warnings only, never rejections)
    if not record.get("location"):
        warnings.append("missing_location")
        score -= 5.0
    if not record.get("requiredSkills"):
        warnings.append("missing_required_skills")
        score -= 5.0
    if not deadline:
        score -= 5.0
    if record.get("salary") is None:
        score -= 2.0

    # Synthetic isolation check
    if record.get("isSynthetic") and record.get("dataEnvironment") != "test":
        errors.append("synthetic_data_environment_violation")

    score = max(0.0, round(score, 2))
    if errors:
        return QualityAssessment(status="rejected", score=0.0, errors=errors, warnings=warnings)
    if warnings:
        return QualityAssessment(status="warning", score=score, errors=[], warnings=warnings)
    return QualityAssessment(status="valid", score=score, errors=[], warnings=[])
