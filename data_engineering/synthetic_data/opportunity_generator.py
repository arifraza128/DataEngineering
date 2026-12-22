"""Large-scale reproducible synthetic opportunity generator (Phase 4).

Default target: 100,000 records distributed across all 7 opportunity categories
with configurable quality variation (70% complete, 15% missing optional,
10% duplicate-characteristic, 5% intentionally invalid) and strict .invalid
isolation.
"""

from __future__ import annotations

import json
import random
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from data_engineering.synthetic_data.taxonomies import (
    DOMAINS,
    EDUCATION_LEVELS,
    EXPERIENCE_LEVELS,
    LOCATIONS,
    SYNTHETIC_ORGANIZATIONS,
)

# Exact 100,000-opportunity target distribution from Specification Section 9
DEFAULT_CATEGORY_WEIGHTS: dict[str, int] = {
    "full_time_job": 28_000,
    "part_time_job": 7_000,  # Full-time + part-time = 35,000
    "internship": 20_000,
    "hackathon": 10_000,
    "competition": 8_000,
    "technical_event": 8_000,
    "workshop": 7_000,
    "certification": 12_000,
}


@dataclass
class QualityMix:
    """Configurable fixture quality ratios summing to 1.0."""

    complete: float = 0.70
    missing_optional: float = 0.15
    duplicate_like: float = 0.10
    invalid: float = 0.05


