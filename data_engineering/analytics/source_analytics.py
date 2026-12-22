"""Source reliability and pipeline execution analytics (Phase 13)."""

from __future__ import annotations

from typing import Any

from data_engineering.schemas.ingestion_record import IngestionRunRecord
from data_engineering.storage.postgres_storage import (
    PipelineExecutionStat,
    PostgresAnalyticsStorage,
    SourcePerformance,
)


def compute_source_reliability(run: IngestionRunRecord) -> dict[str, dict[str, Any]]:
    """Compute per-source reliability ratios from an ingestion run."""
    report: dict[str, dict[str, Any]] = {}
    for source_id, stats in run.sourceStats.items():
        fetched = int(stats.get("fetched", 0))
        rejected = int(stats.get("rejected", 0))
        valid = max(0, fetched - rejected)
        reliability = round(valid / fetched, 4) if fetched > 0 else 0.0
        report[source_id] = {
            "fetched": fetched,
            "valid": valid,
            "rejected": rejected,
            "reliabilityRate": reliability,
        }
    return report


def persist_run_analytics(warehouse: PostgresAnalyticsStorage, run: IngestionRunRecord) -> None:
    """Persist pipeline execution and per-source performance metrics to SQLAlchemy warehouse."""
    reliability = compute_source_reliability(run)
    with warehouse.session() as sess:
        sess.add(
            PipelineExecutionStat(
                run_id=run.runId,
                status=str(run.status),
                duration_seconds=run.durationSeconds,
                records_fetched=run.recordsFetched,
                records_published=run.published,
                records_rejected=run.recordsRejected,
                duplicates_detected=run.duplicatesDetected,
            )
        )
        for src_id, st in reliability.items():
            sess.add(
                SourcePerformance(
                    run_id=run.runId,
                    source_id=src_id,
                    records_fetched=st["fetched"],
                    records_valid=st["valid"],
                    records_rejected=st["rejected"],
                    reliability_rate=st["reliabilityRate"],
                )
            )
        sess.commit()
