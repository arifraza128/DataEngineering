"""Gold layer publisher and MongoDB operational loader (Phase 12)."""

from __future__ import annotations

from typing import Any, Iterable

from data_engineering.deduplication.similarity_matching import DuplicateRecord
from data_engineering.loading.bulk_upsert import BulkUpsertSummary, bulk_upsert_opportunities
from data_engineering.schemas.ingestion_record import IngestionRunRecord
from data_engineering.schemas.opportunity import LinkRiskStatus, OpportunitySchema, OpportunityStatus
from data_engineering.storage.mongodb_storage import MongoOpportunityStore


def is_eligible_for_publication(opp: OpportunitySchema) -> bool:
    """Enforce publication policy: never publish quarantined or potentially risky records."""
    if opp.status == OpportunityStatus.QUARANTINED.value:
        return False
    if opp.linkRiskStatus in {
        LinkRiskStatus.POTENTIALLY_RISKY.value,
        LinkRiskStatus.MANUAL_REVIEW.value,
    }:
        return False
    return True


class OpportunityLoader:
    """Loads eligible Gold records, run logs, rejections, duplicates, and risk audits into MongoDB."""

    def __init__(self, store: MongoOpportunityStore) -> None:
        self.store = store

    def load_opportunities(
        self,
        opportunities: Iterable[OpportunitySchema],
        *,
        batch_size: int = 1000,
    ) -> tuple[BulkUpsertSummary, list[OpportunitySchema]]:
        eligible: list[OpportunitySchema] = []
        quarantined: list[OpportunitySchema] = []
        for opp in opportunities:
            if is_eligible_for_publication(opp):
                eligible.append(opp)
            else:
                quarantined.append(opp)

        summary = bulk_upsert_opportunities(
            self.store.db["opportunities"],
            eligible,
            batch_size=batch_size,
        )

        # Record link risk assessments for both eligible and quarantined items
        assessments = [
            {
                "opportunityId": o.opportunityId,
                "applicationUrl": o.applicationUrl,
                "linkRiskStatus": o.linkRiskStatus,
                "linkRiskScore": o.linkRiskScore,
                "modelVersion": o.linkModelVersion,
                "assessedAt": o.lastVerifiedAt,
                "published": o.status != OpportunityStatus.QUARANTINED.value,
            }
            for o in (*eligible, *quarantined)
        ]
        if assessments:
            self.store.db["link_risk_assessments"].insert_many(assessments)

        return summary, quarantined

    def record_run(self, run: IngestionRunRecord) -> None:
        self.store.db["ingestion_runs"].insert_one(run.model_dump(mode="python"))

    def record_rejections(self, rejections: list[dict[str, Any]]) -> None:
        if rejections:
            self.store.db["opportunity_rejections"].insert_many(rejections)

    def record_duplicates(self, duplicates: list[DuplicateRecord]) -> None:
        if duplicates:
            docs = [
                {
                    "canonicalOpportunityId": d.canonicalOpportunityId,
                    "duplicateOpportunityId": d.duplicateOpportunityId,
                    "duplicateSourceId": d.duplicateSourceId,
                    "duplicateSourceOpportunityId": d.duplicateSourceOpportunityId,
                    "matchLevel": d.matchLevel,
                    "confidence": d.confidence,
                }
                for d in duplicates
            ]
            self.store.db["duplicate_records"].insert_many(docs)