class SyntheticOpportunityGenerator:
    """Chunked, deterministic synthetic opportunity generator."""

    def __init__(
        self,
        seed: int = 42,
        quality_mix: QualityMix | None = None,
        category_weights: dict[str, int] | None = None,
    ) -> None:
        self.seed = seed
        self.quality_mix = quality_mix or QualityMix()
        self.category_weights = category_weights or dict(DEFAULT_CATEGORY_WEIGHTS)
        self._domain_keys = list(DOMAINS.keys())

    def _category_counts(self, total: int) -> list[tuple[str, int]]:
        weight_sum = sum(self.category_weights.values())
        counts: list[tuple[str, int]] = []
        allocated = 0
        items = list(self.category_weights.items())
        for idx, (cat, w) in enumerate(items):
            if idx == len(items) - 1:
                c = max(0, total - allocated)
            else:
                c = round(total * (w / weight_sum))
                allocated += c
            counts.append((cat, c))
        return counts

    def _pick_fixture_group(self, rng: random.Random) -> str:
        r = rng.random()
        t1 = self.quality_mix.complete
        t2 = t1 + self.quality_mix.missing_optional
        t3 = t2 + self.quality_mix.duplicate_like
        if r < t1:
            return "complete"
        if r < t2:
            return "missing_optional"
        if r < t3:
            return "duplicate_characteristic"
        return "intentionally_invalid"

    def _build_title(self, category: str, base_title: str, rng: random.Random) -> str:
        if category == "internship":
            return f"{base_title} Intern"
        if category == "hackathon":
            return f"SynthHack {rng.randint(2025, 2027)}: {base_title} Challenge"
        if category == "competition":
            return f"Global CodeSprint: {base_title} Competition"
        if category == "technical_event":
            return f"TechSummit Live: {base_title} Forum"
        if category == "workshop":
            return f"Hands-On Workshop: Practical {base_title}"
        if category == "certification":
            return f"Professional Certification in {base_title}"
        if category == "part_time_job":
            return f"Part-Time {base_title}"
        return base_title

    def _employment_for_category(self, category: str) -> str:
        return {
            "full_time_job": "full_time",
            "part_time_job": "part_time",
            "internship": "internship",
            "hackathon": "event_based",
            "competition": "event_based",
            "technical_event": "event_based",
            "workshop": "event_based",
            "certification": "self_paced",
        }.get(category, "unspecified")

    def iter_opportunities(
        self,
        total_records: int = 100_000,
        chunk_size: int = 2_000,
    ) -> Iterator[list[dict[str, Any]]]:
        """Yield chunks of synthetic opportunity dicts without holding all records in RAM."""
        rng = random.Random(self.seed)
        base_time = datetime.now(UTC).replace(hour=12, minute=0, second=0, microsecond=0)
        recent_complete: list[dict[str, Any]] = []
        global_idx = 0
        chunk: list[dict[str, Any]] = []

        for category, cat_count in self._category_counts(total_records):
            for _ in range(cat_count):
                global_idx += 1
                fixture_group = self._pick_fixture_group(rng)

                if fixture_group == "duplicate_characteristic" and recent_complete:
                    orig = rng.choice(recent_complete)
                    dup = dict(orig)
                    dup["sourceOpportunityId"] = f"syn_dup_{global_idx:07d}"
                    dup["applicationUrl"] = (
                        f"{orig['applicationUrl']}?utm_source=partner&utm_campaign=batch_{global_idx % 10}"
                    )
                    dup["_fixtureGroup"] = "duplicate_characteristic"
                    dup["_duplicateOf"] = orig["sourceOpportunityId"]
                    record = dup
                else:
                    domain_key = rng.choice(self._domain_keys)
                    domain = DOMAINS[domain_key]
                    base_title = rng.choice(domain["titles"])
                    title = self._build_title(category, base_title, rng)
                    org = rng.choice(SYNTHETIC_ORGANIZATIONS)
                    loc, country, currency = rng.choice(LOCATIONS)
                    work_mode = (
                        "remote"
                        if "Remote" in loc
                        else rng.choice(["onsite", "hybrid", "remote"])
                    )
                    skills_pool = domain["skills"]
                    req_skills = rng.sample(skills_pool, k=min(4, len(skills_pool)))
                    remaining = [s for s in skills_pool if s not in req_skills]
                    pref_skills = rng.sample(remaining, k=min(2, len(remaining))) if remaining else []

                    posted_at = base_time - timedelta(days=rng.randint(0, 60))
                    deadline = posted_at + timedelta(days=rng.randint(15, 90))
                    src_opp_id = f"syn_{category}_{global_idx:07d}"
                    app_url = f"https://jobs.synthetic.invalid/{category}/{src_opp_id}"

                    salary: dict[str, Any] | None = None
                    if category in {"full_time_job", "part_time_job", "internship"}:
                        low = rng.randint(4, 25) * 100_000 if currency == "INR" else rng.randint(50, 140) * 1_000
                        salary = {"min": low, "max": int(low * 1.35)}

                    description = (
                        f"{org} invites applications for {title} ({domain_key.replace('_', ' ')}). "
                        f"Key skills include {', '.join(req_skills)}. "
                        f"Work mode: {work_mode}. Location: {loc}. "
                        f"Synthetic test listing generated for Job Master pipeline verification."
                    )

                    record = {
                        "sourceOpportunityId": src_opp_id,
                        "sourceId": "synthetic_generator",
                        "sourceName": "synthetic_generator",
                        "sourceCategory": category,
                        "title": title,
                        "organization": org,
                        "description": description,
                        "category": category,
                        "subCategory": domain_key,
                        "location": loc,
                        "country": country,
                        "workMode": work_mode,
                        "employmentType": self._employment_for_category(category),
                        "requiredSkills": req_skills,
                        "preferredSkills": pref_skills,
                        "eligibility": rng.choice(EDUCATION_LEVELS),
                        "experienceLevel": "student" if category == "internship" else rng.choice(EXPERIENCE_LEVELS),
                        "education": rng.choice(EDUCATION_LEVELS),
                        "salary": salary,
                        "currency": currency if salary else None,
                        "applicationDeadline": deadline.isoformat(),
                        "postedAt": posted_at.isoformat(),
                        "applicationUrl": app_url,
                        "sourceUrl": f"https://feed.synthetic.invalid/{category}",
                        "status": "active",
                        "isSynthetic": True,
                        "dataEnvironment": "test",
                        "_fixtureGroup": fixture_group,
                    }

                    if fixture_group == "missing_optional":
                        record["salary"] = None
                        record["currency"] = None
                        record["preferredSkills"] = []
                        record["eligibility"] = None
                        record["education"] = None
                    elif fixture_group == "intentionally_invalid":
                        defect = rng.choice(["missing_title", "bad_url", "short_desc", "missing_org"])
                        if defect == "missing_title":
                            record["title"] = ""
                        elif defect == "bad_url":
                            record["applicationUrl"] = "not-a-valid-url"
                        elif defect == "short_desc":
                            record["description"] = "N/A"
                        else:
                            record["organization"] = ""
                        record["_invalidReason"] = defect
                    else:
                        if len(recent_complete) < 500:
                            recent_complete.append(record)
                        else:
                            recent_complete[rng.randrange(500)] = record

                chunk.append(record)
                if len(chunk) >= chunk_size:
                    yield chunk
                    chunk = []

        if chunk:
            yield chunk

    def write_jsonl(
        self,
        output_path: Path | str,
        total_records: int = 100_000,
        chunk_size: int = 5_000,
    ) -> dict[str, Any]:
        """Stream synthetic opportunities to a JSONL file and return generation stats."""
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        category_counts: dict[str, int] = {}
        fixture_counts: dict[str, int] = {}
        written = 0

        with path.open("w", encoding="utf-8") as handle:
            for batch in self.iter_opportunities(total_records=total_records, chunk_size=chunk_size):
                lines = []
                for rec in batch:
                    written += 1
                    cat = rec["category"]
                    fg = rec["_fixtureGroup"]
                    category_counts[cat] = category_counts.get(cat, 0) + 1
                    fixture_counts[fg] = fixture_counts.get(fg, 0) + 1
                    lines.append(json.dumps(rec))
                handle.write("\n".join(lines) + "\n")

        return {
            "outputPath": str(path),
            "seed": self.seed,
            "totalGenerated": written,
            "categoryDistribution": category_counts,
            "fixtureDistribution": fixture_counts,
        }
