# Job Master — Data Engineering & AI Integration Module

**Discover Opportunities. Explore Possibilities. Build Your Future.**

This repository implements the standalone **Job Master Data Engineering** module using a production-minded **Medallion Architecture (Bronze → Silver → Gold)** with pluggable adapters for integrating into an existing **MERN application**, **Job Link Scam Detector**, and **ATS Resume Score Checker**.

---

## 1. Architecture Overview

```text
Authorized Sources (Greenhouse, Lever, Adzuna, RSS, CSV/JSON, Curated Feeds)
        │
        ▼
  Ingestion Engine (independent fault-isolated connectors, retries, run IDs)
        │
        ▼
  Bronze Layer (raw payloads preserved in gzipped JSONL, date-partitioned)
        │
        ▼
  Silver Layer (HTML stripping, UTC dates, category/skill normalization)
        │
        ▼
  Data Quality Validation (Pydantic + transparent scoring + quarantine)
        │
        ▼
  Layered Deduplication (Source ID → Canonical URL → Fingerprint → Blocked TF-IDF)
        │
        ▼
  Job Link Risk Detection (pluggable ML adapter + SSRF guard + risk policy)
        │
        ▼
  Gold Layer & MongoDB Loader (idempotent bulkWrite/upsert, preserves firstSeenAt)
        │
        ├──► Optional PostgreSQL/SQLite Analytics Warehouse (SQLAlchemy)
        └──► FastAPI MERN Bridge + ATS Adapter + Explainable Recommender
```

---

## 2. Unified Opportunity Schema (`data_engineering/schemas/opportunity.py`)

All external sources are normalized into `OpportunitySchema` with:
- **UTC timestamps** internally (`applicationDeadline`, `postedAt`, `firstSeenAt`, `lastSeenAt`, `lastVerifiedAt`, `createdAt`, `updatedAt`).
- **Explicit enums** for `category`, `workMode`, `employmentType`, `status`, `linkRiskStatus`, `dataEnvironment`, and `dataQualityStatus`.
- **Nullable optional fields** (`salary`, `currency`, `preferredSkills`, `eligibility`, `education`) so valid records are never rejected for missing optional fields.
- **Mandatory synthetic-data isolation**: every synthetic record enforces `isSynthetic=True`, `dataEnvironment="test"`, and reserved `.invalid` domains, and is excluded from public production queries by default.

---

## 3. Data Sources & License Governance

| Source ID | Connector | Access / License Note |
| --- | --- | --- |
| `greenhouse` | `GreenhouseConnector` | Published employer boards via `GREENHOUSE_BOARDS` |
| `lever` | `LeverConnector` | Published employer postings via `LEVER_SITES` |
| `adzuna` | `AdzunaConnector` | Authenticated via `ADZUNA_APP_ID` / `ADZUNA_APP_KEY` |
| `rss_feed` | `RssFeedConnector` | Authorized RSS 2.0 / Atom feeds |
| `csv_import` | `CsvJsonConnector` | Authorized CSV / JSON / JSONL imports with license guardrails (`import_dataset.py`) |
| `internship_feed` | `InternshipSourceConnector` | Curated internship feeds / admin imports |
| `hackathon_feed` | `HackathonSourceConnector` | Curated hackathon & competition feeds |
| `event_feed` | `EventSourceConnector` | Curated technical events, workshops & certifications |
| `synthetic_generator` | `SyntheticOpportunityGenerator` | Test-only deterministic synthetic fixtures (strictly isolated) |

> **License caution:** Non-commercial datasets (such as CC BY-NC-SA 4.0 samples) are blocked from `production` imports by `import_dataset.py` unless cleared.

---

## 4. Local Setup & Execution

### Install Dependencies
```bash
python -m pip install -r requirements.txt
cp .env.example .env
```

### Run the Pipeline Manually (CLI)
```bash
# Dry run with 500 synthetic test opportunities (isolated in dataEnvironment=test)
python -m data_engineering.scripts.run_pipeline --synthetic-count 500 --dry-run

# Import an authorized CSV/JSON/JSONL file
python -m data_engineering.scripts.run_pipeline --input-file ./sample_jobs.csv --limit 1000

# Run configured external connectors (requires GREENHOUSE_BOARDS / LEVER_SITES / ADZUNA_* in .env)
python -m data_engineering.scripts.run_pipeline --source greenhouse --source lever --date 2026-06-01 --dry-run
```

