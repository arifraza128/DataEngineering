"""Skills demand analytics (Phase 13)."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Iterable

from data_engineering.schemas.opportunity import OpportunitySchema
from data_engineering.storage.postgres_storage import PostgresAnalyticsStorage, SkillsDemand


def compute_trending_skills(
    opportunities: Iterable[OpportunitySchema],
    *,
    top_n: int = 20,
) -> list[dict[str, int | str]]:
    """Compute top in-demand skills across opportunities."""
    counts: Counter[str] = Counter()
    for opp in opportunities:
        for skill in opp.requiredSkills:
            counts[skill] += 1
    return [{"skill": s, "count": c} for s, c in counts.most_common(top_n)]


def persist_skills_demand(
    warehouse: PostgresAnalyticsStorage,
    opportunities: Iterable[OpportunitySchema],
    *,
    snapshot_date: str | None = None,
) -> list[dict[str, int | str]]:
    date_str = snapshot_date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    trending = compute_trending_skills(opportunities, top_n=50)
    with warehouse.session() as sess:
        for item in trending:
            sess.add(
                SkillsDemand(
                    snapshot_date=date_str,
                    skill_name=str(item["skill"]),
                    demand_count=int(item["count"]),
                )
            )
        sess.commit()
    return trending
