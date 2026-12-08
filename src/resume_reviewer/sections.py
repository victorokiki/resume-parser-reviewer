"""Section heading detection (rule-based, English)."""

from __future__ import annotations

import re

SECTION_ALIASES: dict[str, list[str]] = {
    "summary": [
        "summary", "professional summary", "career summary", "profile", "professional profile",
        "objective", "career objective", "about me", "about", "summary of qualifications",
    ],
    "experience": [
        "experience", "work experience", "professional experience", "employment",
        "employment history", "work history", "relevant experience", "career history",
    ],
    "education": [
        "education", "academic background", "education and training", "academic qualifications",
    ],
    "skills": [
        "skills", "technical skills", "core competencies", "key skills", "skills and tools",
        "technologies", "tools and technologies", "competencies", "skills summary",
    ],
    "projects": [
        "projects", "personal projects", "selected projects", "academic projects",
        "key projects", "project experience",
    ],
    "certifications": [
        "certifications", "certificates", "certification", "licenses and certifications",
        "certifications and training", "professional development", "licenses",
    ],
    "awards": ["awards", "honors", "honours", "awards and honors"],
    "volunteer": ["volunteer", "volunteering", "volunteer experience"],
    "publications": ["publications"],
    "languages": ["languages"],
    "interests": ["interests", "hobbies"],
}
CORE_SECTIONS = ["summary", "experience", "education", "skills", "projects", "certifications"]

_LOOKUP = {alias: name for name, aliases in SECTION_ALIASES.items() for alias in aliases}


def _norm(text: str) -> str:
    t = text.strip().rstrip(":").strip().lower()
    t = t.replace("&", " and ")
    t = re.sub(r"[^a-z ]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def detect_heading(text: str) -> str | None:
    """Return the canonical section name if ``text`` is a section heading."""
    if len(text) > 45 or len(text.split()) > 5:
        return None
    return _LOOKUP.get(_norm(text))
