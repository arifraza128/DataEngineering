"""Idempotent MongoDB bulk upsert with partial-failure reporting (Phase 12)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from pymongo import UpdateOne
from pymongo.errors import BulkWriteError

from data_engineering.schemas.opportunity import OpportunitySchema
from data_engineering.storage.mongodb_storage import PartialBulkWriteError


@dataclass
class BulkUpsertSummary:
    attempted: int = 0
    upserted: int = 0
    updated: int = 0
    failed: int = 0
    errors: list[dict[str, Any]] = field(default_factory=list)


def bulk_upsert_opportunities(
    collection: Any,
    opportunities: Iterable[OpportunitySchema],
    *,
    batch_size: int = 1000,
    now: datetime | None = None,
) -> BulkUpsertSummary:
    """Upsert opportunities idempotently, preserving firstSeenAt and updating lastSeenAt."""
    ts = now or datetime.now(UTC)
    summary = BulkUpsertSummary()
    batch: list[UpdateOne] = []

    def _flush(ops: list[UpdateOne]) -> None:
        if not ops:
            return
        try:
            res = collection.bulk_write(ops, ordered=False)
            summary.upserted += getattr(res, "upserted_count", 0)
            summary.updated += getattr(res, "modified_count", 0)
        except (BulkWriteError, PartialBulkWriteError) as exc:
            details = exc.details
            summary.upserted += int(details.get("nUpserted", 0))
            summary.updated += int(details.get("nModified", 0))
            write_errors = details.get("writeErrors", [])
            summary.failed += len(write_errors)
            summary.errors.extend(write_errors)

    for opp in opportunities:
        doc = opp.to_mongo_document()
        first_seen = doc.pop("firstSeenAt", ts)
        created_at = doc.pop("createdAt", ts)
        doc["lastSeenAt"] = ts
        doc["updatedAt"] = ts

        op = UpdateOne(
            filter={"sourceId": opp.sourceId, "sourceOpportunityId": opp.sourceOpportunityId},
            update={
                "$set": doc,
                "$setOnInsert": {
                    "firstSeenAt": first_seen,
                    "createdAt": created_at,
                },
            },
            upsert=True,
        )
        batch.append(op)
        summary.attempted += 1
        if len(batch) >= batch_size:
            _flush(batch)
            batch = []

    _flush(batch)
    return summary
