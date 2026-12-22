"""Bronze / Silver / Gold / Metadata local data lake storage (Phase 7).

Implements the exact Medallion directory hierarchy and date partitioning:
  job-master-data/
    bronze/<category>/year=YYYY/month=MM/day=DD/<source>_<run_id>.jsonl.gz
    silver/<stage>/year=YYYY/month=MM/day=DD/<source>_<run_id>.jsonl.gz
    gold/<dataset>/year=YYYY/month=MM/day=DD/<run_id>.jsonl.gz
    metadata/ingestion_runs/<run_id>.json
    metadata/source_registry/registry.json
"""

from __future__ import annotations

import gzip
import json
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class LocalDataLakeStorage:
    """Local filesystem Medallion storage with gzipped JSONL and optional Parquet."""

    def __init__(self, root_dir: Path | str = "./data_lake") -> None:
        self.root = Path(root_dir) / "job-master-data"

    def _date_partition(self, dt: datetime | None = None) -> Path:
        ts = (dt or datetime.now(UTC)).astimezone(UTC)
        return Path(f"year={ts.year:04d}") / f"month={ts.month:02d}" / f"day={ts.day:02d}"

    def _write_jsonl_gz(self, path: Path, records: Iterable[dict[str, Any]]) -> int:
        path.parent.mkdir(parents=True, exist_ok=True)
        count = 0
        with gzip.open(path, "wt", encoding="utf-8") as handle:
            for rec in records:
                handle.write(json.dumps(rec, default=str) + "\n")
                count += 1
        return count

    def read_jsonl_gz(self, path: Path | str) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        with gzip.open(Path(path), "rt", encoding="utf-8") as handle:
            for line in handle:
                stripped = line.strip()
                if stripped:
                    results.append(json.loads(stripped))
        return results

    def write_bronze(
        self,
        category_folder: str,
        source_id: str,
        run_id: str,
        records: Iterable[dict[str, Any]],
        *,
        timestamp: datetime | None = None,
    ) -> tuple[Path, int]:
        """Preserve original raw source payloads in the Bronze layer."""
        part = self._date_partition(timestamp)
        target = self.root / "bronze" / category_folder / part / f"{source_id}_{run_id}.jsonl.gz"
        count = self._write_jsonl_gz(target, records)
        return target, count

    def write_silver(
        self,
        stage: str,
        source_id: str,
        run_id: str,
        records: Iterable[dict[str, Any]],
        *,
        timestamp: datetime | None = None,
    ) -> tuple[Path, int]:
        """Write standardized, cleaned, or validated Silver records."""
        if stage not in {"standardized", "cleaned", "validated"}:
            raise ValueError(f"Invalid silver stage: {stage}")
        part = self._date_partition(timestamp)
        target = self.root / "silver" / stage / part / f"{source_id}_{run_id}.jsonl.gz"
        count = self._write_jsonl_gz(target, records)
        return target, count

    def write_gold(
        self,
        dataset: str,
        run_id: str,
        records: Iterable[dict[str, Any]],
        *,
        timestamp: datetime | None = None,
        also_parquet: bool = False,
    ) -> tuple[Path, int]:
        """Write curated Gold opportunities or analytics snapshots."""
        if dataset not in {"opportunities", "skill_analytics", "opportunity_analytics"}:
            raise ValueError(f"Invalid gold dataset: {dataset}")
        part = self._date_partition(timestamp)
        target = self.root / "gold" / dataset / part / f"{run_id}.jsonl.gz"
        materialized = list(records)
        count = self._write_jsonl_gz(target, materialized)

        if also_parquet and materialized:
            try:
                import pandas as pd

                pq_path = target.with_suffix("").with_suffix(".parquet")
                df = pd.json_normalize(materialized)
                df.to_parquet(pq_path, index=False)
            except Exception as exc:  # noqa: BLE001
                import logging

                logging.getLogger(__name__).debug("Parquet export skipped: %s", exc)
        return target, count

    def write_metadata(self, subdir: str, filename: str, payload: dict[str, Any]) -> Path:
        """Write ingestion run reports or source registry snapshots."""
        target = self.root / "metadata" / subdir / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        return target
