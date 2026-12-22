"""Synthetic candidate profiles, structured resumes, PDF and DOCX generator (Phase 5).

Supports minimum targets: 10,000 candidate profiles, 10,000 structured resume texts,
200+ PDF resumes and 200+ DOCX resumes across all specified technical domains.
Uses pure-Python minimal PDF 1.4 and OOXML DOCX writers so generation works
offline with zero external binary dependencies.
"""

from __future__ import annotations

import json
import random
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from data_engineering.synthetic_data.taxonomies import DOMAINS, EDUCATION_LEVELS, LOCATIONS

FIRST_NAMES = [
    "Aarav", "Ananya", "Rohan", "Priya", "Vikram", "Sneha", "Kabir", "Meera",
    "Arjun", "Diya", "Nikhil", "Kavya", "Siddharth", "Neha", "Aditya", "Pooja",
]
LAST_NAMES = [
    "Sharma", "Verma", "Patel", "Nair", "Iyer", "Reddy", "Gupta", "Mehta",
    "Joshi", "Kulkarni", "Rao", "Das", "Bose", "Menon", "Singh", "Kapoor",
]

RESUME_QUALITY_PROFILES = [
    "well_structured",
    "missing_keywords",
    "missing_measurable_achievements",
    "poor_formatting",
    "skills_mismatch",
    "incomplete_education",
    "inconsistent_dates",
]


def write_minimal_pdf(text: str, output_path: Path) -> None:
    """Write a valid single-page PDF 1.4 file containing the resume text."""
    lines = [line[:95] for line in text.splitlines() if line.strip()][:48]
    safe_lines = [
        ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        for ln in lines
    ]
    stream_cmds = ["BT", "/F1 10 Tf", "50 770 Td", "14 TL"]
    for idx, ln in enumerate(safe_lines):
        if idx == 0:
            stream_cmds.append(f"({ln}) Tj")
        else:
            stream_cmds.append(f"T* ({ln}) Tj")
    stream_cmds.append("ET")
    stream_bytes = "\n".join(stream_cmds).encode("latin-1", errors="replace")

    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        (b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n"),
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        f"5 0 obj << /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
        + stream_bytes
        + b"\nendstream\nendobj\n",
    ]

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(bytes(out))


def write_minimal_docx(text: str, output_path: Path) -> None:
    """Write a valid OOXML .docx file containing the resume text."""
    paragraphs = []
    for line in text.splitlines():
        paragraphs.append(f"<w:p><w:r><w:t xml:space=\"preserve\">{escape(line)}</w:t></w:r></w:p>")
    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{''.join(paragraphs)}</w:body></w:document>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/>'
        "</Relationships>"
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", document_xml)


