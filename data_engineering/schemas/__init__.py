"""Unified Pydantic schemas for Job Master Data Engineering."""

from .ingestion_record import IngestionRunRecord, IngestionStatus
from .opportunity import (
    DataEnvironment,
    DataQualityStatus,
    EmploymentType,
    LinkRiskStatus,
    OpportunityCategory,
    OpportunitySchema,
    OpportunityStatus,
    WorkMode,
)
from .source_record import SourceConfig, SourceType

__all__ = [
    "DataEnvironment",
    "DataQualityStatus",
    "EmploymentType",
    "IngestionRunRecord",
    "IngestionStatus",
    "LinkRiskStatus",
    "OpportunityCategory",
    "OpportunitySchema",
    "OpportunityStatus",
    "SourceConfig",
    "SourceType",
    "WorkMode",
]
