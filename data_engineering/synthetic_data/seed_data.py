"""Convenience orchestration for seeding synthetic datasets locally."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from data_engineering.synthetic_data.job_description_generator import (
    SyntheticJobDescriptionGenerator,
)
from data_engineering.synthetic_data.opportunity_generator import SyntheticOpportunityGenerator
from data_engineering.synthetic_data.resume_generator import SyntheticResumeGenerator


def seed_all_synthetic_datasets(
    output_dir: Path | str,
    *,
    opportunities: int = 100_000,
    resumes: int = 10_000,
    job_descriptions: int = 10_000,
    pdf_resumes: int = 200,
    docx_resumes: int = 200,
    seed: int = 42,
) -> dict[str, Any]:
    """Generate all synthetic datasets into output_dir with deterministic seeds."""
    base = Path(output_dir)
    opp_stats = SyntheticOpportunityGenerator(seed=seed).write_jsonl(
        base / "synthetic_opportunities.jsonl",
        total_records=opportunities,
    )
    jd_stats = SyntheticJobDescriptionGenerator(seed=seed + 100).write_jsonl(
        base / "synthetic_job_descriptions.jsonl",
        total_records=job_descriptions,
    )
    res_stats = SyntheticResumeGenerator(seed=seed + 200).generate_dataset(
        base / "resumes",
        total_records=resumes,
        pdf_count=pdf_resumes,
        docx_count=docx_resumes,
    )
    return {
        "opportunities": opp_stats,
        "jobDescriptions": jd_stats,
        "resumes": res_stats,
    }
