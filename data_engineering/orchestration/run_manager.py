"""Pipeline run lifecycle manager (Phase 17)."""

from __future__ import annotations

from datetime import datetime, timezone

from data_engineering.ingestion.extract import generate_run_id
from data_engineering.schemas.ingestion_record import IngestionRunRecord, IngestionStatus


class RunManager:
    """Manages sequential run IDs and run state transitions."""

    def __init__(self) -> None:
        self._sequence = 0

    def start_run(
        self,
        sources: list[str],
        *,
        data_environment: str = "test",
        dry_run: bool = False,
    ) -> IngestionRunRecord:
        self._sequence += 1
        return IngestionRunRecord(
            runId=generate_run_id(sequence=self._sequence),
            startedAt=datetime.now(timezone.utc),
            sources=sources,
            dataEnvironment=data_environment,
            dryRun=dry_run,
            status=IngestionStatus.RUNNING,
        )

    def finish_run(self, run: IngestionRunRecord) -> IngestionRunRecord:
        now = datetime.now(timezone.utc)
        run.endedAt = now
        run.durationSeconds = round((now - run.startedAt).total_seconds(), 4)
        if run.errors and run.recordsFetched == 0:
            run.status = IngestionStatus.FAILED
        elif run.errors:
            run.status = IngestionStatus.PARTIAL_FAILURE
        elif run.warnings or run.recordsRejected > 0 or run.underReview > 0:
            run.status = IngestionStatus.SUCCESS_WITH_WARNINGS
        else:
            run.status = IngestionStatus.SUCCESS
        return run
