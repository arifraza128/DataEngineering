"""Text, HTML, URL, and control-character cleaning utilities (Phase 8)."""

from __future__ import annotations

import html
import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from bs4 import BeautifulSoup

CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
MULTI_SPACE_RE = re.compile(r"[ \t]+")
MULTI_NEWLINE_RE = re.compile(r"\n{3,}")

# Only strip known marketing/tracking parameters; preserve meaningful job IDs & query params
TRACKING_QUERY_PARAMS: frozenset[str] = frozenset(
    {
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_term",
        "utm_content",
        "fbclid",
        "gclid",
        "mc_cid",
        "mc_eid",
        "ref",
        "gh_src",
    }
)


def strip_control_chars(text: str | None) -> str:
    if not text:
        return ""
    return CONTROL_CHAR_RE.sub("", text)


def clean_html_description(raw: str | None) -> str:
    """Remove HTML tags safely while preserving readable text and line breaks."""
    if not raw:
        return ""
    text = strip_control_chars(str(raw))
    if "<" in text and ">" in text:
        soup = BeautifulSoup(text, "html.parser")
        for tag in soup(["script", "style"]):
            tag.decompose()
        text = soup.get_text(separator="\n")
    text = html.unescape(text)
    lines = [MULTI_SPACE_RE.sub(" ", ln).strip() for ln in text.splitlines()]
    joined = "\n".join(ln for ln in lines if ln)
    return MULTI_NEWLINE_RE.sub("\n\n", joined).strip()


def clean_text_field(raw: str | None) -> str:
    """Clean short single-line text fields like title, organization, or location."""
    if not raw:
        return ""
    text = html.unescape(strip_control_chars(str(raw)))
    return MULTI_SPACE_RE.sub(" ", text.replace("\r", " ").replace("\n", " ")).strip()


def normalize_organization_name(raw: str | None) -> str:
    """Normalize whitespace in organization names without corrupting brand casing."""
    return clean_text_field(raw)


def canonicalize_url(raw_url: str | None) -> str | None:
    """Normalize URL by lowercasing scheme/host, stripping fragments, tracking params, and trailing slash.

    Preserves meaningful query parameters (e.g., job_id, reqId, page) per Phase 10 rules.
    """
    if not raw_url:
        return None
    cleaned = clean_text_field(raw_url)
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return cleaned

    filtered_qs = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in TRACKING_QUERY_PARAMS
    ]
    filtered_qs.sort()
    normalized_path = parsed.path.rstrip("/") or "/"
    return urlunparse(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            normalized_path,
            "",
            urlencode(filtered_qs),
            "",
        )
    )
