"""Explainable Opportunity Recommendation System (Phase 15).

Computes a transparent, explainable match score distinct from ATS and link-risk
scores using required/preferred skill overlap, location/work-mode preference,
experience suitability, education eligibility, and active deadline availability.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable

from data_engineering.transformation.skill_normalization import normalize_skill_list


@dataclass
class CandidateProfile:
    candidateId: str
    skills: list[str] = field(default_factory=list)
    yearsOfExperience: int = 0
    education: str | None = None
    careerInterests: list[str] = field(default_factory=list)
    preferredLocations: list[str] = field(default_factory=list)
    preferredWorkModes: list[str] = field(default_factory=list)


@dataclass
class RecommendationItem:
    opportunityId: str
    title: str
    organization: str
    category: str
    matchScore: float  # 0-100; distinct from ATS and link-risk scores
    matchedSkills: list[str]
    missingSkills: list[str]
    explanation: str
    factorBreakdown: dict[str, float]


EXPERIENCE_MIN_YEARS = {
    "student": 0,
    "entry": 0,
    "mid": 2,
    "senior": 5,
    "lead": 7,
}


def recommend_opportunities(
    profile: CandidateProfile,
    opportunities: Iterable[dict[str, Any]],
    *,
    top_k: int = 10,
    production_only: bool = True,
    now: datetime | None = None,
) -> list[RecommendationItem]:
    """Rank opportunities for a candidate with transparent per-factor explanations."""
    ts = now or datetime.now(timezone.utc)
    cand_skills_list, _ = normalize_skill_list(profile.skills)
    cand_skills = {s.lower(): s for s in cand_skills_list}
    pref_locs = {loc.lower() for loc in profile.preferredLocations}
    pref_modes = {m.lower() for m in profile.preferredWorkModes}
    interests = {i.lower() for i in profile.careerInterests}

    scored: list[RecommendationItem] = []

    for opp in opportunities:
        if production_only and (opp.get("isSynthetic") or opp.get("dataEnvironment") == "test"):
            continue
        if opp.get("status") in {"quarantined", "closed", "expired"}:
            continue
        if opp.get("linkRiskStatus") in {"potentially_risky", "manual_review"}:
            continue

        req_norm, _ = normalize_skill_list(opp.get("requiredSkills") or [])
        pref_norm, _ = normalize_skill_list(opp.get("preferredSkills") or [])
        req_map = {s.lower(): s for s in req_norm}
        pref_map = {s.lower(): s for s in pref_norm}

        matched_req = [orig for k, orig in req_map.items() if k in cand_skills]
        missing_req = [orig for k, orig in req_map.items() if k not in cand_skills]
        matched_pref = [orig for k, orig in pref_map.items() if k in cand_skills]

        req_score = (len(matched_req) / len(req_map) * 45.0) if req_map else 22.5
        pref_score = (len(matched_pref) / len(pref_map) * 15.0) if pref_map else 7.5

        # Experience suitability (15 pts)
        exp_level = str(opp.get("experienceLevel") or "").lower()
        min_years = EXPERIENCE_MIN_YEARS.get(exp_level)
        if min_years is None:
            exp_score = 10.0
        elif profile.yearsOfExperience >= min_years:
            exp_score = 15.0
        else:
            exp_score = max(3.0, 15.0 - (min_years - profile.yearsOfExperience) * 4.0)

        # Location & work mode preference (15 pts)
        opp_loc = str(opp.get("location") or "").lower()
        opp_mode = str(opp.get("workMode") or "").lower()
        loc_match = bool(pref_locs) and any(pl in opp_loc or opp_loc in pl for pl in pref_locs)
        mode_match = bool(pref_modes) and opp_mode in pref_modes
        loc_mode_score = (7.5 if loc_match else 0.0) + (7.5 if mode_match else 0.0)
        if not pref_locs and not pref_modes:
            loc_mode_score = 7.5

        # Career interest & deadline availability (10 pts)
        sub_cat = str(opp.get("subCategory") or "").lower()
        interest_score = 5.0 if (interests and sub_cat in interests) else 2.0
        deadline = opp.get("applicationDeadline")
        deadline_score = 5.0
        if isinstance(deadline, datetime) and deadline < ts:
            deadline_score = 0.0
        elif isinstance(deadline, str) and deadline:
            try:
                dt = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
                if dt < ts:
                    deadline_score = 0.0
            except ValueError:
                pass

        total = round(min(100.0, req_score + pref_score + exp_score + loc_mode_score + interest_score + deadline_score), 2)

        reasons: list[str] = []
        if matched_req:
            reasons.append(f"Matches {len(matched_req)}/{len(req_map)} required skills ({', '.join(matched_req[:4])})")
        if missing_req:
            reasons.append(f"Missing {len(missing_req)} required skills ({', '.join(missing_req[:3])})")
        if loc_match or mode_match:
            reasons.append("Matches your location/work-mode preferences")
        if not reasons:
            reasons.append("General domain alignment")

        scored.append(
            RecommendationItem(
                opportunityId=str(opp.get("opportunityId", "")),
                title=str(opp.get("title", "")),
                organization=str(opp.get("organization", "")),
                category=str(opp.get("category", "")),
                matchScore=total,
                matchedSkills=sorted(set(matched_req + matched_pref)),
                missingSkills=missing_req,
                explanation="; ".join(reasons) + ".",
                factorBreakdown={
                    "requiredSkills": round(req_score, 2),
                    "preferredSkills": round(pref_score, 2),
                    "experience": round(exp_score, 2),
                    "locationAndWorkMode": round(loc_mode_score, 2),
                    "interestAndDeadline": round(interest_score + deadline_score, 2),
                },
            )
        )

    scored.sort(key=lambda item: (-item.matchScore, item.opportunityId))
    return scored[:top_k]
