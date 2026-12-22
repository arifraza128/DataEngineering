"""Unit tests for unified schema, transformations, validation, deduplication, and risk policy."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone

from pydantic import ValidationError

from data_engineering.deduplication.similarity_matching import DeduplicationEngine
from data_engineering.fraud_detection.link_detector_client import JobLinkDetectorClient
from data_engineering.fraud_detection.risk_policy import LinkRiskPolicy
from data_engineering.schemas.opportunity import LinkRiskStatus, OpportunitySchema
from data_engineering.transformation.clean import canonicalize_url, clean_html_description
from data_engineering.transformation.normalize import transform_opportunity
from data_engineering.transformation.skill_normalization import normalize_skill_list
from data_engineering.validation.validate import validate_batch


class TestSchemaAndTransforms(unittest.TestCase):
    def test_skill_normalization_synonyms(self) -> None:
        normalized, original = normalize_skill_list(["K8s", "GCP", "AWS", "python3", "k8s"])
        self.assertEqual(normalized, ["Kubernetes", "Google Cloud Platform", "Amazon Web Services", "Python"])
        self.assertEqual(len(original), 5)

    def test_html_cleaning_and_url_canonicalization(self) -> None:
        cleaned = clean_html_description("<h1>Role</h1><p>Build <b>APIs</b></p><script>alert(1)</script>")
        self.assertIn("Build", cleaned)
        self.assertNotIn("script", cleaned.lower())
        self.assertNotIn("<h1>", cleaned)

        url = canonicalize_url("https://Jobs.Example.org/apply/?job_id=42&utm_source=x&fbclid=123#top")
        self.assertEqual(url, "https://jobs.example.org/apply?job_id=42")

    def test_synthetic_isolation_enforced_in_schema(self) -> None:
        with self.assertRaises(ValidationError):
            OpportunitySchema(
                opportunityId="opp_bad_syn_1",
                sourceOpportunityId="syn_1",
                sourceId="synthetic_generator",
                sourceName="synthetic_generator",
                sourceCategory="jobs",
                title="Synthetic Engineer",
                organization="SynthCore",
                description="Synthetic test record with wrong environment.",
                category="full_time_job",
                applicationUrl="https://jobs.synthetic.invalid/1",
                isSynthetic=True,
                dataEnvironment="production",
            )

        with self.assertRaises(ValidationError):
            OpportunitySchema(
                opportunityId="opp_bad_syn_2",
                sourceOpportunityId="syn_2",
                sourceId="synthetic_generator",
                sourceName="synthetic_generator",
                sourceCategory="jobs",
                title="Synthetic Engineer",
                organization="SynthCore",
                description="Synthetic test record with non-invalid domain.",
                category="full_time_job",
                applicationUrl="https://real-company.com/jobs/1",
                isSynthetic=True,
                dataEnvironment="test",
            )

    def test_validation_accepts_missing_optional_fields_and_rejects_invalid(self) -> None:
        good_minimal = transform_opportunity(
            {
                "sourceOpportunityId": "gh_101",
                "sourceId": "greenhouse",
                "sourceName": "Greenhouse",
                "sourceCategory": "jobs",
                "title": "Data Engineer",
                "organization": "Acme Corp",
                "description": "Build scalable Python and SQL ETL pipelines for analytics.",
                "category": "full-time",
                "applicationUrl": "https://boards.greenhouse.io/acme/jobs/101",
            }
        )
        bad_missing_title = transform_opportunity(
            {
                "sourceOpportunityId": "gh_102",
                "sourceId": "greenhouse",
                "sourceName": "Greenhouse",
                "sourceCategory": "jobs",
                "title": "",
                "organization": "Acme Corp",
                "description": "Valid description but missing title.",
                "category": "full-time",
            }
        )
        outcome = validate_batch([good_minimal, bad_missing_title], run_id="test_run_1")
        self.assertEqual(len(outcome.accepted), 1)
        self.assertEqual(outcome.rejected_count, 1)
        self.assertEqual(len(outcome.quarantine.records), 1)

    def test_layered_deduplication_and_no_false_merges(self) -> None:
        base = {
            "sourceId": "greenhouse",
            "sourceName": "Greenhouse",
            "sourceCategory": "jobs",
            "title": "Backend Engineer",
            "organization": "Novaloom Systems",
            "description": "Design distributed Python and PostgreSQL services for cloud scale.",
            "category": "full_time_job",
            "location": "Bengaluru",
            "postedAt": datetime(2026, 6, 1, tzinfo=timezone.utc),
        }
        r1 = transform_opportunity(
            {**base, "sourceOpportunityId": "1", "applicationUrl": "https://jobs.novaloom.invalid/1"}
        )
        # Level 2 canonical URL duplicate (tracking param added)
        r2 = transform_opportunity(
            {
                **base,
                "sourceOpportunityId": "2",
                "applicationUrl": "https://jobs.novaloom.invalid/1?utm_source=linkedin",
            }
        )
        # Distinct vacancy at another company with identical title (must NOT merge)
        r3 = transform_opportunity(
            {
                **base,
                "sourceOpportunityId": "3",
                "organization": "Veridian Dataworks",
                "applicationUrl": "https://jobs.veridian.invalid/3",
            }
        )
        validated = validate_batch([r1, r2, r3]).accepted
        res = DeduplicationEngine().deduplicate(validated)
        self.assertEqual(len(res.unique_opportunities), 2)
        self.assertEqual(len(res.duplicates), 1)
        self.assertEqual(res.duplicates[0].matchLevel, "canonical_url")

    def test_risk_policy_quarantines_risky_and_unverified(self) -> None:
        detector = JobLinkDetectorClient(mode="mock")
        policy = LinkRiskPolicy()

        safe_pred = detector.predict("https://careers.synthcore.invalid/jobs/1")
        self.assertEqual(policy.evaluate(safe_pred).link_risk_status, LinkRiskStatus.NO_RISK_DETECTED)
        self.assertTrue(policy.evaluate(safe_pred).eligible_for_publication)

        risky_pred = detector.predict("https://free-money.scam-test.invalid/verify-bank")
        self.assertEqual(policy.evaluate(risky_pred).link_risk_status, LinkRiskStatus.POTENTIALLY_RISKY)
        self.assertFalse(policy.evaluate(risky_pred).eligible_for_publication)

        unverified_dec = policy.evaluate(None)
        self.assertEqual(unverified_dec.link_risk_status, LinkRiskStatus.UNVERIFIED)
        self.assertFalse(unverified_dec.eligible_for_publication)


if __name__ == "__main__":
    unittest.main()
