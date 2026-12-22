"""Synthetic link-risk test cases using reserved .invalid domains."""

from __future__ import annotations

from typing import Any


def generate_link_test_cases() -> list[dict[str, Any]]:
    """Return labeled URL test cases for link-risk policy verification."""
    return [
        {
            "url": "https://careers.synthcore.invalid/jobs/backend-engineer-101",
            "expectedCategory": "benign",
            "isSynthetic": True,
        },
        {
            "url": "https://apply-free-money-instant-hire.scam-test.invalid/login/verify-bank",
            "expectedCategory": "high_risk",
            "isSynthetic": True,
        },
        {
            "url": "https://bit-shortener.review-test.invalid/redirect?ref=urgent-fee",
            "expectedCategory": "manual_review",
            "isSynthetic": True,
        },
        {
            "url": "http://127.0.0.1:8080/internal-admin",
            "expectedCategory": "ssrf_blocked",
            "isSynthetic": True,
        },
    ]
