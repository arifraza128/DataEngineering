"""Pydantic + quality-rule validator for Silver opportunities (Phase 9)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from data_engineering.schemas.opportunity import DataQualityStatus, OpportunitySchema
from data_engineering.validation.quality_rules import QualityAssessment, evaluate_quality_rules
from data_engineering.validation.rejected_records import RejectedRecordQuarantine


@dataclass
class ValidationOutcome:
    accepted: list[OpportunitySchema]
    valid_count: int
    warning_count: int
    rejected_count: int
    quarantine: RejectedRecordQuarantine


def validate_record(record: dict[str, Any]) -> tuple[OpportunitySchema | None, QualityAssessment]:
    """Validate a single transformed opportunity dict."""
    assessment = evaluate_quality_rules(record)
    if assessment.status == "rejected":
        return None, assessment

    enriched = dict(record)
    enriched["dataQualityStatus"] = (
        DataQualityStatus.WARNING.value
        if assessment.status == "warning"
        else DataQualityStatus.VALID.value
    )
    enriched["qualityScore"] = assessment.score

    try:
        model = OpportunitySchema.model_validate(enriched)
        return model, assessment
    except ValidationError as exc:
        pydantic_errors = [
            f"schema:{'.'.join(str(p) for p in err['loc'])}:{err['msg']}"
            for err in exc.errors()
        ]
        return None, QualityAssessment(
            status="rejected",
            score=0.0,
            errors=pydantic_errors,
            warnings=assessment.warnings,
        )


def validate_batch(
    records: Iterable[dict[str, Any]],
    *,
    run_id: str | None = None,
    quarantine: RejectedRecordQuarantine | None = None,
) -> ValidationOutcome:
    """Validate a batch of transformed opportunity dicts and quarantine rejects."""
    q = quarantine if quarantine is not None else RejectedRecordQuarantine()
    accepted: list[OpportunitySchema] = []
    valid_count = 0
    warning_count = 0
    rejected_count = 0

    for rec in records:
        model, assessment = validate_record(rec)
        if model is None:
            rejected_count += 1
            q.add(rec, assessment.errors, run_id=run_id)
        else:
            accepted.append(model)
            if assessment.status == "warning":
                warning_count += 1
            else:
                valid_count += 1

    return ValidationOutcome(
        accepted=accepted,
        valid_count=valid_count,
        warning_count=warning_count,
        rejected_count=rejected_count,
        quarantine=q,
    )
