"""Lightweight interval scheduler for automated pipeline execution (Phase 17)."""

from __future__ import annotations

import time
from collections.abc import Callable

from data_engineering.schemas.ingestion_record import IngestionRunRecord


def run_scheduled_loop(
    run_fn: Callable[[], IngestionRunRecord],
    *,
    interval_seconds: int = 3600,
    max_runs: int | None = None,
) -> list[IngestionRunRecord]:
    """Run pipeline periodically; suitable for cron/container worker without heavy Airflow overhead."""
    history: list[IngestionRunRecord] = []
    count = 0
    while max_runs is None or count < max_runs:
        history.append(run_fn())
        count += 1
        if max_runs is not None and count >= max_runs:
            break
        time.sleep(interval_seconds)
    return history
