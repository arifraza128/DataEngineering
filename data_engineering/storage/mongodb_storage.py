"""MongoDB operational storage with offline InMemory fallback (Phase 12).

Supports both real PyMongo databases and a lightweight in-memory MongoDB-compatible
implementation so unit/integration/e2e tests run offline without external servers.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from data_engineering.schemas.opportunity import OPPORTUNITY_INDEX_SPECS


@dataclass
class BulkWriteResultShim:
    upserted_count: int = 0
    modified_count: int = 0
    matched_count: int = 0
    inserted_count: int = 0
    write_errors: list[dict[str, Any]] = field(default_factory=list)


class PartialBulkWriteError(Exception):
    """Raised when a bulk write has partial failures while preserving succeeded counts."""

    def __init__(self, details: dict[str, Any]) -> None:
        super().__init__("Partial bulk write failure")
        self.details = details


class InMemoryCollection:
    """Minimal MongoDB-compatible collection for offline tests."""

    def __init__(self, name: str) -> None:
        self.name = name
        self._docs: list[dict[str, Any]] = []
        self.indexes: list[dict[str, Any]] = []
        self.fail_on_opportunity_ids: set[str] = set()

    def create_index(self, keys: list[tuple[str, int]], **kwargs: Any) -> str:
        name = kwargs.get("name") or "_".join(f"{k}_{d}" for k, d in keys)
        self.indexes.append({"keys": keys, "name": name, **kwargs})
        return name

    def _matches(self, doc: dict[str, Any], filt: dict[str, Any]) -> bool:
        for k, v in filt.items():
            if isinstance(v, dict):
                doc_val = doc.get(k)
                if "$in" in v:
                    if isinstance(doc_val, list):
                        if not any(item in v["$in"] for item in doc_val):
                            return False
                    elif doc_val not in v["$in"]:
                        return False
                if "$ne" in v and doc_val == v["$ne"]:
                    return False
                if "$regex" in v:
                    import re

                    flags = re.IGNORECASE if "i" in str(v.get("$options", "")) else 0
                    if not re.search(v["$regex"], str(doc_val or ""), flags):
                        return False
            else:
                doc_val = doc.get(k)
                if isinstance(doc_val, list) and not isinstance(v, list):
                    if v not in doc_val:
                        return False
                elif doc_val != v:
                    return False
        return True

    def find(self, filt: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        f = filt or {}
        return [deepcopy(d) for d in self._docs if self._matches(d, f)]

    def find_one(self, filt: dict[str, Any]) -> dict[str, Any] | None:
        for d in self._docs:
            if self._matches(d, filt):
                return deepcopy(d)
        return None

    def count_documents(self, filt: dict[str, Any] | None = None) -> int:
        return len(self.find(filt))

    def insert_one(self, doc: dict[str, Any]) -> dict[str, Any]:
        self._docs.append(deepcopy(doc))
        return doc

    def insert_many(self, docs: list[dict[str, Any]]) -> int:
        for d in docs:
            self._docs.append(deepcopy(d))
        return len(docs)

    def bulk_write(self, operations: list[Any], ordered: bool = False) -> BulkWriteResultShim:
        upserted = 0
        modified = 0
        matched = 0
        errors: list[dict[str, Any]] = []

        for idx, op in enumerate(operations):
            filt = getattr(op, "_filter", None) or op["filter"]
            update = getattr(op, "_doc", None) or op["update"]
            upsert = getattr(op, "_upsert", True) if hasattr(op, "_upsert") else op.get("upsert", True)

            opp_id = filt.get("opportunityId") or update.get("$set", {}).get("opportunityId")
            if opp_id in self.fail_on_opportunity_ids:
                errors.append({"index": idx, "opportunityId": opp_id, "errmsg": "Simulated write error"})
                if ordered:
                    break
                continue

            existing = None
            for d in self._docs:
                if self._matches(d, filt):
                    existing = d
                    break

            if existing is not None:
                matched += 1
                changed = False
                for k, v in update.get("$set", {}).items():
                    if existing.get(k) != v:
                        existing[k] = deepcopy(v)
                        changed = True
                if changed:
                    modified += 1
            elif upsert:
                new_doc: dict[str, Any] = {}
                new_doc.update(deepcopy(filt))
                new_doc.update(deepcopy(update.get("$setOnInsert", {})))
                new_doc.update(deepcopy(update.get("$set", {})))
                self._docs.append(new_doc)
                upserted += 1

        if errors:
            raise PartialBulkWriteError(
                {
                    "nUpserted": upserted,
                    "nModified": modified,
                    "nMatched": matched,
                    "writeErrors": errors,
                }
            )
        return BulkWriteResultShim(upserted_count=upserted, modified_count=modified, matched_count=matched)


class InMemoryMongoDatabase:
    """In-memory MongoDB database shim supporting standard collection access."""

    def __init__(self, name: str = "job_master_test") -> None:
        self.name = name
        self._collections: dict[str, InMemoryCollection] = {}

    def __getitem__(self, name: str) -> InMemoryCollection:
        if name not in self._collections:
            self._collections[name] = InMemoryCollection(name)
        return self._collections[name]

    def list_collection_names(self) -> list[str]:
        return list(self._collections.keys())


class MongoOpportunityStore:
    """Operational MongoDB repository with index creation and synthetic-data isolation."""

    COLLECTIONS = (
        "opportunities",
        "ingestion_runs",
        "data_sources",
        "opportunity_rejections",
        "duplicate_records",
        "link_risk_assessments",
        "pipeline_metrics",
    )

    def __init__(self, database: Any | None = None) -> None:
        self.db = database if database is not None else InMemoryMongoDatabase()
        self.ensure_indexes()

    def ensure_indexes(self) -> None:
        coll = self.db["opportunities"]
        for spec in OPPORTUNITY_INDEX_SPECS:
            kwargs = {k: v for k, v in spec.items() if k != "keys"}
            coll.create_index(spec["keys"], **kwargs)

    def query_public_opportunities(
        self,
        *,
        category: str | None = None,
        location: str | None = None,
        work_mode: str | None = None,
        skill: str | None = None,
        query_text: str | None = None,
        include_synthetic: bool = False,
        data_environment: str = "production",
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """Query opportunities; strictly excludes synthetic records from production queries."""
        filt: dict[str, Any] = {
            "status": "active",
            "linkRiskStatus": {"$ne": "potentially_risky"},
        }
        if not include_synthetic:
            filt["isSynthetic"] = False
            filt["dataEnvironment"] = data_environment
        if category:
            filt["category"] = category
        if work_mode:
            filt["workMode"] = work_mode
        if location:
            filt["location"] = {"$regex": location, "$options": "i"}
        if skill:
            filt["requiredSkills"] = skill
        if query_text:
            filt["title"] = {"$regex": query_text, "$options": "i"}

        cursor = self.db["opportunities"].find(filt)
        docs = list(cursor) if not isinstance(cursor, list) else cursor
        return docs[:limit]
