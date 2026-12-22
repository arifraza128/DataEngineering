"""Ingestion Run metadata schema (Phase 6 & Phase 20)."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class IngestionStatus(str, Enum):
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    SUCCESS_WITH_WARNINGS = "SUCCESS_WITH_WARNINGS"
    PARTIAL_FAILURE = "PARTIAL_FAILURE"
    FAILED = "FAILED"


class IngestionRunRecord(BaseModel):
    """Tracks every pipeline execution with counts, timings, and errors."""

    model_config = ConfigDict(use_enum_values=True)

    runId: str
    startedAt: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    endedAt: datetime | None = None
    durationSeconds: float = 0.0
    sources: list[str] = Field(default_factory=list)
    dataEnvironment: str = "test"
    dryRun: bool = False

    recordsFetched: int = 0
    recordsTransformed: int = 0
    recordsValid: int = 0
    recordsWithWarnings: int = 0
    recordsRejected: int = 0
    duplicatesDetected: int = 0
    linkChecksCompleted: int = 0
    linkChecksFailed: int = 0
    underReview: int = 0
    published: int = 0
    upserted: int = 0
    updated: int = 0

    status: IngestionStatus = IngestionStatus.RUNNING
    warnings: list[str] = Field(default_factory=list)
    errors: list[dict[str, Any]] = Field(default_factory=list)
    sourceStats: dict[str, dict[str, Any]] = Field(default_factory=dict)
