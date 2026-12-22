"""CLI script to generate reproducible synthetic opportunities, resumes, and JDs."""

from __future__ import annotations

import argparse
import json

from data_engineering.synthetic_data.seed_data import seed_all_synthetic_datasets


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Job Master synthetic test datasets.")
    parser.add_argument("--output-dir", default="./data_lake/synthetic", help="Target directory.")
    parser.add_argument("--opportunities", type=int, default=100_000)
    parser.add_argument("--resumes", type=int, default=10_000)
    parser.add_argument("--job-descriptions", type=int, default=10_000)
    parser.add_argument("--pdf-resumes", type=int, default=200)
    parser.add_argument("--docx-resumes", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    summary = seed_all_synthetic_datasets(
        args.output_dir,
        opportunities=args.opportunities,
        resumes=args.resumes,
        job_descriptions=args.job_descriptions,
        pdf_resumes=args.pdf_resumes,
        docx_resumes=args.docx_resumes,
        seed=args.seed,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
