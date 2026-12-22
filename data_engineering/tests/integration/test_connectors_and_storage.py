"""Integration tests for connectors, storage, MongoDB, SQLAlchemy analytics, ATS, recommender, and API."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from data_engineering.ai_integration.ats_adapter import ATSServiceAdapter
from data_engineering.ai_integration.recommendation_engine import (
    CandidateProfile,
    recommend_opportunities,
)
from data_engineering.analytics.opportunity_analytics import persist_opportunity_snapshot
from data_engineering.analytics.skills_analytics import persist_skills_demand
from data_engineering.api_bridge.app import create_api_app
from data_engineering.config.settings import Settings
from data_engineering.loading.bulk_upsert import bulk_upsert_opportunities
from data_engineering.sources.adzuna.connector import AdzunaConnector
from data_engineering.sources.csv.connector import CsvJsonConnector
from data_engineering.sources.greenhouse.connector import GreenhouseConnector
from data_engineering.sources.lever.connector import LeverConnector
from data_engineering.sources.rss.connector import RssFeedConnector
from data_engineering.storage.mongodb_storage import MongoOpportunityStore
from data_engineering.storage.postgres_storage import (
    OpportunityDailySnapshot,
    PostgresAnalyticsStorage,
    SkillsDemand,
)
from data_engineering.storage.raw_storage import LocalDataLakeStorage
from data_engineering.storage.s3_storage import S3DataLakeStorage
from data_engineering.synthetic_data.resume_generator import write_minimal_docx, write_minimal_pdf
from data_engineering.transformation.normalize import transform_opportunity
from data_engineering.validation.validate import validate_batch


class _FakeS3Client:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put_object(self, **kwargs: object) -> dict[str, str]:
        self.objects[f"{kwargs['Bucket']}/{kwargs['Key']}"] = bytes(kwargs["Body"])  # type: ignore[arg-type]
        return {"ETag": "mock-etag"}


class TestConnectorsAndStorage(unittest.TestCase):
    def test_all_source_connectors_with_fixtures(self) -> None:
        gh = GreenhouseConnector(
            board_tokens=["demo"],
            fixture_payloads={
                "demo": {
                    "jobs": [
                        {
                            "id": 1001,
                            "title": "Cloud Engineer",
                            "company_name": "DemoCloud",
                            "location": {"name": "Remote"},
                            "updated_at": "2026-06-01T10:00:00Z",
                            "content": "<p>Manage AWS and K8s clusters.</p>",
                            "absolute_url": "https://boards.greenhouse.io/demo/jobs/1001",
                        }
                    ]
                }
            },
        )
        gh_envs = list(gh.fetch_records())
        self.assertEqual(len(gh_envs), 1)
        self.assertEqual(gh.map_to_canonical_dict(gh_envs[0])["title"], "Cloud Engineer")

        lv = LeverConnector(
            sites=["demosite"],
            fixture_payloads={
                "demosite": [
                    {
                        "id": "lv-1",
                        "text": "Data Engineer Intern",
                        "createdAt": 1780000000000,
                        "categories": {"location": "Bengaluru", "commitment": "Internship"},
                        "descriptionPlain": "Build Python ETL pipelines.",
                        "hostedUrl": "https://jobs.lever.co/demosite/lv-1",
                    }
                ]
            },
        )
        lv_envs = list(lv.fetch_records())
        self.assertEqual(len(lv_envs), 1)

        az = AdzunaConnector(
            country="in",
            fixture_pages=[
                {
                    "results": [
                        {
                            "id": "az-1",
                            "title": "ML Engineer",
                            "company": {"display_name": "AI Labs India"},
                            "location": {"display_name": "Hyderabad"},
                            "description": "PyTorch and FastAPI production models.",
                            "redirect_url": "https://www.adzuna.in/land/ad/az-1",
                            "salary_min": 1200000,
                            "salary_max": 1800000,
                        }
                    ]
                }
            ],
        )
        az_envs = list(az.fetch_records())
        self.assertEqual(len(az_envs), 1)

        rss = RssFeedConnector(
            feed_urls=["https://events.example.org/rss.xml"],
            fixture_xml={
                "https://events.example.org/rss.xml": """<?xml version="1.0"?>
                <rss version="2.0"><channel><title>DevEvents</title>
                <item><guid>ev-1</guid><title>Cloud Hackathon 2026</title>
                <link>https://events.example.org/hack-2026</link>
                <description>48-hour cloud native hackathon.</description></item>
                </channel></rss>"""
            },
        )
        rss_envs = list(rss.fetch_records())
        self.assertEqual(len(rss_envs), 1)

    def test_local_and_s3_medallion_storage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lake = LocalDataLakeStorage(tmp)
            p, cnt = lake.write_bronze("jobs", "greenhouse", "ingestion_20260601_001", [{"id": 1}])
            self.assertEqual(cnt, 1)
            self.assertTrue(p.exists())
            self.assertEqual(lake.read_jsonl_gz(p), [{"id": 1}])

        fake_s3 = _FakeS3Client()
        s3_store = S3DataLakeStorage("job-master-data", s3_client=fake_s3)
        uri, cnt = s3_store.write_bronze("jobs", "greenhouse", "ingestion_20260601_001", [{"id": 1}])
        self.assertEqual(cnt, 1)
        self.assertTrue(uri.startswith("s3://job-master-data/bronze/jobs/"))
        self.assertEqual(len(fake_s3.objects), 1)

    def test_postgres_analytics_warehouse(self) -> None:
        warehouse = PostgresAnalyticsStorage("sqlite:///:memory:")
        rec = transform_opportunity(
            {
                "sourceOpportunityId": "pg_1",
                "sourceId": "greenhouse",
                "sourceName": "Greenhouse",
                "sourceCategory": "jobs",
                "title": "Data Engineer",
                "organization": "DemoCorp",
                "description": "Python, SQL, Docker, and AWS data pipelines.",
                "category": "full_time_job",
                "location": "Bengaluru",
                "applicationUrl": "https://boards.greenhouse.io/democorp/jobs/1",
            }
        )
        opps = validate_batch([rec]).accepted
        persist_opportunity_snapshot(warehouse, opps, data_environment="test")
        persist_skills_demand(warehouse, opps)
        with warehouse.session() as sess:
            self.assertEqual(sess.query(OpportunityDailySnapshot).count(), 1)
            self.assertGreater(sess.query(SkillsDemand).count(), 0)

    def test_ats_adapter_pdf_and_docx_and_recommender(self) -> None:
        ats = ATSServiceAdapter(mode="mock")
        sample_text = (
            "Aarav Sharma\nSKILLS\nPython, SQL, Docker, Kubernetes, Amazon Web Services\n"
            "EXPERIENCE\nImproved ETL throughput by 35%.\nEDUCATION\nB.Tech Computer Science"
        )
        opp = {
            "opportunityId": "opp_rec_1",
            "title": "Data Engineer",
            "organization": "DemoCorp",
            "category": "full_time_job",
            "location": "Bengaluru",
            "workMode": "remote",
            "requiredSkills": ["Python", "SQL", "Docker", "Terraform"],
            "preferredSkills": ["Kubernetes"],
            "status": "active",
            "linkRiskStatus": "no_risk_detected",
            "isSynthetic": False,
            "dataEnvironment": "production",
        }
        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = Path(tmp) / "resume.pdf"
            docx_path = Path(tmp) / "resume.docx"
            write_minimal_pdf(sample_text, pdf_path)
            write_minimal_docx(sample_text, docx_path)

            pdf_res = ats.analyze_resume_file("resume.pdf", pdf_path.read_bytes(), opportunity=opp)
            docx_res = ats.analyze_resume_file("resume.docx", docx_path.read_bytes(), opportunity=opp)
            self.assertGreater(pdf_res.estimatedCompatibilityScore, 40.0)
            self.assertIn("Python", docx_res.matchedSkills)
            self.assertIn("Terraform", docx_res.missingSkills)

        profile = CandidateProfile(
            candidateId="c1",
            skills=["Python", "SQL", "Docker", "K8s"],
            yearsOfExperience=3,
            preferredLocations=["Bengaluru"],
            preferredWorkModes=["remote"],
        )
        recs = recommend_opportunities(profile, [opp], production_only=True)
        self.assertEqual(len(recs), 1)
        self.assertGreater(recs[0].matchScore, 60.0)
        self.assertIn("Matches", recs[0].explanation)

    def test_mern_api_bridge_endpoints(self) -> None:
        store = MongoOpportunityStore()
        rec = transform_opportunity(
            {
                "sourceOpportunityId": "api_1",
                "sourceId": "greenhouse",
                "sourceName": "Greenhouse",
                "sourceCategory": "jobs",
                "title": "Platform Engineer",
                "organization": "Acme Cloud",
                "description": "Build Kubernetes, Terraform, and Python cloud platforms.",
                "category": "full_time_job",
                "location": "Remote",
                "applicationUrl": "https://boards.greenhouse.io/acme/jobs/api_1",
                "isSynthetic": False,
                "dataEnvironment": "production",
                "linkRiskStatus": "no_risk_detected",
            }
        )
        opps = validate_batch([rec]).accepted
        bulk_upsert_opportunities(store.db["opportunities"], opps)

        cfg = Settings(internal_api_token="secret-admin-token")
        app = create_api_app(store=store, settings=cfg)
        client = TestClient(app)

        self.assertEqual(client.get("/health").status_code, 200)
        self.assertEqual(client.get("/api/opportunities").json()["count"], 1)
        self.assertEqual(client.get("/api/opportunities/search?q=Platform").json()["count"], 1)
        self.assertEqual(client.get("/api/opportunities/recommended?skills=Python,Kubernetes").json()["count"], 1)

        # Admin endpoint enforces auth
        self.assertEqual(client.get("/api/admin/data-sources").status_code, 403)
        self.assertEqual(
            client.get("/api/admin/data-sources", headers={"x-internal-token": "secret-admin-token"}).status_code,
            200,
        )


if __name__ == "__main__":
    unittest.main()
