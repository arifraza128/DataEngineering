"""Opportunity analytics and PostgreSQL snapshot persistence (Phase 13)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from data_engineering.schemas.opportunity import OpportunitySchema
from data_engineering.storage.postgres_storage import (
    OpportunityCategoryStat,
    OpportunityDailySnapshot,
    OpportunityLocationStat,
    PostgresAnalyticsStorage,
)


def compute_opportunity_analytics(opportunities: Iterable[OpportunitySchema]) -> dict[str, Any]:
    """Compute category, work-mode, location, internship/full-time, and expiry analytics."""
    items = list(opportunities)
    total = len(items)
    categories = Counter(str(o.category) for o in items)
    work_modes = Counter(str(o.workMode) for o in items)
    locations = Counter((o.location or "Unspecified") for o in items)
    statuses = Counter(str(o.status) for o in items)
    synthetic_vs_real = Counter("synthetic" if o.isSynthetic else "real" for o in items)

    expired = statuses.get("expired", 0)
    expired_pct = round((expired / total) * 100.0, 2) if total else 0.0

    return {
        "totalOpportunities": total,
        "categoryDistribution": dict(categories),
        "internshipVsFullTime": {
            "internship": categories.get("internship", 0),
            "full_time_job": categories.get("full_time_job", 0),
        },
        "workModeDistribution": dict(work_modes),
        "topLocations": dict(locations.most_common(15)),
        "statusDistribution": dict(statuses),
        "expiredPercentage": expired_pct,
        "syntheticVsReal": dict(synthetic_vs_real),
    }


def persist_opportunity_snapshot(
    warehouse: PostgresAnalyticsStorage,
    opportunities: Iterable[OpportunitySchema],
    *,
    data_environment: str = "test",
    snapshot_date: str | None = None,
) -> dict[str, Any]:
    """Persist daily snapshot, category stats, and location stats into SQLAlchemy warehouse."""
    items = list(opportunities)
    date_str = snapshot_date or datetime.now(UTC).strftime("%Y-%m-%d")
    summary = compute_opportunity_analytics(items)

    with warehouse.session() as sess:
        sess.add(
            OpportunityDailySnapshot(
                snapshot_date=date_str,
                data_environment=data_environment,
                total_opportunities=summary["totalOpportunities"],
                active_opportunities=summary["statusDistribution"].get("active", 0),
                expired_opportunities=summary["statusDistribution"].get("expired", 0),
                quarantined_opportunities=summary["statusDistribution"].get("quarantined", 0),
            )
        )
        for cat, cnt in summary["categoryDistribution"].items():
            sess.add(OpportunityCategoryStat(snapshot_date=date_str, category=cat, record_count=cnt))

        loc_mode_counts = Counter(((o.location or "Unspecified"), str(o.workMode)) for o in items)
        for (loc, mode), cnt in loc_mode_counts.items():
            sess.add(
                OpportunityLocationStat(
                    snapshot_date=date_str,
                    location=loc,
                    work_mode=mode,
                    record_count=cnt,
                )
            )
        sess.commit()

    return summary
