"""Manual & Scheduled CLI entrypoint for Job Master Data Engineering Pipeline (Phase 17).

Usage:
  python -m data_engineering.scripts.run_pipeline --source greenhouse --limit 100 --dry-run
  python -m data_engineering.scripts.run_pipeline --input-file ./sample.csv --category jobs
  python -m data_engineering.scripts.run_pipeline --synthetic-count 1000 --dry-run
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

from data_engineering.config.settings import get_settings
from data_engineering.ingestion.source_manager import SourceManager
from data_engineering.monitoring.pipeline_report import format_run_report_text
from data_engineering.orchestration.pipeline import JobMasterPipeline
from data_engineering.sources.adzuna.connector import AdzunaConnector
from data_engineering.sources.csv.connector import CsvJsonConnector
from data_engineering.sources.greenhouse.connector import GreenhouseConnector
from data_engineering.sources.lever.connector import LeverConnector
from data_engineering.synthetic_data.opportunity_generator import SyntheticOpportunityGenerator


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the Job Master Data Engineering Pipeline.")
    parser.add_argument(
        "--source",
        action="append",
        dest="sources",
        help="Source ID to execute (e.g. greenhouse, lever, adzuna, csv_import). May be repeated.",
    )
    parser.add_argument("--category", default=None, help="Optional opportunity category filter.")
    parser.add_argument("--date", default=None, help="Incremental since date (YYYY-MM-DD, UTC).")
    parser.add_argument("--dry-run", action="store_true", help="Run without writing to MongoDB/Gold.")
    parser.add_argument("--limit", type=int, default=None, help="Max records per source.")
    parser.add_argument("--input-file", default=None, help="Local CSV/JSON/JSONL file for csv_import.")
    parser.add_argument(
        "--synthetic-count",
        type=int,
        default=None,
        help="Generate and run N synthetic test records through the pipeline (dataEnvironment=test).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = get_settings()
    sm = SourceManager()

    since_dt: datetime | None = None
    if args.date:
        since_dt = datetime.strptime(args.date, "%Y-%m-%d").replace(tzinfo=timezone.utc)

    selected_sources: list[str] = list(args.sources or [])

    if args.synthetic_count is not None:
        syn_path = Path(settings.local_storage_root) / "synthetic" / "cli_run_synthetic.jsonl"
        SyntheticOpportunityGenerator(seed=42).write_jsonl(syn_path, total_records=args.synthetic_count)
        sm.register_connector(
            CsvJsonConnector(
                syn_path,
                source_id="synthetic_generator",
                source_name="synthetic_generator",
                is_synthetic=True,
                data_environment="test",
            )
        )
        selected_sources = ["synthetic_generator"]
    else:
        if settings.greenhouse_boards:
            sm.register_connector(GreenhouseConnector(board_tokens=settings.greenhouse_boards))
        if settings.lever_sites:
            sm.register_connector(LeverConnector(sites=settings.lever_sites))
        if settings.adzuna_app_id and settings.adzuna_app_key:
            sm.register_connector(
                AdzunaConnector(app_id=settings.adzuna_app_id, app_key=settings.adzuna_app_key)
            )
        if args.input_file:
            sm.register_connector(
                CsvJsonConnector(args.input_file, data_environment=settings.data_environment)
            )
            if "csv_import" not in selected_sources:
                selected_sources.append("csv_import")

    pipeline = JobMasterPipeline(source_manager=sm, settings=settings)
    run = pipeline.run(
        source_ids=selected_sources or None,
        limit=args.limit,
        since=since_dt,
        category=args.category,
        dry_run=args.dry_run,
        data_environment="test" if args.synthetic_count else settings.data_environment,
    )
    print(format_run_report_text(run))
    return 0 if str(run.status) != "FAILED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
