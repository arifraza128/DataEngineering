"""AWS S3 Medallion storage backend with local fallback (Phase 7 & Phase 18)."""

from __future__ import annotations

import gzip
import io
import json
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any


class S3DataLakeStorage:
    """Uploads partitioned gzipped JSONL objects to AWS S3 using boto3 or an injected client."""

    def __init__(
        self,
        bucket_name: str,
        *,
        prefix: str = "",
        region_name: str = "ap-south-1",
        s3_client: Any = None,
    ) -> None:
        self.bucket_name = bucket_name
        self.prefix = prefix.strip("/")
        self.region_name = region_name
        self._client = s3_client

    def _get_client(self) -> Any:
        if self._client is None:
            import boto3  # type: ignore[import-not-found]

            self._client = boto3.client("s3", region_name=self.region_name)
        return self._client

    def _build_key(self, *parts: str) -> str:
        clean = [p.strip("/") for p in parts if p and p.strip("/")]
        if self.prefix:
            clean.insert(0, self.prefix)
        return "/".join(clean)

    def _date_partition(self, dt: datetime | None = None) -> str:
        ts = (dt or datetime.now(UTC)).astimezone(UTC)
        return f"year={ts.year:04d}/month={ts.month:02d}/day={ts.day:02d}"

    def _compress_jsonl(self, records: Iterable[dict[str, Any]]) -> tuple[bytes, int]:
        buf = io.BytesIO()
        count = 0
        with gzip.GzipFile(fileobj=buf, mode="wb") as gz:
            for rec in records:
                line = (json.dumps(rec, default=str) + "\n").encode("utf-8")
                gz.write(line)
                count += 1
        return buf.getvalue(), count

    def write_bronze(
        self,
        category_folder: str,
        source_id: str,
        run_id: str,
        records: Iterable[dict[str, Any]],
        *,
        timestamp: datetime | None = None,
    ) -> tuple[str, int]:
        key = self._build_key(
            "bronze",
            category_folder,
            self._date_partition(timestamp),
            f"{source_id}_{run_id}.jsonl.gz",
        )
        body, count = self._compress_jsonl(records)
        self._get_client().put_object(
            Bucket=self.bucket_name,
            Key=key,
            Body=body,
            ContentType="application/x-ndjson",
            ContentEncoding="gzip",
            ServerSideEncryption="AES256",
        )
        return f"s3://{self.bucket_name}/{key}", count

    def write_silver(
        self,
        stage: str,
        source_id: str,
        run_id: str,
        records: Iterable[dict[str, Any]],
        *,
        timestamp: datetime | None = None,
    ) -> tuple[str, int]:
        key = self._build_key(
            "silver",
            stage,
            self._date_partition(timestamp),
            f"{source_id}_{run_id}.jsonl.gz",
        )
        body, count = self._compress_jsonl(records)
        self._get_client().put_object(
            Bucket=self.bucket_name,
            Key=key,
            Body=body,
            ContentType="application/x-ndjson",
            ContentEncoding="gzip",
            ServerSideEncryption="AES256",
        )
        return f"s3://{self.bucket_name}/{key}", count

    def write_gold(
        self,
        dataset: str,
        run_id: str,
        records: Iterable[dict[str, Any]],
        *,
        timestamp: datetime | None = None,
    ) -> tuple[str, int]:
        key = self._build_key(
            "gold",
            dataset,
            self._date_partition(timestamp),
            f"{run_id}.jsonl.gz",
        )
        body, count = self._compress_jsonl(records)
        self._get_client().put_object(
            Bucket=self.bucket_name,
            Key=key,
            Body=body,
            ContentType="application/x-ndjson",
            ContentEncoding="gzip",
            ServerSideEncryption="AES256",
        )
        return f"s3://{self.bucket_name}/{key}", count
