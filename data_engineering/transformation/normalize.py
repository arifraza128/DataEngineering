"""End-to-end deterministic Silver transformation (Phase 8)."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any

from data_engineering.schemas.opportunity import OpportunityStatus
from data_engineering.transformation.category_mapping import (
    map_category,
    map_employment_type,
    map_work_mode,
)
from data_engineering.transformation.clean import (
    canonicalize_url,
    clean_html_description,
    clean_text_field,
    normalize_organization_name,
)
from data_engineering.transformation.date_normalization import normalize_to_utc
from data_engineering.transformation.skill_normalization import (
    extract_skills_from_text,
    normalize_skill_list,
)


def build_opportunity_id(source_id: str, source_opportunity_id: str) -> str:
    """Generate a deterministic stable opportunityId from source provenance."""
    raw = f"{source_id.strip().lower()}::{source_opportunity_id.strip()}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]
    return f"opp_{digest}"


def transform_opportunity(raw: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    """Deterministically clean and standardize a raw mapped opportunity dict."""
    ts = now or datetime.now(timezone.utc)
    source_id = clean_text_field(str(raw.get("sourceId") or "unknown_source"))
    source_opp_id = clean_text_field(str(raw.get("sourceOpportunityId") or ""))
    source_name = clean_text_field(str(raw.get("sourceName") or source_id))
    source_category = clean_text_field(str(raw.get("sourceCategory") or "general"))

    title = clean_text_field(raw.get("title"))
    organization = normalize_organization_name(raw.get("organization"))
    description = clean_html_description(raw.get("description"))
    location = clean_text_field(raw.get("location")) or None
    country = clean_text_field(raw.get("country")) or None

    category = map_category(raw.get("category"), title=title)
    work_mode = map_work_mode(raw.get("workMode"), location=location)
    employment_type = map_employment_type(raw.get("employmentType"), category=category)

    req_skills, _ = normalize_skill_list(raw.get("requiredSkills"))
    pref_skills, _ = normalize_skill_list(raw.get("preferredSkills"))
    if not req_skills and description:
        req_skills = extract_skills_from_text(f"{title} {description}")

    posted_at = normalize_to_utc(raw.get("postedAt"))
    deadline = normalize_to_utc(raw.get("applicationDeadline"))

    app_url = clean_text_field(raw.get("applicationUrl")) or None
    canonical_url = canonicalize_url(raw.get("canonicalUrl") or app_url)
    source_url = canonicalize_url(raw.get("sourceUrl")) or (clean_text_field(raw.get("sourceUrl")) or None)

    status_raw = clean_text_field(str(raw.get("status") or "active")).lower()
    if deadline and deadline < ts and status_raw == "active":
        status = OpportunityStatus.EXPIRED.value
    elif status_raw in {s.value for s in OpportunityStatus}:
        status = status_raw
    else:
        status = OpportunityStatus.ACTIVE.value

    is_synthetic = bool(raw.get("isSynthetic", False))
    data_env = "test" if is_synthetic else clean_text_field(str(raw.get("dataEnvironment") or "production")).lower()
    if data_env not in {"production", "staging", "test"}:
        data_env = "test" if is_synthetic else "production"

    opportunity_id = raw.get("opportunityId") or build_opportunity_id(source_id, source_opp_id or title)

    return {
        "opportunityId": opportunity_id,
        "sourceOpportunityId": source_opp_id,
        "sourceId": source_id,
        "sourceName": source_name,
        "sourceCategory": source_category,
        "title": title,
        "organization": organization,
        "description": description,
        "category": category.value,
        "subCategory": clean_text_field(raw.get("subCategory")) or None,
        "location": location,
        "country": country.upper() if country and len(country) <= 6 else country,
        "workMode": work_mode.value,
        "employmentType": employment_type.value,
        "requiredSkills": req_skills,
        "preferredSkills": pref_skills,
        "eligibility": clean_text_field(raw.get("eligibility")) or None,
        "experienceLevel": clean_text_field(raw.get("experienceLevel")) or None,
        "education": clean_text_field(raw.get("education")) or None,
        "salary": raw.get("salary"),
        "currency": clean_text_field(raw.get("currency")).upper() or None,
        "applicationDeadline": deadline,
        "postedAt": posted_at,
        "applicationUrl": app_url,
        "canonicalUrl": canonical_url,
        "sourceUrl": source_url,
        "status": status,
        "linkRiskStatus": raw.get("linkRiskStatus") or "unverified",
        "linkRiskScore": raw.get("linkRiskScore"),
        "isSynthetic": is_synthetic,
        "dataEnvironment": data_env,
        "dataQualityStatus": "valid",
        "firstSeenAt": normalize_to_utc(raw.get("firstSeenAt")) or ts,
        "lastSeenAt": ts,
        "lastVerifiedAt": normalize_to_utc(raw.get("lastVerifiedAt")),
        "createdAt": normalize_to_utc(raw.get("createdAt")) or ts,
        "updatedAt": ts,
    }
