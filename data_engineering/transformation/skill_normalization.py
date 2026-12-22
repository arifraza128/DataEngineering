"""O*NET/ESCO-aligned skill normalization and synonym resolution (Phase 8)."""

from __future__ import annotations

import re
from collections.abc import Iterable

# Explicit synonym dictionary; never merges unrelated skills
SKILL_SYNONYMS: dict[str, str] = {
    "k8s": "Kubernetes",
    "kube": "Kubernetes",
    "kubernetes": "Kubernetes",
    "gcp": "Google Cloud Platform",
    "google cloud": "Google Cloud Platform",
    "google cloud platform": "Google Cloud Platform",
    "aws": "Amazon Web Services",
    "amazon web services": "Amazon Web Services",
    "azure": "Microsoft Azure",
    "ms azure": "Microsoft Azure",
    "microsoft azure": "Microsoft Azure",
    "js": "JavaScript",
    "javascript": "JavaScript",
    "ts": "TypeScript",
    "typescript": "TypeScript",
    "py": "Python",
    "python": "Python",
    "python3": "Python",
    "node": "Node.js",
    "nodejs": "Node.js",
    "node.js": "Node.js",
    "reactjs": "React",
    "react.js": "React",
    "react": "React",
    "express": "Express.js",
    "expressjs": "Express.js",
    "express.js": "Express.js",
    "mongo": "MongoDB",
    "mongodb": "MongoDB",
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "ml": "Machine Learning",
    "machine learning": "Machine Learning",
    "nlp": "Natural Language Processing",
    "natural language processing": "Natural Language Processing",
    "sklearn": "Scikit-Learn",
    "scikit-learn": "Scikit-Learn",
    "ci/cd": "CI/CD",
    "cicd": "CI/CD",
    "tf": "Terraform",
    "terraform": "Terraform",
    "docker": "Docker",
    "sql": "SQL",
    "fastapi": "FastAPI",
    "airflow": "Apache Airflow",
    "apache airflow": "Apache Airflow",
    "spark": "Apache Spark",
    "pyspark": "Apache Spark",
    "apache spark": "Apache Spark",
}

KNOWN_SKILL_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b" + re.escape(alias) + r"\b", re.IGNORECASE), canonical)
    for alias, canonical in SKILL_SYNONYMS.items()
    if len(alias) >= 2
]


def normalize_skill(raw_skill: str) -> str:
    """Normalize a single skill string deterministically."""
    cleaned = " ".join(raw_skill.strip().split())
    if not cleaned:
        return ""
    return SKILL_SYNONYMS.get(cleaned.lower(), cleaned)


def normalize_skill_list(skills: Iterable[str] | str | None) -> tuple[list[str], list[str]]:
    """Return (normalized_unique_skills, original_skills)."""
    if skills is None:
        return [], []
    if isinstance(skills, str):
        raw_list = [s.strip() for s in re.split(r"[,;|]", skills) if s.strip()]
    else:
        raw_list = [str(s).strip() for s in skills if str(s).strip()]

    normalized: list[str] = []
    seen: set[str] = set()
    for item in raw_list:
        norm = normalize_skill(item)
        key = norm.lower()
        if norm and key not in seen:
            seen.add(key)
            normalized.append(norm)
    return normalized, raw_list


def extract_skills_from_text(text: str) -> list[str]:
    """Extract normalized skills mentioned in a job description or resume."""
    if not text:
        return []
    found: list[str] = []
    seen: set[str] = set()
    for pattern, canonical in KNOWN_SKILL_PATTERNS:
        if canonical.lower() in seen:
            continue
        if pattern.search(text):
            seen.add(canonical.lower())
            found.append(canonical)
    return sorted(found)
