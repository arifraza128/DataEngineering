"""Deterministic category, work mode, and employment type mapping (Phase 8)."""

from __future__ import annotations

from data_engineering.schemas.opportunity import (
    EmploymentType,
    OpportunityCategory,
    WorkMode,
)


CATEGORY_ALIASES: dict[str, OpportunityCategory] = {
    "full_time_job": OpportunityCategory.FULL_TIME_JOB,
    "full-time": OpportunityCategory.FULL_TIME_JOB,
    "full time": OpportunityCategory.FULL_TIME_JOB,
    "fulltime": OpportunityCategory.FULL_TIME_JOB,
    "job": OpportunityCategory.FULL_TIME_JOB,
    "jobs": OpportunityCategory.FULL_TIME_JOB,
    "permanent": OpportunityCategory.FULL_TIME_JOB,
    "part_time_job": OpportunityCategory.PART_TIME_JOB,
    "part-time": OpportunityCategory.PART_TIME_JOB,
    "part time": OpportunityCategory.PART_TIME_JOB,
    "parttime": OpportunityCategory.PART_TIME_JOB,
    "internship": OpportunityCategory.INTERNSHIP,
    "internships": OpportunityCategory.INTERNSHIP,
    "intern": OpportunityCategory.INTERNSHIP,
    "hackathon": OpportunityCategory.HACKATHON,
    "hackathons": OpportunityCategory.HACKATHON,
    "competition": OpportunityCategory.COMPETITION,
    "competitions": OpportunityCategory.COMPETITION,
    "coding competition": OpportunityCategory.COMPETITION,
    "technical_event": OpportunityCategory.TECHNICAL_EVENT,
    "event": OpportunityCategory.TECHNICAL_EVENT,
    "events": OpportunityCategory.TECHNICAL_EVENT,
    "conference": OpportunityCategory.TECHNICAL_EVENT,
    "webinar": OpportunityCategory.TECHNICAL_EVENT,
    "workshop": OpportunityCategory.WORKSHOP,
    "workshops": OpportunityCategory.WORKSHOP,
    "bootcamp": OpportunityCategory.WORKSHOP,
    "certification": OpportunityCategory.CERTIFICATION,
    "certifications": OpportunityCategory.CERTIFICATION,
    "course": OpportunityCategory.CERTIFICATION,
    "learning": OpportunityCategory.CERTIFICATION,
}


def map_category(raw_category: str | None, title: str = "") -> OpportunityCategory:
    """Normalize raw category strings with safe title-based fallback for internships."""
    if raw_category:
        key = raw_category.strip().lower().replace("_", " ")
        key_underscore = raw_category.strip().lower().replace(" ", "_")
        if key_underscore in CATEGORY_ALIASES:
            return CATEGORY_ALIASES[key_underscore]
        if key in CATEGORY_ALIASES:
            return CATEGORY_ALIASES[key]
        for alias, target in CATEGORY_ALIASES.items():
            if alias in key:
                return target

    lower_title = title.lower()
    if "intern" in lower_title and "internal" not in lower_title:
        return OpportunityCategory.INTERNSHIP
    if "hackathon" in lower_title:
        return OpportunityCategory.HACKATHON
    if "workshop" in lower_title:
        return OpportunityCategory.WORKSHOP
    if "certification" in lower_title:
        return OpportunityCategory.CERTIFICATION
    return OpportunityCategory.FULL_TIME_JOB


def map_work_mode(raw_mode: str | None, location: str | None = None) -> WorkMode:
    text = f"{raw_mode or ''} {location or ''}".lower()
    if "hybrid" in text:
        return WorkMode.HYBRID
    if "remote" in text or "work from home" in text or "wfh" in text:
        return WorkMode.REMOTE
    if "on-site" in text or "onsite" in text or "in-office" in text or "office" in text:
        return WorkMode.ONSITE
    return WorkMode.UNSPECIFIED


def map_employment_type(raw_type: str | None, category: OpportunityCategory) -> EmploymentType:
    text = (raw_type or "").strip().lower().replace("-", "_")
    if "intern" in text or category == OpportunityCategory.INTERNSHIP:
        return EmploymentType.INTERNSHIP
    if "part" in text or category == OpportunityCategory.PART_TIME_JOB:
        return EmploymentType.PART_TIME
    if "contract" in text:
        return EmploymentType.CONTRACT
    if "freelance" in text:
        return EmploymentType.FREELANCE
    if category in {
        OpportunityCategory.HACKATHON,
        OpportunityCategory.COMPETITION,
        OpportunityCategory.TECHNICAL_EVENT,
        OpportunityCategory.WORKSHOP,
    }:
        return EmploymentType.EVENT_BASED
    if category == OpportunityCategory.CERTIFICATION:
        return EmploymentType.SELF_PACED
    if "full" in text or category == OpportunityCategory.FULL_TIME_JOB:
        return EmploymentType.FULL_TIME
    return EmploymentType.UNSPECIFIED
