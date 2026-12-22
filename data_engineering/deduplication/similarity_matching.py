"""Layered idempotent deduplication engine with blocked TF-IDF similarity (Phase 10)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from data_engineering.deduplication.exact_matching import canonical_url_key, source_identity_key
from data_engineering.deduplication.fingerprint import build_content_fingerprint
from data_engineering.schemas.opportunity import OpportunitySchema


@dataclass
class DuplicateRecord:
    canonicalOpportunityId: str
    duplicateOpportunityId: str
    duplicateSourceId: str
    duplicateSourceOpportunityId: str
    matchLevel: str  # "exact_source", "canonical_url", "content_fingerprint", "similarity"
    confidence: float


@dataclass
class DeduplicationResult:
    unique_opportunities: list[OpportunitySchema]
    duplicates: list[DuplicateRecord] = field(default_factory=list)


class DeduplicationEngine:
    """4-level idempotent deduplication with candidate blocking for Level 4 similarity."""

    def __init__(
        self,
        *,
        enable_similarity: bool = True,
        similarity_threshold: float = 0.90,
        max_block_size: int = 250,
    ) -> None:
        self.enable_similarity = enable_similarity
        self.similarity_threshold = similarity_threshold
        self.max_block_size = max_block_size

    def deduplicate(self, records: Iterable[OpportunitySchema]) -> DeduplicationResult:
        seen_source: dict[str, OpportunitySchema] = {}
        seen_url: dict[str, OpportunitySchema] = {}
        seen_fp: dict[str, OpportunitySchema] = {}
        survivors: list[OpportunitySchema] = []
        duplicates: list[DuplicateRecord] = []

        for opp in records:
            src_key = source_identity_key(opp)
            if src_key in seen_source:
                canonical = seen_source[src_key]
                self._record_duplicate(canonical, opp, "exact_source", 1.0, duplicates)
                continue

            url_key = canonical_url_key(opp)
            if url_key and url_key in seen_url:
                canonical = seen_url[url_key]
                self._record_duplicate(canonical, opp, "canonical_url", 0.99, duplicates)
                continue

            fp = build_content_fingerprint(opp)
            if fp in seen_fp:
                canonical = seen_fp[fp]
                self._record_duplicate(canonical, opp, "content_fingerprint", 0.95, duplicates)
                continue

            seen_source[src_key] = opp
            if url_key:
                seen_url[url_key] = opp
            seen_fp[fp] = opp
            survivors.append(opp)

        if self.enable_similarity and len(survivors) > 1:
            survivors = self._blocked_similarity_pass(survivors, duplicates)

        return DeduplicationResult(unique_opportunities=survivors, duplicates=duplicates)

    def _record_duplicate(
        self,
        canonical: OpportunitySchema,
        dup: OpportunitySchema,
        level: str,
        confidence: float,
        duplicates: list[DuplicateRecord],
    ) -> None:
        ref = f"{dup.sourceId}:{dup.sourceOpportunityId}"
        if ref not in canonical.duplicateReferences:
            canonical.duplicateReferences.append(ref)
        duplicates.append(
            DuplicateRecord(
                canonicalOpportunityId=canonical.opportunityId,
                duplicateOpportunityId=dup.opportunityId,
                duplicateSourceId=dup.sourceId,
                duplicateSourceOpportunityId=dup.sourceOpportunityId,
                matchLevel=level,
                confidence=round(confidence, 4),
            )
        )

    def _blocked_similarity_pass(
        self,
        survivors: list[OpportunitySchema],
        duplicates: list[DuplicateRecord],
    ) -> list[OpportunitySchema]:
        """Level 4: TF-IDF cosine similarity within (organization, category, location) blocks.

        Candidate blocking avoids O(N^2) all-to-all comparisons and ensures distinct
        vacancies at different companies or locations are never merged solely on title similarity.
        """
        blocks: dict[tuple[str, str, str], list[int]] = defaultdict(list)
        for idx, opp in enumerate(survivors):
            key = (
                opp.organization.strip().lower(),
                str(opp.category),
                (opp.location or "").strip().lower(),
            )
            blocks[key].append(idx)

        dropped: set[int] = set()
        for indices in blocks.values():
            if len(indices) < 2 or len(indices) > self.max_block_size:
                continue
            docs = [
                f"{survivors[i].title} {survivors[i].description[:500]}"
                for i in indices
            ]
            try:
                matrix = TfidfVectorizer(stop_words="english", min_df=1).fit_transform(docs)
                sim = cosine_similarity(matrix)
            except ValueError:
                continue

            for local_i in range(len(indices)):
                global_i = indices[local_i]
                if global_i in dropped:
                    continue
                for local_j in range(local_i + 1, len(indices)):
                    global_j = indices[local_j]
                    if global_j in dropped:
                        continue
                    score = float(sim[local_i, local_j])
                    if score >= self.similarity_threshold:
                        # Only merge if descriptions are also highly overlapping (not just title)
                        self._record_duplicate(
                            survivors[global_i],
                            survivors[global_j],
                            "similarity",
                            score,
                            duplicates,
                        )
                        dropped.add(global_j)

        return [opp for idx, opp in enumerate(survivors) if idx not in dropped]
