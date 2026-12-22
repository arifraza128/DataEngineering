"""Execution reports and Phase 22 data quality/dataset reporting."""

from __future__ import annotations

import csv
import json
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from data_engineering.schemas.ingestion_record import IngestionRunRecord
from data_engineering.schemas.opportunity import OpportunitySchema


def format_run_report_text(run: IngestionRunRecord) -> str:
    """Format a clear execution summary matching Phase 20 format."""
    return "\n".join(
        [
            f"Pipeline Run: {run.runId}",
            f"Data Environment: {run.dataEnvironment}",
            f"Dry Run: {run.dryRun}",
            f"Records Fetched: {run.recordsFetched:,}",
            f"Records Transformed: {run.recordsTransformed:,}",
            f"Records Valid: {run.recordsValid:,}",
            f"Records With Warnings: {run.recordsWithWarnings:,}",
            f"Records Rejected: {run.recordsRejected:,}",
            f"Duplicates Detected: {run.duplicatesDetected:,}",
            f"Link Checks Completed: {run.linkChecksCompleted:,}",
            f"Under Review / Quarantined: {run.underReview:,}",
            f"Published: {run.published:,}",
            f"Duration (s): {run.durationSeconds:.3f}",
            f"Execution Status: {run.status.value if hasattr(run.status, 'value') else run.status}",
        ]
    )


def generate_data_quality_report(
    run: IngestionRunRecord,
    opportunities: Iterable[OpportunitySchema],
    rejection_stats_by_source: dict[str, dict[str, int]] | None = None,
) -> dict[str, Any]:
    """Generate comprehensive Phase 22 dataset & quality report."""
    items = list(opportunities)
    categories = Counter(str(o.category) for o in items)
    sources = Counter(o.sourceId for o in items)
    link_statuses = Counter(str(o.linkRiskStatus) for o in items)
    skills = Counter(sk for o in items for sk in o.requiredSkills)
    synthetic_counts = Counter("synthetic" if o.isSynthetic else "real" for o in items)

    optional_fields = ("location", "salary", "applicationDeadline", "education", "eligibility")
    missing_fields = {
        field: sum(1 for o in items if getattr(o, field) in (None, "", []))
        for field in optional_fields
    }

    return {
        "runId": run.runId,
        "status": str(run.status),
        "totalFetched": run.recordsFetched,
        "uniqueRecords": len(items),
        "duplicatesDetected": run.duplicatesDetected,
        "invalidRecords": run.recordsRejected,
        "publishedRecords": run.published,
        "missingFieldStats": missing_fields,
        "categoryDistribution": dict(categories),
        "sourceDistribution": dict(sources),
        "skillsDistributionTop25": dict(skills.most_common(25)),
        "linkClassificationDistribution": dict(link_statuses),
        "syntheticVsRealCounts": dict(synthetic_counts),
        "rejectionReasonsBySource": rejection_stats_by_source or {},
    }


def export_quality_report(
    report: dict[str, Any],
    output_dir: Path | str,
    run_id: str,
) -> dict[str, str]:
    """Export quality report as JSON and category distribution CSV."""
    base = Path(output_dir)
    base.mkdir(parents=True, exist_ok=True)
    json_path = base / f"{run_id}_quality_report.json"
    json_path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")

    csv_path = base / f"{run_id}_category_distribution.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["category", "count"])
        for cat, cnt in sorted(report.get("categoryDistribution", {}).items()):
            writer.writerow([cat, cnt])

    return {"jsonReport": str(json_path), "csvCategoryReport": str(csv_path)}
