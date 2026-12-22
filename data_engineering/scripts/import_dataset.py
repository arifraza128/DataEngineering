"""Phase 3: Authorized Real Dataset Importer, Schema Inspector & Profiler.

Inspects actual CSV/JSON/JSONL files without assuming columns exist, records
license & attribution provenance, profiles missing fields, and optionally
streams records through the Job Master Medallion pipeline.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from data_engineering.sources.csv.connector import CsvJsonConnector


DATASET_LICENSE_NOTES: dict[str, dict[str, Any]] = {
    "huggingface_25k_jobs": {
        "license": "CC BY-NC-SA 4.0",
        "commercial_production_allowed": False,
        "attribution_required": True,
        "note": "Non-commercial/share-alike restrictions apply; keep out of commercial production.",
    },
    "kaggle_fake_jobs": {
        "license": "Kaggle Competition Terms",
        "commercial_production_allowed": False,
        "attribution_required": True,
        "note": "Job-description fraud research only; not a replacement for URL scam classifier.",
    },
    "onet_31": {
        "license": "CC BY 4.0",
        "commercial_production_allowed": True,
        "attribution_required": True,
        "note": "Provide O*NET Center attribution.",
    },
    "esco": {
        "license": "EU ESCO Reuse Terms",
        "commercial_production_allowed": True,
        "attribution_required": True,
        "note": "Verify current ESCO release and attribution notice.",
    },
}


def inspect_dataset_file(file_path: Path | str, sample_size: int = 5000) -> dict[str, Any]:
    """Inspect actual columns, row counts, and missing-value statistics."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Dataset file not found: {path}")

    columns: Counter[str] = Counter()
    non_empty: Counter[str] = Counter()
    total_rows = 0
    errors: list[str] = []

    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                total_rows += 1
                if total_rows <= sample_size:
                    for k, v in row.items():
                        if k is None:
                            continue
                        columns[k] += 1
                        if v is not None and str(v).strip() != "":
                            non_empty[k] += 1
    elif suffix == ".jsonl":
        with path.open("r", encoding="utf-8") as handle:
            for idx, line in enumerate(handle, start=1):
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    row = json.loads(stripped)
                except json.JSONDecodeError as exc:
                    errors.append(f"Line {idx}: {exc}")
                    continue
                total_rows += 1
                if total_rows <= sample_size and isinstance(row, dict):
                    for k, v in row.items():
                        columns[k] += 1
                        if v not in (None, "", []):
                            non_empty[k] += 1
    elif suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        rows = data if isinstance(data, list) else data.get("records", [data])
        for row in rows:
            total_rows += 1
            if total_rows <= sample_size and isinstance(row, dict):
                for k, v in row.items():
                    columns[k] += 1
                    if v not in (None, "", []):
                        non_empty[k] += 1
    else:
        raise ValueError(f"Unsupported format: {suffix}")

    profiled = min(total_rows, sample_size)
    missing_stats = {
        col: {
            "present": non_empty[col],
            "missing": max(0, profiled - non_empty[col]),
            "fill_rate": round(non_empty[col] / profiled, 4) if profiled else 0.0,
        }
        for col in sorted(columns.keys())
    }
    return {
        "file": str(path),
        "inspectedAt": datetime.now(timezone.utc).isoformat(),
        "totalRows": total_rows,
        "profiledRows": profiled,
        "columns": sorted(columns.keys()),
        "fieldStats": missing_stats,
        "parseErrors": errors[:50],
    }


def import_authorized_dataset(
    file_path: Path | str,
    *,
    dataset_key: str = "custom_authorized",
    license_name: str = "verify-before-production",
    source_id: str = "csv_import",
    field_mapping: dict[str, str] | None = None,
    limit: int | None = None,
    target_environment: str = "test",
) -> dict[str, Any]:
    """Inspect, enforce license guardrails, and extract canonical records from a dataset file."""
    license_meta = DATASET_LICENSE_NOTES.get(
        dataset_key,
        {
            "license": license_name,
            "commercial_production_allowed": target_environment != "production",
            "attribution_required": True,
            "note": "Custom dataset import.",
        },
    )
    if target_environment == "production" and not license_meta["commercial_production_allowed"]:
        raise PermissionError(
            f"Dataset '{dataset_key}' ({license_meta['license']}) is not cleared for production use."
        )

    profile = inspect_dataset_file(file_path)
    connector = CsvJsonConnector(
        file_path,
        source_id=source_id,
        source_name=f"Dataset Import ({dataset_key})",
        field_mapping=field_mapping,
        is_synthetic=False,
        data_environment=target_environment,
    )
    envelopes = list(connector.fetch_records(limit=limit))
    mapped = [connector.map_to_canonical_dict(env) for env in envelopes]

    return {
        "datasetKey": dataset_key,
        "provenance": {
            "sourceFile": str(file_path),
            "importedAt": datetime.now(timezone.utc).isoformat(),
            "license": license_meta["license"],
            "attributionRequired": license_meta["attribution_required"],
            "note": license_meta["note"],
        },
        "profile": profile,
        "recordsImported": len(mapped),
        "sampleRecord": mapped[0] if mapped else None,
        "records": mapped,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect and import an authorized dataset.")
    parser.add_argument("--file", required=True, help="Path to CSV, JSON, or JSONL dataset.")
    parser.add_argument("--dataset-key", default="custom_authorized")
    parser.add_argument("--license", default="verify-before-production")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--env", default="test", choices=["test", "staging", "production"])
    parser.add_argument("--report-out", default=None, help="Optional JSON summary output path.")
    args = parser.parse_args()

    result = import_authorized_dataset(
        args.file,
        dataset_key=args.dataset_key,
        license_name=args.license,
        limit=args.limit,
        target_environment=args.env,
    )
    summary = {k: v for k, v in result.items() if k != "records"}
    if args.report_out:
        out_path = Path(args.report_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    print(json.dumps(summary, indent=2, default=str))


if __name__ == "__main__":
    main()
