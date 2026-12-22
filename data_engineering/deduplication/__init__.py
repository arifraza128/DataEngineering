"""Deduplication package."""

from .exact_matching import canonical_url_key, source_identity_key
from .fingerprint import build_content_fingerprint
from .similarity_matching import DeduplicationEngine, DeduplicationResult, DuplicateRecord

__all__ = [
    "DeduplicationEngine",
    "DeduplicationResult",
    "DuplicateRecord",
    "build_content_fingerprint",
    "canonical_url_key",
    "source_identity_key",
]
