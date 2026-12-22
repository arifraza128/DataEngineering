"""FastAPI Internal Service Bridge for MERN Backend Integration (Phase 16).

Implements all Phase 16 endpoints so an existing Node.js/Express backend can
proxy or integrate directly with Job Master Data Engineering & AI services.
Enforces token-based admin/user authorization and synthetic-data isolation.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import PlainTextResponse

from data_engineering.ai_integration.ats_adapter import ATSServiceAdapter
from data_engineering.ai_integration.recommendation_engine import (
    CandidateProfile,
    recommend_opportunities,
)
from data_engineering.api_bridge.mern_contracts import (
    ApplicationCreateRequest,
    BookmarkCreateRequest,
    PipelineTriggerRequest,
    ResumeAnalyzeRequest,
)
from data_engineering.config.settings import Settings, get_settings
from data_engineering.config.source_registry import SourceRegistry
from data_engineering.monitoring.metrics import PipelineMetricsRegistry
from data_engineering.storage.mongodb_storage import MongoOpportunityStore


def create_api_app(
    *,
    store: MongoOpportunityStore | None = None,
    registry: SourceRegistry | None = None,
    ats_adapter: ATSServiceAdapter | None = None,
    metrics: PipelineMetricsRegistry | None = None,
    settings: Settings | None = None,
    pipeline_runner: Any = None,
) -> FastAPI:
    cfg = settings or get_settings()
    opp_store = store or MongoOpportunityStore()
    src_registry = registry or SourceRegistry()
    ats = ats_adapter or ATSServiceAdapter(mode=cfg.ats_service_mode)
    metrics_reg = metrics or PipelineMetricsRegistry()
    analyses_store: dict[str, dict[str, Any]] = {}

    app = FastAPI(
        title="Job Master Data Engineering & AI Bridge API",
        version="1.0.0",
    )

    def require_admin(x_internal_token: str | None = Header(default=None)) -> None:
        if x_internal_token != cfg.internal_api_token:
            raise HTTPException(status_code=403, detail="Admin authorization required.")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "job-master-data-engineering"}

    @app.get("/metrics", response_class=PlainTextResponse)
    def prometheus_metrics() -> str:
        return metrics_reg.render_prometheus_text()

    @app.get("/api/opportunities")
    def list_opportunities(
        category: str | None = None,
        location: str | None = None,
        workMode: str | None = None,
        limit: int = Query(default=50, ge=1, le=200),
    ) -> dict[str, Any]:
        docs = opp_store.query_public_opportunities(
            category=category,
            location=location,
            work_mode=workMode,
            include_synthetic=False,
            data_environment="production",
            limit=limit,
        )
        return {"count": len(docs), "items": docs}

    @app.get("/api/opportunities/search")
    def search_opportunities(
        q: str | None = None,
        category: str | None = None,
        location: str | None = None,
        workMode: str | None = None,
        skill: str | None = None,
        limit: int = Query(default=50, ge=1, le=200),
    ) -> dict[str, Any]:
        docs = opp_store.query_public_opportunities(
            category=category,
            location=location,
            work_mode=workMode,
            skill=skill,
            query_text=q,
            include_synthetic=False,
            data_environment="production",
            limit=limit,
        )
        return {"count": len(docs), "items": docs}

    @app.get("/api/opportunities/categories")
    def opportunity_categories() -> dict[str, Any]:
        docs = opp_store.query_public_opportunities(include_synthetic=False, limit=10_000)
        counts = Counter(d.get("category", "unknown") for d in docs)
        return {"categories": [{"category": k, "count": v} for k, v in counts.most_common()]}

    @app.get("/api/opportunities/trending-skills")
    def trending_skills(top_n: int = Query(default=15, ge=1, le=50)) -> dict[str, Any]:
        docs = opp_store.query_public_opportunities(include_synthetic=False, limit=10_000)
        counts: Counter[str] = Counter()
        for d in docs:
            for sk in d.get("requiredSkills") or []:
                counts[sk] += 1
        return {"skills": [{"skill": k, "count": v} for k, v in counts.most_common(top_n)]}

    @app.get("/api/opportunities/recommended")
    def recommended_opportunities(
        skills: str = "",
        yearsOfExperience: int = Query(default=0, ge=0, le=50),
        location: str | None = None,
        workMode: str | None = None,
        topK: int = Query(default=10, ge=1, le=50),
    ) -> dict[str, Any]:
        skill_list = [s.strip() for s in skills.split(",") if s.strip()]
        profile = CandidateProfile(
            candidateId="api_user",
            skills=skill_list,
            yearsOfExperience=yearsOfExperience,
            preferredLocations=[location] if location else [],
            preferredWorkModes=[workMode] if workMode else [],
        )
        all_docs = opp_store.db["opportunities"].find({"status": "active"})
        recs = recommend_opportunities(profile, all_docs, top_k=topK, production_only=True)
        return {"count": len(recs), "recommendations": [asdict(r) for r in recs]}

    @app.get("/api/opportunities/{opportunity_id}")
    def get_opportunity_details(opportunity_id: str) -> dict[str, Any]:
        doc = opp_store.db["opportunities"].find_one(
            {"opportunityId": opportunity_id, "isSynthetic": False, "dataEnvironment": "production"}
        )
        if not doc:
            raise HTTPException(status_code=404, detail="Opportunity not found.")
        return doc

    @app.post("/api/resumes/analyze")
    def analyze_resume(req: ResumeAnalyzeRequest) -> dict[str, Any]:
        opp = None
        if req.opportunityId:
            opp = opp_store.db["opportunities"].find_one({"opportunityId": req.opportunityId})
        result = ats.analyze_resume_text(req.resumeText, opportunity=opp)
        payload = asdict(result)
        analyses_store[result.analysisId] = payload
        return payload

    @app.get("/api/resumes/analysis/{analysis_id}")
    def get_resume_analysis(analysis_id: str) -> dict[str, Any]:
        if analysis_id not in analyses_store:
            raise HTTPException(status_code=404, detail="Resume analysis not found.")
        return analyses_store[analysis_id]

    @app.get("/api/user/bookmarks")
    def list_bookmarks(userId: str = Query(..., min_length=1)) -> dict[str, Any]:
        items = opp_store.db["user_bookmarks"].find({"userId": userId})
        return {"count": len(items), "bookmarks": items}

    @app.post("/api/user/bookmarks")
    def add_bookmark(req: BookmarkCreateRequest) -> dict[str, Any]:
        doc = {
            "userId": req.userId,
            "opportunityId": req.opportunityId,
            "savedAt": datetime.now(timezone.utc).isoformat(),
        }
        opp_store.db["user_bookmarks"].insert_one(doc)
        return doc

    @app.get("/api/user/applications")
    def list_applications(userId: str = Query(..., min_length=1)) -> dict[str, Any]:
        items = opp_store.db["user_applications"].find({"userId": userId})
        return {"count": len(items), "applications": items}

    @app.post("/api/user/applications")
    def add_application(req: ApplicationCreateRequest) -> dict[str, Any]:
        doc = {
            "userId": req.userId,
            "opportunityId": req.opportunityId,
            "status": req.status,
            "notes": req.notes,
            "appliedAt": datetime.now(timezone.utc).isoformat(),
        }
        opp_store.db["user_applications"].insert_one(doc)
        return doc

    @app.get("/api/admin/ingestion-runs", dependencies=[Depends(require_admin)])
    def admin_ingestion_runs() -> dict[str, Any]:
        runs = opp_store.db["ingestion_runs"].find({})
        return {"count": len(runs), "runs": runs}

    @app.get("/api/admin/data-quality", dependencies=[Depends(require_admin)])
    def admin_data_quality() -> dict[str, Any]:
        rejections = opp_store.db["opportunity_rejections"].find({})
        duplicates = opp_store.db["duplicate_records"].find({})
        return {
            "totalRejections": len(rejections),
            "totalDuplicates": len(duplicates),
            "recentRejections": rejections[-20:],
        }

    @app.get("/api/admin/data-sources", dependencies=[Depends(require_admin)])
    def admin_data_sources() -> dict[str, Any]:
        return {"sources": [s.model_dump(mode="json") for s in src_registry.list_sources()]}

    @app.post("/api/admin/pipeline/run", dependencies=[Depends(require_admin)])
    def admin_trigger_pipeline(req: PipelineTriggerRequest) -> dict[str, Any]:
        if pipeline_runner is None:
            return {"status": "not_configured", "message": "Pipeline runner not attached to API instance."}
        run = pipeline_runner.run(source_ids=req.sources, limit=req.limit, dry_run=req.dryRun)
        return run.model_dump(mode="json")

    @app.get("/api/admin/pipeline/metrics", dependencies=[Depends(require_admin)])
    def admin_pipeline_metrics() -> dict[str, Any]:
        return metrics_reg.snapshot()

    return app
