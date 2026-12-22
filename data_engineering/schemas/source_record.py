"""Source Registry record schema (Phase 2.7)."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SourceType(str, Enum):
    GREENHOUSE = "greenhouse"
    LEVER = "lever"
    ADZUNA = "adzuna"
    RSS = "rss"
    CSV = "csv"
    JSON = "json"
    INTERNSHIP = "internship"
    HACKATHON = "hackathon"
    EVENT = "event"
    SYNTHETIC = "synthetic"


class SourceConfig(BaseModel):
    """Metadata and operational controls for a registered data source."""

    model_config = ConfigDict(use_enum_values=True)

    sourceId: str = Field(..., min_length=2, max_length=128)
    sourceName: str = Field(..., min_length=2, max_length=128)
    sourceType: SourceType
    enabled: bool = True
    supportedCategories: list[str] = Field(default_factory=list)
    endpoint: str | None = None
    authConfigRef: str | None = None
    rateLimitPerMinute: int = Field(default=60, ge=1)
    attributionRequired: bool = False
    licenseNote: str = ""
    lastSuccessfulExecution: datetime | None = None
    lastFailure: datetime | None = None
    lastErrorMessage: str | None = None
    extraConfig: dict[str, Any] = Field(default_factory=dict)
