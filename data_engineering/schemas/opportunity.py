"""Unified Opportunity Data Model (Phase 1).

All external sources are normalized into this common schema with UTC timestamps,
explicit enums, provenance tracking, link-risk status, and synthetic-data isolation.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def utc_now() -> datetime:
    """Return current timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


def ensure_utc(value: datetime | str | None) -> datetime | None:
    """Convert naive or offset datetimes (or ISO strings) to UTC."""
    if value is None:
        return None
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        value = datetime.fromisoformat(raw)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class OpportunityCategory(str, Enum):
    FULL_TIME_JOB = "full_time_job"
    PART_TIME_JOB = "part_time_job"
    INTERNSHIP = "internship"
    HACKATHON = "hackathon"
    COMPETITION = "competition"
    TECHNICAL_EVENT = "technical_event"
    WORKSHOP = "workshop"
    CERTIFICATION = "certification"


class WorkMode(str, Enum):
    ONSITE = "onsite"
    REMOTE = "remote"
    HYBRID = "hybrid"
    UNSPECIFIED = "unspecified"


class EmploymentType(str, Enum):
    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    INTERNSHIP = "internship"
    CONTRACT = "contract"
    FREELANCE = "freelance"
    EVENT_BASED = "event_based"
    SELF_PACED = "self_paced"
    UNSPECIFIED = "unspecified"


class OpportunityStatus(str, Enum):
    ACTIVE = "active"
    EXPIRED = "expired"
    CLOSED = "closed"
    QUARANTINED = "quarantined"
    DRAFT = "draft"


class LinkRiskStatus(str, Enum):
    NO_RISK_DETECTED = "no_risk_detected"
    POTENTIALLY_RISKY = "potentially_risky"
    UNVERIFIED = "unverified"
    MANUAL_REVIEW = "manual_review"


class DataEnvironment(str, Enum):
    PRODUCTION = "production"
    STAGING = "staging"
    TEST = "test"


class DataQualityStatus(str, Enum):
    VALID = "valid"
    WARNING = "warning"
    REJECTED = "rejected"


class OpportunitySchema(BaseModel):
    """Unified Job Master opportunity schema covering all 37 specification fields."""

    model_config = ConfigDict(populate_by_name=True, use_enum_values=True, extra="ignore")

    # Identity & Provenance
    opportunityId: str = Field(..., min_length=3, max_length=128)
    sourceOpportunityId: str = Field(..., min_length=1, max_length=256)
    sourceId: str = Field(..., min_length=1, max_length=128)
    sourceName: str = Field(..., min_length=1, max_length=128)
    sourceCategory: str = Field(..., min_length=1, max_length=128)

    # Core Content
    title: str = Field(..., min_length=2, max_length=300)
    organization: str = Field(..., min_length=1, max_length=200)
    description: str = Field(..., min_length=10)
    category: OpportunityCategory
    subCategory: str | None = None

    # Location & Mode
    location: str | None = None
    country: str | None = None
    workMode: WorkMode = WorkMode.UNSPECIFIED
    employmentType: EmploymentType = EmploymentType.UNSPECIFIED

    # Skills & Requirements
    requiredSkills: list[str] = Field(default_factory=list)
    preferredSkills: list[str] = Field(default_factory=list)
    eligibility: str | None = None
    experienceLevel: str | None = None
    education: str | None = None

    # Compensation
    salary: str | dict[str, Any] | float | None = None
    currency: str | None = None

    # Dates (UTC)
    applicationDeadline: datetime | None = None
    postedAt: datetime | None = None

    # Links
    applicationUrl: str | None = None
    canonicalUrl: str | None = None
    sourceUrl: str | None = None

    # Lifecycle, Risk & Governance
    status: OpportunityStatus = OpportunityStatus.ACTIVE
    linkRiskStatus: LinkRiskStatus = LinkRiskStatus.UNVERIFIED
    linkRiskScore: float | None = Field(default=None, ge=0.0, le=1.0)
    isSynthetic: bool = False
    dataEnvironment: DataEnvironment = DataEnvironment.PRODUCTION
    dataQualityStatus: DataQualityStatus = DataQualityStatus.VALID

    # Audit Timestamps (UTC)
    firstSeenAt: datetime = Field(default_factory=utc_now)
    lastSeenAt: datetime = Field(default_factory=utc_now)
    lastVerifiedAt: datetime | None = None
    createdAt: datetime = Field(default_factory=utc_now)
    updatedAt: datetime = Field(default_factory=utc_now)

    # Optional Governance Metadata (non-breaking)
    qualityScore: float | None = Field(default=None, ge=0.0, le=100.0)
    duplicateReferences: list[str] = Field(default_factory=list)
    linkModelVersion: str | None = None

    @field_validator(
        "applicationDeadline",
        "postedAt",
        "firstSeenAt",
        "lastSeenAt",
        "lastVerifiedAt",
        "createdAt",
        "updatedAt",
        mode="before",
    )
    @classmethod
    def _coerce_utc(cls, value: datetime | str | None) -> datetime | None:
        return ensure_utc(value)

    @field_validator("applicationUrl", "canonicalUrl", "sourceUrl")
    @classmethod
    def _validate_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        parsed = urlparse(cleaned)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError(f"Invalid HTTP/HTTPS URL: {cleaned}")
        return cleaned

    @field_validator("requiredSkills", "preferredSkills", mode="before")
    @classmethod
    def _coerce_skills(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            return [s.strip() for s in value.split(",") if s.strip()]
        if isinstance(value, list):
            return [str(s).strip() for s in value if str(s).strip()]
        raise ValueError("Skills must be a list of strings")

    @model_validator(mode="after")
    def _enforce_synthetic_isolation(self) -> OpportunitySchema:
        """Mandatory synthetic-data isolation rule."""
        if self.isSynthetic:
            if self.dataEnvironment != DataEnvironment.TEST.value:
                raise ValueError(
                    "Synthetic records must have dataEnvironment='test' to prevent production leaks."
                )
            for url_field in (self.applicationUrl, self.canonicalUrl, self.sourceUrl):
                if url_field:
                    host = (urlparse(url_field).hostname or "").lower()
                    if not host.endswith(".invalid"):
                        raise ValueError(
                            f"Synthetic record URLs must use reserved .invalid domains, got: {url_field}"
                        )
        return self

    def to_mongo_document(self) -> dict[str, Any]:
        """Serialize to MongoDB-ready dictionary."""
        return self.model_dump(mode="python")


# Recommended MongoDB index definitions aligned with query patterns (Phase 1 & Phase 12)
OPPORTUNITY_INDEX_SPECS: list[dict[str, Any]] = [
    {"keys": [("opportunityId", 1)], "unique": True, "name": "idx_opportunity_id_unique"},
    {
        "keys": [("sourceId", 1), ("sourceOpportunityId", 1)],
        "unique": True,
        "name": "idx_source_identity_unique",
    },
    {"keys": [("canonicalUrl", 1)], "name": "idx_canonical_url"},
    {
        "keys": [("dataEnvironment", 1), ("isSynthetic", 1), ("status", 1), ("category", 1)],
        "name": "idx_discovery_filter",
    },
    {"keys": [("location", 1), ("workMode", 1)], "name": "idx_location_workmode"},
    {"keys": [("requiredSkills", 1)], "name": "idx_required_skills"},
    {"keys": [("applicationDeadline", 1)], "name": "idx_deadline"},
    {"keys": [("postedAt", -1)], "name": "idx_posted_at_desc"},
    {"keys": [("lastVerifiedAt", -1)], "name": "idx_last_verified"},
]
