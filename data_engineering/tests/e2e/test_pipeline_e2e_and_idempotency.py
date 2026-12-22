"""End-to-end pipeline, idempotency, and failure-handling tests (Phase 21 C, D, E)."""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timezone
from typing import Iterator

from data_engineering.fraud_detection.link_detector_client import JobLinkDetectorClient
from data_engineering.ingestion.source_manager import SourceManager
from data_engineering.orchestration.pipeline import JobMasterPipeline
from data_engineering.sources.base import BaseSourceConnector, RawOpportunityEnvelope
from data_engineering.sources.greenhouse.connector import GreenhouseConnector
from data_engineering.storage.mongodb_storage import MongoOpportunityStore
from data_engineering.storage.postgres_storage import PostgresAnalyticsStorage
from data_engineering.storage.raw_storage import LocalDataLakeStorage


class _FailingConnector(BaseSourceConnector):
    source_id = "failing_source"
    source_name = "Failing Source"

    def fetch_records(self, *, limit=None, since=None, category=None) -> Iterator[RawOpportunityEnvelope]:
        raise TimeoutError("Simulated upstream API timeout")

    def map_to_canonical_dict(self, envelope: RawOpportunityEnvelope) -> dict:
        return {}


class TestPipelineE2EAndIdempotency(unittest.TestCase):
    def _build_fixture_greenhouse(self) -> GreenhouseConnector:
        return GreenhouseConnector(
            board_tokens=["acme"],
            fixture_payloads={
                "acme": {
                    "jobs": [
                        {
                            "id": 1,
                            "title": "Senior Data Engineer",
                            "company_name": "Acme Tech",
                            "location": {"name": "Bengaluru"},
                            "updated_at": "2026-06-01T08:00:00Z",
                            "content": "<p>Python, SQL, AWS, and Docker experience required.</p>",
                            "absolute_url": "https://boards.greenhouse.io/acme/jobs/1",
                        },
                        {
                            "id": 2,
                            "title": "Suspicious Instant Hire",
                            "company_name": "Unknown",
                            "location": {"name": "Remote"},
                            "updated_at": "2026-06-01T08:00:00Z",
                            "content": "<p>Apply now for instant hire with zero interview.</p>",
                            "absolute_url": "https://free-money.scam-test.invalid/verify-bank",
                        },
                        {
                            "id": 3,
                            "title": "",  # Invalid record -> quarantined
                            "company_name": "Acme Tech",
                            "content": "Short",
                            "absolute_url": "bad-url",
                        },
                    ]
                }
            },
        )

    def test_end_to_end_and_idempotency_across_repeated_runs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sm = SourceManager()
            sm.register_connector(self._build_fixture_greenhouse())
            mongo = MongoOpportunityStore()
            warehouse = PostgresAnalyticsStorage("sqlite:///:memory:")
            lake = LocalDataLakeStorage(tmp)

            pipeline = JobMasterPipeline(
                source_manager=sm,
                storage=lake,
                mongo_store=mongo,
                analytics_warehouse=warehouse,
                link_detector=JobLinkDetectorClient(mode="mock"),
            )

            # Run 1
            run1 = pipeline.run(source_ids=["greenhouse"], data_environment="production")
            self.assertEqual(run1.recordsFetched, 3)
            self.assertEqual(run1.recordsRejected, 1)
            self.assertEqual(run1.underReview, 1)  # Suspicious link quarantined
            self.assertEqual(run1.published, 1)
            self.assertEqual(mongo.db["opportunities"].count_documents({}), 1)

            first_doc = mongo.db["opportunities"].find_one({})
            assert first_doc is not None
            first_seen = first_doc["firstSeenAt"]

            # Run 2 (Idempotency): re-running same dataset must NOT create duplicates
            run2 = pipeline.run(source_ids=["greenhouse"], data_environment="production")
            self.assertEqual(mongo.db["opportunities"].count_documents({}), 1)
            self.assertEqual(run2.upserted, 0)
            second_doc = mongo.db["opportunities"].find_one({})
            assert second_doc is not None
            self.assertEqual(second_doc["firstSeenAt"], first_seen)

    def test_fault_isolation_and_unavailable_ml_model(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sm = SourceManager()
            sm.register_connector(_FailingConnector())
            sm.register_connector(self._build_fixture_greenhouse())
            mongo = MongoOpportunityStore()

            # Force link detector to fail -> records must be marked unverified, NOT silently published
            broken_detector = JobLinkDetectorClient(
                mode="python",
                python_predictor=lambda _url: (_ for _ in ()).throw(ConnectionError("ML down")),
            )

            pipeline = JobMasterPipeline(
                source_manager=sm,
                storage=LocalDataLakeStorage(tmp),
                mongo_store=mongo,
                link_detector=broken_detector,
            )
            run = pipeline.run(source_ids=["failing_source", "greenhouse"], data_environment="production")
            self.assertEqual(run.status, "PARTIAL_FAILURE")
            self.assertEqual(run.recordsFetched, 3)  # Greenhouse still succeeded!
            self.assertEqual(run.linkChecksFailed, 2)
            self.assertEqual(run.published, 0)  # Unverified records not silently published

    def test_partial_bulk_write_failure_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sm = SourceManager()
            sm.register_connector(self._build_fixture_greenhouse())
            mongo = MongoOpportunityStore()
            # Force bulk write error on the valid opportunity ID
            from data_engineering.transformation.normalize import build_opportunity_id

            failing_id = build_opportunity_id("greenhouse", "acme:1")
            mongo.db["opportunities"].fail_on_opportunity_ids.add(failing_id)

            pipeline = JobMasterPipeline(
                source_manager=sm,
                storage=LocalDataLakeStorage(tmp),
                mongo_store=mongo,
            )
            run = pipeline.run(source_ids=["greenhouse"], data_environment="production")
            self.assertTrue(any(e.get("stage") == "mongodb" for e in run.errors))
            self.assertEqual(run.published, 0)


if __name__ == "__main__":
    unittest.main()
