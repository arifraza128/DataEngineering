"""AI/ML Integration adapters package."""

from .ats_adapter import (
    ATSAnalysisResult,
    ATSServiceAdapter,
    extract_text_from_resume_bytes,
    validate_resume_upload,
)
from .recommendation_engine import CandidateProfile, RecommendationItem, recommend_opportunities

__all__ = [
    "ATSAnalysisResult",
    "ATSServiceAdapter",
    "CandidateProfile",
    "RecommendationItem",
    "extract_text_from_resume_bytes",
    "recommend_opportunities",
    "validate_resume_upload",
]
