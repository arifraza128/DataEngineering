"""Centralized environment-driven configuration for Job Master Data Engineering."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()


def _env_bool(key: str, default: bool = False) -> bool:
    raw = os.getenv(key)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_float(key: str, default: float) -> float:
    raw = os.getenv(key)
    if raw is None or not raw.strip():
        return default
    return float(raw)


def _env_int(key: str, default: int) -> int:
    raw = os.getenv(key)
    if raw is None or not raw.strip():
        return default
    return int(raw)


def _env_list(key: str) -> list[str]:
    raw = os.getenv(key, "")
    return [item.strip() for item in raw.split(",") if item.strip()]


class Settings(BaseModel):
    """Application settings loaded from environment variables."""

    app_env: Literal["development", "test", "staging", "production"] = Field(
        default_factory=lambda: os.getenv("APP_ENV", "development")  # type: ignore[arg-type]
    )
    data_environment: Literal["production", "staging", "test"] = Field(
        default_factory=lambda: os.getenv("DATA_ENVIRONMENT", "test")  # type: ignore[arg-type]
    )
    log_level: str = Field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))

    # Storage
    local_storage_root: Path = Field(
        default_factory=lambda: Path(os.getenv("LOCAL_STORAGE_ROOT", "./data_lake"))
    )
    s3_enabled: bool = Field(default_factory=lambda: _env_bool("S3_ENABLED", False))
    aws_region: str = Field(default_factory=lambda: os.getenv("AWS_REGION", "ap-south-1"))
    s3_bucket_name: str = Field(
        default_factory=lambda: os.getenv("S3_BUCKET_NAME", "job-master-data")
    )
    s3_prefix: str = Field(default_factory=lambda: os.getenv("S3_PREFIX", ""))

    # MongoDB
    mongodb_enabled: bool = Field(default_factory=lambda: _env_bool("MONGODB_ENABLED", False))
    mongodb_uri: str = Field(
        default_factory=lambda: os.getenv("MONGODB_URI", "mongodb://localhost:27017")
    )
    mongodb_database: str = Field(
        default_factory=lambda: os.getenv("MONGODB_DATABASE", "job_master")
    )
    mongodb_test_database: str = Field(
        default_factory=lambda: os.getenv("MONGODB_TEST_DATABASE", "job_master_test")
    )

    # PostgreSQL Analytics (optional)
    postgres_enabled: bool = Field(default_factory=lambda: _env_bool("POSTGRES_ENABLED", False))
    postgres_url: str = Field(
        default_factory=lambda: os.getenv("POSTGRES_URL", "sqlite:///./data_lake/analytics.db")
    )

    # External Source Connectors
    adzuna_app_id: str = Field(default_factory=lambda: os.getenv("ADZUNA_APP_ID", ""))
    adzuna_app_key: str = Field(default_factory=lambda: os.getenv("ADZUNA_APP_KEY", ""))
    greenhouse_boards: list[str] = Field(default_factory=lambda: _env_list("GREENHOUSE_BOARDS"))
    lever_sites: list[str] = Field(default_factory=lambda: _env_list("LEVER_SITES"))

    # Existing AI/ML Integration: Job Link Scam Detector
    link_detector_mode: Literal["http", "python", "mock"] = Field(
        default_factory=lambda: os.getenv("LINK_DETECTOR_MODE", "mock")  # type: ignore[arg-type]
    )
    link_detector_url: str = Field(
        default_factory=lambda: os.getenv("LINK_DETECTOR_URL", "http://localhost:8001/predict")
    )
    link_detector_timeout_seconds: float = Field(
        default_factory=lambda: _env_float("LINK_DETECTOR_TIMEOUT_SECONDS", 5.0)
    )
    link_risk_threshold_risky: float = Field(
        default_factory=lambda: _env_float("LINK_RISK_THRESHOLD_RISKY", 0.70)
    )
    link_risk_threshold_review: float = Field(
        default_factory=lambda: _env_float("LINK_RISK_THRESHOLD_REVIEW", 0.40)
    )

    # Existing AI/ML Integration: ATS Resume Score Checker
    ats_service_mode: Literal["http", "python", "mock"] = Field(
        default_factory=lambda: os.getenv("ATS_SERVICE_MODE", "mock")  # type: ignore[arg-type]
    )
    ats_service_url: str = Field(
        default_factory=lambda: os.getenv("ATS_SERVICE_URL", "http://localhost:8002/analyze")
    )
    ats_service_timeout_seconds: float = Field(
        default_factory=lambda: _env_float("ATS_SERVICE_TIMEOUT_SECONDS", 10.0)
    )

    # Internal API Bridge & Resume Security
    internal_api_token: str = Field(
        default_factory=lambda: os.getenv("INTERNAL_API_TOKEN", "dev-internal-token")
    )
    resume_max_size_mb: int = Field(default_factory=lambda: _env_int("RESUME_MAX_SIZE_MB", 5))
    resume_storage_dir: Path = Field(
        default_factory=lambda: Path(os.getenv("RESUME_STORAGE_DIR", "./data_lake/private_resumes"))
    )

    def active_mongodb_database(self) -> str:
        """Keep synthetic/test data isolated in a separate database namespace."""
        if self.data_environment == "test":
            return self.mongodb_test_database
        return self.mongodb_database


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
