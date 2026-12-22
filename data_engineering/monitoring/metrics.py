"""Prometheus-compatible pipeline metrics registry (Phase 20)."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from data_engineering.schemas.ingestion_record import IngestionRunRecord


class PipelineMetricsRegistry:
    """Tracks counters and gauges and renders Prometheus text exposition format."""

    def __init__(self) -> None:
        self.counters: dict[str, int] = defaultdict(int)
        self.gauges: dict[str, float] = {}
        self.source_volumes: dict[str, int] = defaultdict(int)

    def record_run(self, run: IngestionRunRecord) -> None:
        self.counters["pipeline_runs_total"] += 1
        self.counters["records_fetched_total"] += run.recordsFetched
        self.counters["records_transformed_total"] += run.recordsTransformed
        self.counters["records_rejected_total"] += run.recordsRejected
        self.counters["duplicates_detected_total"] += run.duplicatesDetected
        self.counters["link_checks_completed_total"] += run.linkChecksCompleted
        self.counters["link_checks_failed_total"] += run.linkChecksFailed
        self.counters["records_under_review_total"] += run.underReview
        self.counters["records_published_total"] += run.published
        self.counters["source_api_failures_total"] += sum(
            1 for err in run.errors if err.get("stage") == "extract"
        )
        self.counters["storage_failures_total"] += sum(
            1 for err in run.errors if err.get("stage") in {"bronze", "mongodb", "s3"}
        )
        self.gauges["last_pipeline_duration_seconds"] = round(run.durationSeconds, 4)

        for src_id, stats in run.sourceStats.items():
            self.source_volumes[src_id] += int(stats.get("fetched", 0))

    def snapshot(self) -> dict[str, Any]:
        return {
            "counters": dict(self.counters),
            "gauges": dict(self.gauges),
            "sourceVolumes": dict(self.source_volumes),
        }

    def render_prometheus_text(self) -> str:
        lines: list[str] = []
        for name, val in sorted(self.counters.items()):
            metric = f"job_master_{name}"
            lines.append(f"# TYPE {metric} counter")
            lines.append(f"{metric} {val}")
        for name, val in sorted(self.gauges.items()):
            metric = f"job_master_{name}"
            lines.append(f"# TYPE {metric} gauge")
            lines.append(f"{metric} {val}")
        if self.source_volumes:
            lines.append("# TYPE job_master_source_records_total counter")
            for src, val in sorted(self.source_volumes.items()):
                lines.append(f'job_master_source_records_total{{source="{src}"}} {val}')
        return "\n".join(lines) + "\n"
