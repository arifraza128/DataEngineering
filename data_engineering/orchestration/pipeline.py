"""End-to-end Job Master Medallion Data Engineering Pipeline (Phases 6-13 & 17)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from data_engineering.analytics.opportunity_analytics import persist_opportunity_snapshot
from data_engineering.analytics.skills_analytics import persist_skills_demand
from data_engineering.analytics.source_analytics import persist_run_analytics
from data_engineering.config.settings import Settings, get_settings
from data_engineering.deduplication.similarity_matching import DeduplicationEngine
from data_engineering.fraud_detection.link_detector_client import JobLinkDetectorClient
from data_engineering.fraud_detection.risk_policy import LinkRiskPolicy, RiskPolicyConfig
from data_engineering.ingestion.extract import extract_sources
from data_engineering.ingestion.source_manager import SourceManager
from data_engineering.loading.opportunity_loader import OpportunityLoader
from data_engineering.monitoring.logger import get_pipeline_logger
from data_engineering.monitoring.metrics import PipelineMetricsRegistry
from data_engineering.monitoring.pipeline_report import (
    export_quality_report,
    generate_data_quality_report,
)
from data_engineering.orchestration.run_manager import RunManager
from data_engineering.schemas.ingestion_record import IngestionRunRecord
from data_engineering.storage.mongodb_storage import MongoOpportunityStore
from data_engineering.storage.postgres_storage import PostgresAnalyticsStorage
from data_engineering.storage.raw_storage import LocalDataLakeStorage
from data_engineering.transformation.normalize import transform_opportunity
from data_engineering.validation.validate import validate_batch


class JobMasterPipeline:
    """Executes the complete Bronze -> Silver -> Validation -> Dedupe -> Risk -> Gold pipeline."""

    def __init__(
        self,
        *,
        source_manager: SourceManager,
        storage: LocalDataLakeStorage | None = None,
        mongo_store: MongoOpportunityStore | None = None,
        analytics_warehouse: PostgresAnalyticsStorage | None = None,
        link_detector: JobLinkDetectorClient | None = None,
        risk_policy: LinkRiskPolicy | None = None,
        dedup_engine: DeduplicationEngine | None = None,
        metrics: PipelineMetricsRegistry | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.source_manager = source_manager
        self.storage = storage or LocalDataLakeStorage(self.settings.local_storage_root)
        self.mongo_store = mongo_store or MongoOpportunityStore()
        self.analytics_warehouse = analytics_warehouse
        self.link_detector = link_detector or JobLinkDetectorClient(
            mode=self.settings.link_detector_mode,
            endpoint_url=self.settings.link_detector_url,
            timeout_seconds=self.settings.link_detector_timeout_seconds,
        )
        self.risk_policy = risk_policy or LinkRiskPolicy(
            RiskPolicyConfig(
                risky_threshold=self.settings.link_risk_threshold_risky,
                review_threshold=self.settings.link_risk_threshold_review,
            )
        )
        self.dedup_engine = dedup_engine or DeduplicationEngine()
        self.metrics = metrics or PipelineMetricsRegistry()
        self.run_manager = RunManager()
        self.loader = OpportunityLoader(self.mongo_store)
        self.logger = get_pipeline_logger(level=self.settings.log_level)

    def run(
        self,
        *,
        source_ids: list[str] | None = None,
        limit: int | None = None,
        since: datetime | None = None,
        category: str | None = None,
        dry_run: bool = False,
        data_environment: str | None = None,
    ) -> IngestionRunRecord:
        target_sources = source_ids or self.source_manager.list_connector_ids()
        env = data_environment or self.settings.data_environment
        run = self.run_manager.start_run(target_sources, data_environment=env, dry_run=dry_run)

        # 1. Extract from independent connectors
        envelopes_by_source, extract_errors = extract_sources(
            self.source_manager,
            target_sources,
            limit_per_source=limit,
            since=since,
            category=category,
        )
        run.errors.extend(extract_errors)

        transformed_all: list[dict[str, Any]] = []
        for src_id, envelopes in envelopes_by_source.items():
            fetched_count = len(envelopes)
            run.recordsFetched += fetched_count
            run.sourceStats[src_id] = {"fetched": fetched_count, "rejected": 0}
            if not envelopes:
                continue

            # 2. Bronze layer: preserve raw source payload before transformation
            raw_payloads = [
                {
                    "sourceId": e.source_id,
                    "sourceOpportunityId": e.source_opportunity_id,
                    "fetchedAt": e.fetched_at.isoformat(),
                    "payload": e.payload,
                }
                for e in envelopes
            ]
            cat_folder = envelopes[0].source_category or "jobs"
            try:
                self.storage.write_bronze(cat_folder, src_id, run.runId, raw_payloads)
            except Exception as exc:  # noqa: BLE001
                run.errors.append({"sourceId": src_id, "stage": "bronze", "error": str(exc)})

            # 3. Silver layer: map and deterministically clean/normalize
            mapped_dicts = self.source_manager.map_envelopes(src_id, envelopes)
            silver_records = [transform_opportunity(m) for m in mapped_dicts]
            self.storage.write_silver("cleaned", src_id, run.runId, silver_records)
            transformed_all.extend(silver_records)

        run.recordsTransformed = len(transformed_all)

        # 4. Data Quality Validation & Quarantine
        val_outcome = validate_batch(transformed_all, run_id=run.runId)
        run.recordsValid = val_outcome.valid_count
        run.recordsWithWarnings = val_outcome.warning_count
        run.recordsRejected = val_outcome.rejected_count

        for src_id, reasons in val_outcome.quarantine.stats_by_source().items():
            run.sourceStats.setdefault(src_id, {"fetched": 0, "rejected": 0})
            run.sourceStats[src_id]["rejected"] = sum(reasons.values())

        if val_outcome.quarantine.records:
            quarantine_path = (
                self.storage.root / "metadata" / "quarantine" / f"{run.runId}_rejected.jsonl"
            )
            val_outcome.quarantine.write_jsonl(quarantine_path)

        # 5. Layered Deduplication
        dedup_res = self.dedup_engine.deduplicate(val_outcome.accepted)
        run.duplicatesDetected = len(dedup_res.duplicates)
        unique_opps = dedup_res.unique_opportunities

        # 6. Job Link Risk Detection & Policy
        for opp in unique_opps:
            if opp.applicationUrl:
                pred = self.link_detector.predict(opp.applicationUrl)
                run.linkChecksCompleted += 1
                if not pred.available:
                    run.linkChecksFailed += 1
                decision = self.risk_policy.apply_to_opportunity(opp, pred)
                if decision.quarantine_required:
                    run.underReview += 1
            else:
                decision = self.risk_policy.apply_to_opportunity(opp, None)
                if decision.quarantine_required:
                    run.underReview += 1

        # 7. Gold Layer & MongoDB Loading
        eligible_opps = [o for o in unique_opps if o.status != "quarantined"]
        if not dry_run:
            self.storage.write_gold(
                "opportunities",
                run.runId,
                [o.model_dump(mode="json") for o in eligible_opps],
            )
            upsert_summary, _quarantined_opps = self.loader.load_opportunities(unique_opps)
            run.upserted = upsert_summary.upserted
            run.updated = upsert_summary.updated
            run.published = len(eligible_opps) - upsert_summary.failed
            if upsert_summary.errors:
                run.errors.extend(
                    {"stage": "mongodb", "error": e} for e in upsert_summary.errors
                )
            self.loader.record_rejections(val_outcome.quarantine.records)
            self.loader.record_duplicates(dedup_res.duplicates)
        else:
            run.published = 0
            run.warnings.append("dry_run_enabled_no_db_writes")

        # 8. Finalize Run Metadata, Reports, Metrics, & Optional PostgreSQL Analytics
        self.run_manager.finish_run(run)
        if not dry_run:
            self.loader.record_run(run)
            if self.analytics_warehouse is not None:
                persist_opportunity_snapshot(
                    self.analytics_warehouse,
                    unique_opps,
                    data_environment=env,
                )
                persist_skills_demand(self.analytics_warehouse, unique_opps)
                persist_run_analytics(self.analytics_warehouse, run)

        self.storage.write_metadata(
            "ingestion_runs",
            f"{run.runId}.json",
            run.model_dump(mode="json"),
        )
        quality_report = generate_data_quality_report(
            run,
            unique_opps,
            rejection_stats_by_source=val_outcome.quarantine.stats_by_source(),
        )
        export_quality_report(
            quality_report,
            self.storage.root / "metadata" / "quality_reports",
            run.runId,
        )
        self.metrics.record_run(run)
        return run