class SyntheticResumeGenerator:
    """Generates labeled synthetic candidate profiles, structured resume texts, PDFs and DOCXs."""

    def __init__(self, seed: int = 101) -> None:
        self.seed = seed
        self._domain_keys = list(DOMAINS.keys())

    def iter_profiles_and_resumes(
        self,
        total_records: int = 10_000,
    ) -> Iterator[tuple[dict[str, Any], dict[str, Any]]]:
        """Yield (candidate_profile, structured_resume) pairs deterministically."""
        rng = random.Random(self.seed)
        for idx in range(1, total_records + 1):
            domain_key = self._domain_keys[(idx - 1) % len(self._domain_keys)]
            domain = DOMAINS[domain_key]
            quality_profile = RESUME_QUALITY_PROFILES[(idx - 1) % len(RESUME_QUALITY_PROFILES)]
            full_name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)} (Synthetic {idx})"
            years_exp = rng.randint(0, 8)
            loc, _country, _ = rng.choice(LOCATIONS)
            all_skills = domain["skills"]

            if quality_profile == "skills_mismatch":
                other_key = self._domain_keys[(idx + 2) % len(self._domain_keys)]
                skills = rng.sample(DOMAINS[other_key]["skills"], k=min(4, len(DOMAINS[other_key]["skills"])))
            elif quality_profile == "missing_keywords":
                skills = rng.sample(all_skills, k=min(2, len(all_skills)))
            else:
                skills = rng.sample(all_skills, k=min(6, len(all_skills)))

            education = "" if quality_profile == "incomplete_education" else rng.choice(EDUCATION_LEVELS)
            target_role = rng.choice(domain["titles"])
            synthetic_email = f"candidate_{idx}@candidates.synthetic.invalid"

            profile = {
                "candidateId": f"syn_cand_{idx:06d}",
                "fullName": full_name,
                "contactEmail": synthetic_email,
                "domain": domain_key,
                "targetRole": target_role,
                "yearsOfExperience": years_exp,
                "skills": skills,
                "education": education or None,
                "preferredLocations": [loc],
                "preferredWorkModes": rng.sample(["remote", "hybrid", "onsite"], k=2),
                "careerInterests": [domain_key],
                "qualityProfile": quality_profile,
                "isSynthetic": True,
                "dataEnvironment": "test",
            }

            if quality_profile == "inconsistent_dates":
                exp_dates = "2026 - 2023"
            else:
                start_yr = max(2016, 2026 - max(1, years_exp))
                exp_dates = f"{start_yr} - Present"

            achievement = (
                "Worked on team deliverables and assisted with tasks."
                if quality_profile == "missing_measurable_achievements"
                else f"Improved pipeline throughput by {rng.randint(18, 45)}% and reduced latency by {rng.randint(15, 40)}%."
            )

            if quality_profile == "poor_formatting":
                resume_text = (
                    f"{full_name} | {synthetic_email} || SKILLS: {' '.join(skills)} "
                    f"EXP {exp_dates} {target_role} {achievement}"
                )
            else:
                resume_text = "\n".join(
                    [
                        full_name,
                        f"Email: {synthetic_email} | Location: {loc}",
                        f"Target Role: {target_role}",
                        "",
                        "SUMMARY",
                        f"Synthetic test candidate with {years_exp} years in {domain_key.replace('_', ' ')}.",
                        "",
                        "SKILLS",
                        ", ".join(skills),
                        "",
                        "EXPERIENCE",
                        f"{target_role} ({exp_dates})",
                        f"- {achievement}",
                        f"- Built production-style projects using {', '.join(skills[:3])}.",
                        "",
                        "EDUCATION",
                        education or "Not specified",
                    ]
                )

            resume = {
                "resumeId": f"syn_res_{idx:06d}",
                "candidateId": profile["candidateId"],
                "linkedJobScenarioId": f"syn_jd_{idx:06d}",
                "domain": domain_key,
                "qualityProfile": quality_profile,
                "resumeText": resume_text,
                "skills": skills,
                "isSynthetic": True,
                "dataEnvironment": "test",
            }
            yield profile, resume

    def generate_dataset(
        self,
        output_dir: Path | str,
        *,
        total_records: int = 10_000,
        pdf_count: int = 200,
        docx_count: int = 200,
    ) -> dict[str, Any]:
        """Write profiles JSONL, structured resumes JSONL, and sample PDF/DOCX files."""
        base = Path(output_dir)
        base.mkdir(parents=True, exist_ok=True)
        profiles_path = base / "synthetic_candidate_profiles.jsonl"
        resumes_path = base / "synthetic_resumes.jsonl"
        pdf_dir = base / "pdf_resumes"
        docx_dir = base / "docx_resumes"

        pdfs_written = 0
        docxs_written = 0
        total_written = 0

        with (
            profiles_path.open("w", encoding="utf-8") as p_handle,
            resumes_path.open("w", encoding="utf-8") as r_handle,
        ):
            for idx, (profile, resume) in enumerate(
                self.iter_profiles_and_resumes(total_records=total_records), start=1
            ):
                p_handle.write(json.dumps(profile) + "\n")
                r_handle.write(json.dumps(resume) + "\n")
                total_written += 1

                if idx <= pdf_count:
                    write_minimal_pdf(resume["resumeText"], pdf_dir / f"{resume['resumeId']}.pdf")
                    pdfs_written += 1
                if idx <= docx_count:
                    write_minimal_docx(resume["resumeText"], docx_dir / f"{resume['resumeId']}.docx")
                    docxs_written += 1

        return {
            "profilesPath": str(profiles_path),
            "resumesPath": str(resumes_path),
            "totalProfiles": total_written,
            "totalStructuredResumes": total_written,
            "pdfResumesGenerated": pdfs_written,
            "docxResumesGenerated": docxs_written,
        }
