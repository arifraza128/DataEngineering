"""Security & synthetic-to-production isolation tests (Phase 21 F)."""

from __future__ import annotations

import unittest

from data_engineering.ai_integration.ats_adapter import validate_resume_upload
from data_engineering.fraud_detection.link_detector_client import (
    JobLinkDetectorClient,
    validate_url_ssrf_safe,
)
from data_engineering.loading.bulk_upsert import bulk_upsert_opportunities
from data_engineering.monitoring.logger import redact_sensitive_fields
from data_engineering.storage.mongodb_storage import MongoOpportunityStore
from data_engineering.synthetic_data.opportunity_generator import SyntheticOpportunityGenerator
from data_engineering.transformation.normalize import transform_opportunity
from data_engineering.validation.validate import validate_batch


class TestSecurityAndIsolation(unittest.TestCase):
    def test_ssrf_protection_blocks_internal_targets(self) -> None:
        for bad_url in (
            "http://127.0.0.1:8080/admin",
            "http://localhost/secret",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.5/internal",
            "file:///etc/passwd",
        ):
            safe, reason = validate_url_ssrf_safe(bad_url)
            self.assertFalse(safe, f"Expected SSRF block for {bad_url}")
            self.assertIsNotNone(reason)

        pred = JobLinkDetectorClient(mode="mock").predict("http://127.0.0.1:8000/internal")
        self.assertTrue(pred.ssrf_blocked)
        self.assertEqual(pred.risk_score, 1.0)

    def test_resume_upload_validation(self) -> None:
        ok, _ = validate_resume_upload("evil.exe", b"MZ\x90\x00")
        self.assertFalse(ok)

        ok_spoof, _ = validate_resume_upload("fake.pdf", b"NOT_A_PDF_HEADER")
        self.assertFalse(ok_spoof)

        ok_huge, _ = validate_resume_upload("big.txt", b"a" * (6 * 1024 * 1024), max_size_mb=5)
        self.assertFalse(ok_huge)

    def test_log_redaction_masks_secrets_and_resumes(self) -> None:
        redacted = redact_sensitive_fields(
            {
                "ADZUNA_APP_KEY": "live-secret",
                "password": "my-password",
                "resumeText": "Private Candidate Resume Content",
                "nested": {"api_key": "abc123", "safeField": "ok"},
            }
        )
        self.assertEqual(redacted["ADZUNA_APP_KEY"], "***REDACTED***")
        self.assertEqual(redacted["password"], "***REDACTED***")
        self.assertEqual(redacted["resumeText"], "***REDACTED***")
        self.assertEqual(redacted["nested"]["api_key"], "***REDACTED***")
        self.assertEqual(redacted["nested"]["safeField"], "ok")

    def test_synthetic_records_never_leak_into_production_queries(self) -> None:
        store = MongoOpportunityStore()
        syn_batch = next(SyntheticOpportunityGenerator(seed=7).iter_opportunities(total_records=20, chunk_size=20))
        transformed = [transform_opportunity(r) for r in syn_batch]
        valid_syn = validate_batch(transformed).accepted
        for opp in valid_syn:
            self.assertTrue(opp.isSynthetic)
            self.assertEqual(opp.dataEnvironment, "test")
        bulk_upsert_opportunities(store.db["opportunities"], valid_syn)

        # Public production discovery MUST return 0 synthetic records
        prod_results = store.query_public_opportunities(include_synthetic=False, data_environment="production")
        self.assertEqual(len(prod_results), 0)

        # Explicit test query sees them
        test_results = store.query_public_opportunities(include_synthetic=True, data_environment="test")
        self.assertGreater(len(test_results), 0)


if __name__ == "__main__":
    unittest.main()
