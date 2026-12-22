"""Optional PostgreSQL / SQLite analytical warehouse via SQLAlchemy (Phase 13)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import DateTime, Float, Integer, String, create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


class AnalyticsBase(DeclarativeBase):
    pass


class OpportunityDailySnapshot(AnalyticsBase):
    __tablename__ = "opportunity_daily_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    snapshot_date: Mapped[str] = mapped_column(String(16), index=True)
    data_environment: Mapped[str] = mapped_column(String(32), default="production")
    total_opportunities: Mapped[int] = mapped_column(Integer, default=0)
    active_opportunities: Mapped[int] = mapped_column(Integer, default=0)
    expired_opportunities: Mapped[int] = mapped_column(Integer, default=0)
    quarantined_opportunities: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class OpportunityCategoryStat(AnalyticsBase):
    __tablename__ = "opportunity_category_stats"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    snapshot_date: Mapped[str] = mapped_column(String(16), index=True)
    category: Mapped[str] = mapped_column(String(64), index=True)
    record_count: Mapped[int] = mapped_column(Integer, default=0)


class SkillsDemand(AnalyticsBase):
    __tablename__ = "skills_demand"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    snapshot_date: Mapped[str] = mapped_column(String(16), index=True)
    skill_name: Mapped[str] = mapped_column(String(128), index=True)
    demand_count: Mapped[int] = mapped_column(Integer, default=0)


class SourcePerformance(AnalyticsBase):
    __tablename__ = "source_performance"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(64), index=True)
    source_id: Mapped[str] = mapped_column(String(64), index=True)
    records_fetched: Mapped[int] = mapped_column(Integer, default=0)
    records_valid: Mapped[int] = mapped_column(Integer, default=0)
    records_rejected: Mapped[int] = mapped_column(Integer, default=0)
    reliability_rate: Mapped[float] = mapped_column(Float, default=1.0)


class PipelineExecutionStat(AnalyticsBase):
    __tablename__ = "pipeline_execution_stats"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(32))
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    records_fetched: Mapped[int] = mapped_column(Integer, default=0)
    records_published: Mapped[int] = mapped_column(Integer, default=0)
    records_rejected: Mapped[int] = mapped_column(Integer, default=0)
    duplicates_detected: Mapped[int] = mapped_column(Integer, default=0)
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class OpportunityLocationStat(AnalyticsBase):
    __tablename__ = "opportunity_location_stats"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    snapshot_date: Mapped[str] = mapped_column(String(16), index=True)
    location: Mapped[str] = mapped_column(String(160), index=True)
    work_mode: Mapped[str] = mapped_column(String(32))
    record_count: Mapped[int] = mapped_column(Integer, default=0)


class PostgresAnalyticsStorage:
    """Optional SQLAlchemy analytics warehouse (works with PostgreSQL or SQLite)."""

    def __init__(self, database_url: str = "sqlite:///:memory:") -> None:
        connect_args: dict[str, Any] = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
        self.engine: Engine = create_engine(database_url, future=True, connect_args=connect_args)
        self.SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False, future=True)
        AnalyticsBase.metadata.create_all(self.engine)

    def session(self) -> Session:
        return self.SessionLocal()
