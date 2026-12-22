"""MERN Backend REST API Contract definitions (Phase 16)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class BookmarkCreateRequest(BaseModel):
    userId: str = Field(..., min_length=1)
    opportunityId: str = Field(..., min_length=3)


class ApplicationCreateRequest(BaseModel):
    userId: str = Field(..., min_length=1)
    opportunityId: str = Field(..., min_length=3)
    status: str = Field(default="applied")
    notes: str | None = None


class ResumeAnalyzeRequest(BaseModel):
    resumeText: str = Field(..., min_length=20)
    opportunityId: str | None = None


class PipelineTriggerRequest(BaseModel):
    sources: list[str] | None = None
    dryRun: bool = False
    limit: int | None = Field(default=None, ge=1, le=100_000)


class RecommendationQueryRequest(BaseModel):
    candidateId: str = "anonymous"
    skills: list[str] = Field(default_factory=list)
    yearsOfExperience: int = Field(default=0, ge=0, le=50)
    preferredLocations: list[str] = Field(default_factory=list)
    preferredWorkModes: list[str] = Field(default_factory=list)
    careerInterests: list[str] = Field(default_factory=list)
    topK: int = Field(default=10, ge=1, le=50)
    includeSynthetic: bool = False


MERN_ENDPOINT_MANIFEST: list[dict[str, Any]] = [
    {"method": "GET", "path": "/api/opportunities", "auth": "public"},
    {"method": "GET", "path": "/api/opportunities/search", "auth": "public"},
    {"method": "GET", "path": "/api/opportunities/recommended", "auth": "user"},
    {"method": "GET", "path": "/api/opportunities/categories", "auth": "public"},
    {"method": "GET", "path": "/api/opportunities/trending-skills", "auth": "public"},
    {"method": "GET", "path": "/api/opportunities/{opportunity_id}", "auth": "public"},
    {"method": "POST", "path": "/api/resumes/analyze", "auth": "user"},
    {"method": "GET", "path": "/api/resumes/analysis/{analysis_id}", "auth": "user"},
    {"method": "GET", "path": "/api/user/bookmarks", "auth": "user"},
    {"method": "POST", "path": "/api/user/bookmarks", "auth": "user"},
    {"method": "GET", "path": "/api/user/applications", "auth": "user"},
    {"method": "POST", "path": "/api/user/applications", "auth": "user"},
    {"method": "GET", "path": "/api/admin/ingestion-runs", "auth": "admin"},
    {"method": "GET", "path": "/api/admin/data-quality", "auth": "admin"},
    {"method": "GET", "path": "/api/admin/data-sources", "auth": "admin"},
    {"method": "POST", "path": "/api/admin/pipeline/run", "auth": "admin"},
    {"method": "GET", "path": "/api/admin/pipeline/metrics", "auth": "admin"},
]
