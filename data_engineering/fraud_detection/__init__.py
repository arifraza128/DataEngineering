"""Fraud detection & risk policy package."""

from .link_detector_client import (
    JobLinkDetectorClient,
    LinkPredictionResult,
    validate_url_ssrf_safe,
)
from .risk_policy import LinkRiskPolicy, RiskDecision, RiskPolicyConfig

__all__ = [
    "JobLinkDetectorClient",
    "LinkPredictionResult",
    "LinkRiskPolicy",
    "RiskDecision",
    "RiskPolicyConfig",
    "validate_url_ssrf_safe",
]
