"""Configurable risk policy governing opportunity publication (Phase 11)."""

from __future__ import annotations

from dataclasses import dataclass

from data_engineering.fraud_detection.link_detector_client import LinkPredictionResult
from data_engineering.schemas.opportunity import (
    LinkRiskStatus,
    OpportunitySchema,
    OpportunityStatus,
)


@dataclass
class RiskPolicyConfig:
    risky_threshold: float = 0.70
    review_threshold: float = 0.40
    allow_publish_unverified: bool = False


@dataclass
class RiskDecision:
    link_risk_status: LinkRiskStatus
    eligible_for_publication: bool
    quarantine_required: bool
    reason: str


class LinkRiskPolicy:
    """Applies configurable thresholds; never auto-publishes suspicious opportunities."""

    def __init__(self, config: RiskPolicyConfig | None = None) -> None:
        self.config = config or RiskPolicyConfig()

    def evaluate(self, prediction: LinkPredictionResult | None) -> RiskDecision:
        if prediction is None or not prediction.available or prediction.risk_score is None:
            return RiskDecision(
                link_risk_status=LinkRiskStatus.UNVERIFIED,
                eligible_for_publication=self.config.allow_publish_unverified,
                quarantine_required=not self.config.allow_publish_unverified,
                reason=prediction.error if prediction and prediction.error else "detector_unavailable",
            )

        if prediction.ssrf_blocked or prediction.risk_score >= self.config.risky_threshold:
            return RiskDecision(
                link_risk_status=LinkRiskStatus.POTENTIALLY_RISKY,
                eligible_for_publication=False,
                quarantine_required=True,
                reason=prediction.error or "risk_score_exceeds_threshold",
            )

        if prediction.risk_score >= self.config.review_threshold:
            return RiskDecision(
                link_risk_status=LinkRiskStatus.MANUAL_REVIEW,
                eligible_for_publication=False,
                quarantine_required=True,
                reason="risk_score_requires_manual_review",
            )

        return RiskDecision(
            link_risk_status=LinkRiskStatus.NO_RISK_DETECTED,
            eligible_for_publication=True,
            quarantine_required=False,
            reason="below_risk_threshold",
        )

    def apply_to_opportunity(
        self,
        opp: OpportunitySchema,
        prediction: LinkPredictionResult | None,
    ) -> RiskDecision:
        """Annotate opportunity with risk assessment and quarantine if ineligible."""
        decision = self.evaluate(prediction)
        opp.linkRiskStatus = decision.link_risk_status.value
        if prediction is not None:
            opp.linkRiskScore = prediction.risk_score
            opp.lastVerifiedAt = prediction.predicted_at
            opp.linkModelVersion = prediction.model_version
        if decision.quarantine_required:
            opp.status = OpportunityStatus.QUARANTINED.value
        return decision
