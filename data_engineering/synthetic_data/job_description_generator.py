"""Synthetic job descriptions generator paired with candidate scenarios (Phase 5)."""

from __future__ import annotations

import json
import random
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from data_engineering.synthetic_data.taxonomies import (
    DOMAINS,
    EDUCATION_LEVELS,
    EXPERIENCE_LEVELS,
    LOCATIONS,
    SYNTHETIC_ORGANIZATIONS,
)


class SyntheticJobDescriptionGenerator:
    """Generates 10,000+ synthetic job descriptions linked to candidate scenarios."""

    def __init__(self, seed: int = 202) -> None:
        self.seed = seed
        self._domain_keys = list(DOMAINS.keys())

    def iter_job_descriptions(self, total_records: int = 10_000) -> Iterator[dict[str, Any]]:
        rng = random.Random(self.seed)
        for idx in range(1, total_records + 1):
            domain_key = self._domain_keys[(idx - 1) % len(self._domain_keys)]
            domain = DOMAINS[domain_key]
            title = rng.choice(domain["titles"])
            org = rng.choice(SYNTHETIC_ORGANIZATIONS)
            loc, country, _ = rng.choice(LOCATIONS)
            req_skills = rng.sample(domain["skills"], k=min(5, len(domain["skills"])))
            rem = [s for s in domain["skills"] if s not in req_skills]
            pref_skills = rng.sample(rem, k=min(3, len(rem))) if rem else []

            yield {
                "jobDescriptionId": f"syn_jd_{idx:06d}",
                "title": title,
                "organization": org,
                "domain": domain_key,
                "location": loc,
                "country": country,
                "experienceLevel": rng.choice(EXPERIENCE_LEVELS),
                "education": rng.choice(EDUCATION_LEVELS),
                "requiredSkills": req_skills,
                "preferredSkills": pref_skills,
                "description": (
                    f"{org} is seeking a {title} to join our {domain_key.replace('_', ' ')} group. "
                    f"Required skills: {', '.join(req_skills)}. "
                    f"Preferred skills: {', '.join(pref_skills)}. "
                    f"Synthetic job description for ATS and recommendation testing."
                ),
                "applicationUrl": f"https://jobs.synthetic.invalid/jd/syn_jd_{idx:06d}",
                "isSynthetic": True,
                "dataEnvironment": "test",
            }

    def write_jsonl(self, output_path: Path | str, total_records: int = 10_000) -> dict[str, Any]:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        count = 0
        with path.open("w", encoding="utf-8") as handle:
            for jd in self.iter_job_descriptions(total_records=total_records):
                handle.write(json.dumps(jd) + "\n")
                count += 1
        return {"outputPath": str(path), "totalJobDescriptions": count, "seed": self.seed}
