"""Quarantine storage and source-level quality statistics for rejected records (Phase 9)."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class RejectedRecordQuarantine:
    """Preserves rejected records with explicit reasons for debugging and reporting."""

    def __init__(self) -> None:
        self.records: list[dict[str, Any]] = []
        self._source_counts: dict[str, Counter[str]] = defaultdict(Counter)

    def add(
        self,
        raw_record: dict[str, Any],
        reasons: list[str],
        *,
        run_id: str | None = None,
    ) -> None:
        source_id = str(raw_record.get("sourceId") or "unknown")
        self.records.append(
            {
                "runId": run_id,
                "sourceId": source_id,
                "sourceOpportunityId": raw_record.get("sourceOpportunityId"),
                "rejectedAt": datetime.now(timezone.utc).isoformat(),
                "reasons": reasons,
                "record": raw_record,
            }
        )
        for reason in reasons:
            self._source_counts[source_id][reason] += 1

    def stats_by_source(self) -> dict[str, dict[str, int]]:
        return {src: dict(counts) for src, counts in self._source_counts.items()}

    def write_jsonl(self, path: Path | str) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as handle:
            for item in self.records:
                handle.write(json.dumps(item, default=str) + "\n")
        return target
