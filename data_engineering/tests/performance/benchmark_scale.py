"""Reproducible performance benchmark at 10K, 50K, and 100K scales (Phase 21 G & Phase 22)."""

from __future__ import annotations

import json
import os
import platform
import tempfile
import time
from pathlib import Path
from typing import Any

import psutil

from data_engineering.deduplication.similarity_matching import DeduplicationEngine
from data_engineering.synthetic_data.opportunity_generator import SyntheticOpportunityGenerator
from data_engineering.synthetic_data.resume_generator import SyntheticResumeGenerator
from data_engineering.transformation.normalize import transform_opportunity
from data_engineering.validation.validate import validate_batch


def benchmark_opportunity_scale(total_records: int, chunk_size: int = 5_000) -> dict[str, Any]:
    """Measure chunked generation, Silver transform, validation, and deduplication."""
    proc = psutil.Process(os.getpid())
    rss_start = proc.memory_info().rss
    peak_rss = rss_start
    t0 = time.perf_counter()

    gen = SyntheticOpportunityGenerator(seed=42)
    deduper = DeduplicationEngine(enable_similarity=False)  # Levels 1-3 streaming-friendly at 100K scale

    total_transformed = 0
    total_valid = 0
    total_rejected = 0
    total_duplicates = 0

    for chunk in gen.iter_opportunities(total_records=total_records, chunk_size=chunk_size):
        silver = [transform_opportunity(r) for r in chunk]
        total_transformed += len(silver)
        val = validate_batch(silver)
        total_valid += len(val.accepted)
        total_rejected += val.rejected_count
        dedup = deduper.deduplicate(val.accepted)
        total_duplicates += len(dedup.duplicates)
        cur_rss = proc.memory_info().rss
        if cur_rss > peak_rss:
            peak_rss = cur_rss

    elapsed = round(time.perf_counter() - t0, 3)

    return {
        "scale": total_records,
        "chunkSize": chunk_size,
        "elapsedSeconds": elapsed,
        "throughputRecordsPerSec": round(total_records / max(elapsed, 0.001), 1),
        "peakRssMemoryMB": round(peak_rss / (1024 * 1024), 2),
        "transformed": total_transformed,
        "accepted": total_valid,
        "rejected": total_rejected,
        "duplicatesDetectedInChunks": total_duplicates,
    }


def benchmark_resume_generation(pdf_count: int = 200, docx_count: int = 200) -> dict[str, Any]:
    """Verify generating 200+ PDF and 200+ DOCX resumes."""
    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory() as tmp:
        stats = SyntheticResumeGenerator(seed=101).generate_dataset(
            Path(tmp) / "resumes",
            total_records=max(pdf_count, docx_count),
            pdf_count=pdf_count,
            docx_count=docx_count,
        )
    elapsed = round(time.perf_counter() - t0, 3)
    return {
        "elapsedSeconds": elapsed,
        "pdfResumesGenerated": stats["pdfResumesGenerated"],
        "docxResumesGenerated": stats["docxResumesGenerated"],
    }


def main() -> None:
    report = {
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "opportunityBenchmarks": [
            benchmark_opportunity_scale(10_000),
            benchmark_opportunity_scale(50_000),
            benchmark_opportunity_scale(100_000),
        ],
        "resumeDocumentBenchmark": benchmark_resume_generation(200, 200),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
