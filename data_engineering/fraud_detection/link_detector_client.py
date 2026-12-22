"""Pluggable client for the existing Job Link Scam Detector ML model (Phase 11).

Supports:
  - mode='http': calls existing internal ML inference HTTP API with timeout
  - mode='python': calls an injected local Python model callable (preserves existing model)
  - mode='mock': deterministic offline test adapter (for unit/integration tests)

Security guarantees:
  - NEVER fetches arbitrary application URLs from the server (SSRF protection).
  - Blocks loopback, private, link-local, and non-HTTP(S) URLs before scoring.
  - Marks records 'unverified' if the model fails or is unavailable (never silently safe).
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable
from urllib.parse import urlparse

import httpx


BLOCKED_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1", "metadata.google.internal"}
SUSPICIOUS_URL_TOKENS = (
    "free-money",
    "instant-hire",
    "verify-bank",
    "scam-test",
    "pay-to-apply",
    "wire-transfer",
    "urgent-fee",
)


@dataclass
class LinkPredictionResult:
    url: str
    risk_score: float | None  # 0.0 (low risk) to 1.0 (high risk); None if unavailable
    model_version: str
    predicted_at: datetime
    available: bool = True
    ssrf_blocked: bool = False
    error: str | None = None


def validate_url_ssrf_safe(url: str) -> tuple[bool, str | None]:
    """Validate URL syntax and reject loopback/private/link-local SSRF targets."""
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() not in {"http", "https"}:
        return False, f"Disallowed URL scheme: {parsed.scheme}"
    host = (parsed.hostname or "").lower()
    if not host:
        return False, "Missing hostname"
    if host in BLOCKED_HOSTS or host.endswith(".local") or host.endswith(".internal"):
        return False, f"Blocked internal/loopback host: {host}"
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False, f"Blocked non-public IP address: {host}"
    except ValueError:
        pass
    return True, None


class JobLinkDetectorClient:
    """Reusable integration interface for the existing Job Link Scam Detector."""

    def __init__(
        self,
        *,
        mode: str = "mock",
        endpoint_url: str = "http://localhost:8001/predict",
        timeout_seconds: float = 5.0,
        python_predictor: Callable[[str], dict[str, Any]] | None = None,
        http_post: Callable[..., Any] | None = None,
    ) -> None:
        self.mode = mode
        self.endpoint_url = endpoint_url
        self.timeout_seconds = timeout_seconds
        self._python_predictor = python_predictor
        self._http_post = http_post
        self._cache: dict[str, LinkPredictionResult] = {}

    def predict(self, url: str) -> LinkPredictionResult:
        """Evaluate URL risk using the configured detector without fetching the URL itself."""
        now = datetime.now(timezone.utc)
        is_safe, reason = validate_url_ssrf_safe(url)
        if not is_safe:
            return LinkPredictionResult(
                url=url,
                risk_score=1.0,
                model_version="ssrf-guard-v1",
                predicted_at=now,
                available=True,
                ssrf_blocked=True,
                error=reason,
            )

        if url in self._cache:
            return self._cache[url]

        try:
            if self.mode == "python":
                if self._python_predictor is None:
                    raise RuntimeError("Python predictor callable is not configured.")
                raw = self._python_predictor(url)
                res = LinkPredictionResult(
                    url=url,
                    risk_score=float(raw["risk_score"]),
                    model_version=str(raw.get("model_version", "existing-python-model")),
                    predicted_at=now,
                    available=True,
                )
            elif self.mode == "http":
                post_fn = self._http_post or httpx.post
                resp = post_fn(
                    self.endpoint_url,
                    json={"url": url},
                    timeout=self.timeout_seconds,
                )
                resp.raise_for_status()
                raw = resp.json()
                res = LinkPredictionResult(
                    url=url,
                    risk_score=float(raw.get("risk_score", raw.get("probability", 0.5))),
                    model_version=str(raw.get("model_version", "http-model")),
                    predicted_at=now,
                    available=True,
                )
            else:
                # Deterministic offline mock adapter for tests
                lower = url.lower()
                if any(tok in lower for tok in SUSPICIOUS_URL_TOKENS):
                    score = 0.88 if "scam" in lower or "verify-bank" in lower or "free-money" in lower else 0.55
                elif "review-test" in lower:
                    score = 0.55
                else:
                    score = 0.08
                res = LinkPredictionResult(
                    url=url,
                    risk_score=score,
                    model_version="mock-link-detector-v1",
                    predicted_at=now,
                    available=True,
                )
            self._cache[url] = res
            return res
        except Exception as exc:  # noqa: BLE001
            return LinkPredictionResult(
                url=url,
                risk_score=None,
                model_version="unavailable",
                predicted_at=now,
                available=False,
                error=f"{type(exc).__name__}: {exc}",
            )