### Generate Synthetic Datasets (100K Opportunities + 10K Resumes/JDs + 200 PDF/DOCX)
```bash
python -m data_engineering.scripts.generate_synthetic_data --output-dir ./data_lake/synthetic
```

### Inspect & Import an Authorized Dataset
```bash
python -m data_engineering.scripts.import_dataset --file ./dataset.csv --dataset-key onet_31 --env test
```

### Start the MERN Integration API Bridge
```bash
uvicorn data_engineering.api_bridge.app:create_api_app --factory --host 0.0.0.0 --port 8000
```

---

## 5. Integrating Your Existing AI/ML Services & MERN App

1. **Existing Job Link Scam Detector** (`data_engineering/fraud_detection/link_detector_client.py`):
   - Set `LINK_DETECTOR_MODE=http` and `LINK_DETECTOR_URL=http://<service>/predict`, **or** pass your existing Python model callable via `JobLinkDetectorClient(mode="python", python_predictor=your_fn)`.
   - Never fetches arbitrary application URLs from the server (SSRF-protected). Marks records `unverified` if the model is unavailable.
2. **Existing ATS Resume Score Checker** (`data_engineering/ai_integration/ats_adapter.py`):
   - Set `ATS_SERVICE_MODE=http` and `ATS_SERVICE_URL=http://<service>/analyze`, **or** pass your existing Python analyzer via `ATSServiceAdapter(mode="python", python_analyzer=your_fn)`.
3. **Existing MERN Backend** (`data_engineering/api_bridge/app.py`):
   - Exposes all Phase 16 REST endpoints (`/api/opportunities/*`, `/api/resumes/*`, `/api/user/*`, `/api/admin/*`) plus `/health` and `/metrics`.
   - Protect admin routes using `x-internal-token` matching `INTERNAL_API_TOKEN`.

---

## 6. Infrastructure, Docker & CI/CD

- **Docker**: `docker/Dockerfile` (non-root user, health check), `docker/docker-compose.dev.yml`, `docker/docker-compose.prod.yml`.
- **Terraform (AWS)**: `infrastructure/terraform/` defines encrypted S3 data lake + private resume bucket, least-privilege ECS IAM role, Secrets Manager placeholder, ECR repository, and CloudWatch log group. Run `terraform plan` before any cloud deployment; no cloud resources are created automatically.
- **Monitoring**: Prometheus scrape config (`infrastructure/monitoring/prometheus.yml`) and Grafana dashboard (`infrastructure/monitoring/grafana-dashboard.json`).
- **CI/CD**: `.github/workflows/ci.yml` and `.github/workflows/scheduled-ingestion.yml`.

---

## 7. Testing & Verification

```bash
# Run full unit, integration, E2E, idempotency, failure, and security test suite
python -m unittest discover -s data_engineering/tests -p "test_*.py" -v

# Run 10K / 50K / 100K scale performance benchmarks
python -m data_engineering.tests.performance.benchmark_scale
```

---

## 8. Implementation Status & Known Limitations

- **Completed & Verified Offline**: Unified schema, source registry, all 8 connector interfaces (tested with fixtures), dataset inspector/importer, 100K synthetic opportunity generator, 10K resume/JD + 200 PDF/DOCX generator, ingestion engine, Bronze/Silver/Gold local data lake + mocked S3 backend, validation & quarantine, 4-level deduplication, link-risk policy + SSRF protection, idempotent MongoDB bulk upsert (in-memory verified), optional SQLAlchemy analytics (SQLite verified), ATS adapter, explainable recommender, FastAPI MERN bridge, CLI orchestration, Prometheus metrics, Docker/Terraform/CI configs, and automated tests.
- **Pending External Configuration / Integration**: Live MongoDB/PostgreSQL server connections, live AWS S3/Terraform apply (requires AWS credentials and approval), live Adzuna/Greenhouse/Lever API credentials, wiring to your existing MERN frontend/backend repository, and wiring to your existing trained Scam Detector and ATS model artifacts.
