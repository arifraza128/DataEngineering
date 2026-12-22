"""Pluggable adapter for the existing ATS Resume Score Checker (Phase 14).

Preserves existing ATS implementations via mode='python' (callable) or mode='http',
and provides a deterministic offline baseline for mode='mock'.
Enforces strict file validation (type, magic bytes, size), private storage, safe
cleanup, and zero PII/resume logging.
"""

from __future__ import annotations

import io
import re
import uuid
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from data_engineering.transformation.skill_normalization import (
    extract_skills_from_text,
    normalize_skill_list,
)

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}


@dataclass
class ATSAnalysisResult:
    analysisId: str
    opportunityId: str | None
    estimatedCompatibilityScore: float  # 0-100; distinct from opportunity suitability
    matchedSkills: list[str]
    missingSkills: list[str]
    keywordCoverage: float
    formattingIssues: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    serviceMode: str = "mock"
    disclaimer: str = (
        "Estimated ATS compatibility score is an automated signal only, distinct from "
        "overall opportunity suitability, and does not guarantee interviews or selection."
    )


def validate_resume_upload(
    filename: str,
    content: bytes,
    *,
    max_size_mb: int = 5,
) -> tuple[bool, str | None]:
    """Validate uploaded resume file extension, size, and magic bytes."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        return False, f"Unsupported resume file type '{ext}'. Allowed: PDF, DOCX, TXT."

    max_bytes = max_size_mb * 1024 * 1024
    if not content:
        return False, "Uploaded resume file is empty."
    if len(content) > max_bytes:
        return False, f"Resume exceeds maximum allowed size of {max_size_mb} MB."

    if ext == ".pdf" and not content.startswith(b"%PDF-"):
        return False, "Invalid PDF signature."
    if ext == ".docx":
        if not content.startswith(b"PK\x03\x04"):
            return False, "Invalid DOCX archive signature."
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                if "word/document.xml" not in zf.namelist():
                    return False, "DOCX missing word/document.xml."
        except zipfile.BadZipFile:
            return False, "Corrupted DOCX archive."
    return True, None


def extract_text_from_resume_bytes(filename: str, content: bytes) -> str:
    """Safely extract text from DOCX, minimal PDF, or UTF-8 TXT without shell calls."""
    ext = Path(filename).suffix.lower()
    if ext == ".txt":
        return content.decode("utf-8", errors="ignore")
    if ext == ".docx":
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            xml_bytes = zf.read("word/document.xml")
        root = ET.fromstring(xml_bytes)
        texts = [el.text for el in root.iter() if el.tag.endswith("}t") and el.text]
        return "\n".join(texts)
    if ext == ".pdf":
        # Extract literal strings from PDF text operators (works with standard PDF 1.4 text streams)
        decoded = content.decode("latin-1", errors="ignore")
        tokens = re.findall(r"\(([^()]*)\)\s*Tj", decoded)
        if tokens:
            return "\n".join(t.replace("\\(", "(").replace("\\)", ")") for t in tokens)
        return re.sub(r"[^\x20-\x7e\n]", " ", decoded)
    return ""


class ATSServiceAdapter:
    """Reusable integration service for the existing ATS Resume Score Checker."""

    def __init__(
        self,
        *,
        mode: str = "mock",
        endpoint_url: str = "http://localhost:8002/analyze",
        timeout_seconds: float = 10.0,
        python_analyzer: Callable[[str, dict[str, Any] | None], dict[str, Any]] | None = None,
        http_post: Callable[..., Any] | None = None,
        max_size_mb: int = 5,
    ) -> None:
        self.mode = mode
        self.endpoint_url = endpoint_url
        self.timeout_seconds = timeout_seconds
        self._python_analyzer = python_analyzer
        self._http_post = http_post
        self.max_size_mb = max_size_mb

    def analyze_resume_file(
        self,
        filename: str,
        content: bytes,
        opportunity: dict[str, Any] | None = None,
    ) -> ATSAnalysisResult:
        """Validate upload, extract text in-memory (no stray temp files), and score."""
        ok, err = validate_resume_upload(filename, content, max_size_mb=self.max_size_mb)
        if not ok:
            raise ValueError(err or "Invalid resume upload.")
        text = extract_text_from_resume_bytes(filename, content)
        return self.analyze_resume_text(text, opportunity=opportunity)

    def analyze_resume_text(
        self,
        resume_text: str,
        opportunity: dict[str, Any] | None = None,
    ) -> ATSAnalysisResult:
        """Analyze resume text against an optional opportunity description."""
        analysis_id = f"ats_{uuid.uuid4().hex[:12]}"
        opp_id = opportunity.get("opportunityId") if opportunity else None

        if self.mode == "python":
            if self._python_analyzer is None:
                raise RuntimeError("Python ATS analyzer callable not configured.")
            raw = self._python_analyzer(resume_text, opportunity)
            return ATSAnalysisResult(
                analysisId=analysis_id,
                opportunityId=opp_id,
                estimatedCompatibilityScore=float(raw.get("score", 0.0)),
                matchedSkills=list(raw.get("matchedSkills", [])),
                missingSkills=list(raw.get("missingSkills", [])),
                keywordCoverage=float(raw.get("keywordCoverage", 0.0)),
                formattingIssues=list(raw.get("formattingIssues", [])),
                suggestions=list(raw.get("suggestions", [])),
                serviceMode="python",
            )

        if self.mode == "http":
            post_fn = self._http_post or httpx.post
            resp = post_fn(
                self.endpoint_url,
                json={"resumeText": resume_text, "opportunity": opportunity},
                timeout=self.timeout_seconds,
            )
            resp.raise_for_status()
            raw = resp.json()
            return ATSAnalysisResult(
                analysisId=analysis_id,
                opportunityId=opp_id,
                estimatedCompatibilityScore=float(raw.get("score", raw.get("atsScore", 0.0))),
                matchedSkills=list(raw.get("matchedSkills", [])),
                missingSkills=list(raw.get("missingSkills", [])),
                keywordCoverage=float(raw.get("keywordCoverage", 0.0)),
                formattingIssues=list(raw.get("formattingIssues", [])),
                suggestions=list(raw.get("suggestions", [])),
                serviceMode="http",
            )

        # Deterministic offline baseline for testing
        resume_skills = set(extract_skills_from_text(resume_text))
        target_skills_raw: list[str] = []
        if opportunity:
            target_skills_raw.extend(opportunity.get("requiredSkills") or [])
            target_skills_raw.extend(opportunity.get("preferredSkills") or [])
            if not target_skills_raw and opportunity.get("description"):
                target_skills_raw.extend(extract_skills_from_text(str(opportunity["description"])))
        target_skills, _ = normalize_skill_list(target_skills_raw)
        target_set = set(target_skills)

        matched = sorted(resume_skills & target_set) if target_set else sorted(resume_skills)
        missing = sorted(target_set - resume_skills) if target_set else []
        coverage = round(len(matched) / len(target_set), 4) if target_set else (1.0 if resume_skills else 0.0)

        formatting_issues: list[str] = []
        if len(resume_text.splitlines()) < 4:
            formatting_issues.append("Limited section structure detected; use clear headings.")
        if not re.search(r"\b(skills|experience|education)\b", resume_text, re.IGNORECASE):
            formatting_issues.append("Standard section headings (Skills, Experience, Education) not detected.")
        if not re.search(r"\d+%", resume_text):
            formatting_issues.append("No quantified metrics (e.g., percentage improvements) detected.")

        base_score = coverage * 75.0 + max(0.0, 25.0 - len(formatting_issues) * 7.5)
        score = round(min(100.0, max(0.0, base_score)), 2)

        suggestions: list[str] = []
        if missing:
            suggestions.append(f"Consider highlighting experience with: {', '.join(missing[:5])}.")
        if formatting_issues:
            suggestions.append("Add structured sections and measurable project outcomes.")
        if not suggestions:
            suggestions.append("Resume aligns well with the target opportunity keywords.")

        return ATSAnalysisResult(
            analysisId=analysis_id,
            opportunityId=opp_id,
            estimatedCompatibilityScore=score,
            matchedSkills=matched,
            missingSkills=missing,
            keywordCoverage=coverage,
            formattingIssues=formatting_issues,
            suggestions=suggestions,
            serviceMode="mock",
        )
