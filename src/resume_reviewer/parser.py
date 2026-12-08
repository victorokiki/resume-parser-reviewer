"""Parse a résumé (PDF/DOCX) into structured, line-cited data.

Privacy: the contact block is detected so the reviewer can check it exists,
but its values are never logged, and ``to_dict()`` masks them unless
``include_contact=True`` is passed explicitly.
"""

from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import nlp
from .dates import DateRange, DateValue, find_dates, find_ranges, human
from .extract import Document, RawLine, load_document
from .sections import detect_heading
from .skills import canonical_skill, find_skills

log = logging.getLogger("resume_reviewer")

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]?\d{3}[\s.-]?\d{4}(?!\w)|(?<!\w)\d{3}-\d{4}(?!\w)")
URL_RE = re.compile(r"(?:https?://)?(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|org|net|io|dev|ca|me|ai|co)(?:/[^\s|,]*)?", re.I)

TITLE_WORDS = {
    "engineer", "developer", "analyst", "scientist", "manager", "intern", "designer",
    "consultant", "lead", "specialist", "coordinator", "technician", "associate", "director",
    "architect", "administrator", "officer", "assistant", "programmer", "researcher",
    "head", "principal", "fellow", "contractor", "freelancer", "founder", "owner", "advisor",
}
DEGREE_RE = re.compile(
    r"\b(B\.?\s?Sc|B\.?\s?Eng|B\.?\s?A|B\.?\s?S|M\.?\s?Sc|M\.?\s?Eng|M\.?\s?S|M\.?\s?A|MBA|Ph\.?\s?D|"
    r"Bachelor|Master|Doctor|Diploma|Associate|Certificate)\b",
    re.I,
)
INSTITUTION_RE = re.compile(r"\b(University|College|Institute|School|Polytechnic|Academy)\b", re.I)
SEPARATORS = [r"\s+—\s+", r"\s+–\s+", r"\s*\|\s*", r"\s+-\s+", r"\s+at\s+", r",\s+"]


# ------------------------------------------------------------------ models
@dataclass
class Line:
    no: int
    end_no: int
    page: int
    text: str
    is_bullet: bool = False
    section: str = "header"

    @property
    def cite(self) -> str:
        return f"L{self.no}" if self.no == self.end_no else f"L{self.no}-{self.end_no}"


@dataclass
class ContactField:
    kind: str
    value: str
    line: int


@dataclass
class DateMention:
    line: int
    raw: str
    normalized: str
    style: str
    section: str = ""


@dataclass
class JobEntry:
    title: str | None = None
    employer: str | None = None
    location: str | None = None
    start: str | None = None
    end: str | None = None
    start_raw: str | None = None
    end_raw: str | None = None
    line: int = 0
    bullets: list[dict] = field(default_factory=list)  # {"line": int, "text": str}


@dataclass
class EducationEntry:
    degree: str | None = None
    institution: str | None = None
    start: str | None = None
    end: str | None = None
    line: int = 0


@dataclass
class Section:
    name: str
    heading: str
    heading_line: int
    lines: list[Line] = field(default_factory=list)


@dataclass
class ParsedResume:
    source_name: str
    source_type: str
    pages: int
    pages_estimated: bool
    nlp_backend: str
    lines: list[Line]
    header_lines: list[Line]
    sections: dict[str, Section]
    contact: list[ContactField]
    name_line: int | None
    experience: list[JobEntry]
    education: list[EducationEntry]
    skills: list[dict]  # {"name": str, "line": int, "canonical": bool}
    skills_mentioned: list[dict]  # vocabulary skills found anywhere {"name", "line"}
    dates: list[DateMention]
    word_count: int

    # -- helpers
    @property
    def heading_lines(self) -> set[int]:
        return {s.heading_line for s in self.sections.values()}

    @property
    def contact_lines(self) -> set[int]:
        out = {c.line for c in self.contact}
        if self.name_line:
            out.add(self.name_line)
        return out

    def line(self, no: int) -> Line | None:
        for l in self.lines:
            if l.no <= no <= l.end_no:
                return l
        return None

    def bullets(self, sections: tuple[str, ...] = ("experience", "projects")) -> list[Line]:
        return [l for l in self.lines if l.is_bullet and l.section in sections]

    def full_text(self, redact_contact: bool = True) -> str:
        skip = self.contact_lines if redact_contact else set()
        return "\n".join(l.text for l in self.lines if l.no not in skip)

    def to_dict(self, include_contact: bool = False) -> dict:
        contact: dict[str, dict] = {}
        for c in self.contact:
            contact.setdefault(c.kind, {"present": True, "line": c.line,
                                        "value": c.value if include_contact else mask(c.kind, c.value)})
        contact["name"] = {"present": self.name_line is not None, "line": self.name_line,
                           "value": (self.lines_by_no(self.name_line) if include_contact else "[redacted]")
                           if self.name_line else None}
        return {
            "source": {"name": self.source_name, "type": self.source_type, "pages": self.pages,
                       "pages_estimated": self.pages_estimated, "word_count": self.word_count,
                       "nlp_backend": self.nlp_backend},
            "contact": contact,
            "sections": {
                name: {"heading": s.heading, "heading_line": s.heading_line,
                       "line_range": [s.heading_line, s.lines[-1].end_no if s.lines else s.heading_line],
                       "text": [l.text for l in s.lines] if name != "header" else None}
                for name, s in self.sections.items()
            },
            "experience": [asdict(j) for j in self.experience],
            "education": [asdict(e) for e in self.education],
            "skills": self.skills,
            "skills_mentioned": self.skills_mentioned,
            "dates": [asdict(d) for d in self.dates],
        }

    def lines_by_no(self, no: int | None) -> str | None:
        l = self.line(no) if no else None
        return l.text if l else None


def mask(kind: str, value: str) -> str:
    if kind == "email":
        local, _, domain = value.partition("@")
        return f"{local[:1]}***@{domain}"
    if kind == "phone":
        digits = re.sub(r"\D", "", value)
        return f"***-{digits[-2:]}" if len(digits) >= 2 else "***"
    return "[redacted]"


# ----------------------------------------------------------------- parsing
def _join_lines(doc: Document) -> list[Line]:
    """Merge wrapped bullet continuations (PDF) into their bullet."""
    page_min_x: dict[int, float] = {}
    for r in doc.lines:
        if r.x0 is not None:
            page_min_x[r.page] = min(page_min_x.get(r.page, r.x0), r.x0)

    out: list[Line] = []
    for r in doc.lines:
        prev = out[-1] if out else None
        if prev is not None and prev.is_bullet and not r.is_bullet and _is_continuation(r, page_min_x):
            prev.text = f"{prev.text} {r.text}".strip()
            prev.end_no = r.no
            continue
        out.append(Line(r.no, r.no, r.page, r.text, r.is_bullet))
    return out


def _is_continuation(r: RawLine, page_min_x: dict[int, float]) -> bool:
    if detect_heading(r.text) or find_ranges(r.text):
        return False
    if r.x0 is not None and r.page in page_min_x:
        return r.x0 > page_min_x[r.page] + 4  # indented like the bullet text
    return r.text[:1].islower()


def _split_title_employer(text: str) -> tuple[str | None, str | None, str | None]:
    text = text.strip(" ,|–—-")
    for sep in SEPARATORS:
        parts = [p.strip(" ,|") for p in re.split(sep, text) if p.strip(" ,|")]
        if len(parts) >= 2:
            a, b = parts[0], parts[1]
            rest = ", ".join(parts[2:]) or None
            if _has_title_word(b) and not _has_title_word(a):
                a, b = b, a
            return a, b, rest
    return (text, None, None) if text else (None, None, None)


def _has_title_word(text: str) -> bool:
    return any(w.lower().strip(".,") in TITLE_WORDS for w in text.split())


def _strip_range(text: str, rng: DateRange) -> str:
    s, e = rng.span
    out = (text[:s] + text[e:]).strip()
    return re.sub(r"\s{2,}", " ", out).strip(" ,|–—-()")


def _parse_experience(lines: list[Line]) -> list[JobEntry]:
    jobs: list[JobEntry] = []
    cur: JobEntry | None = None
    for l in lines:
        if l.is_bullet:
            if cur is None:
                cur = JobEntry(line=l.no)
                jobs.append(cur)
            cur.bullets.append({"line": l.no, "text": l.text})
            continue
        ranges = find_ranges(l.text)
        rest = _strip_range(l.text, ranges[0]) if ranges else l.text
        if ranges and cur is not None and cur.start is None and not cur.bullets:
            _set_dates(cur, ranges[0])
            if rest and cur.location is None:
                cur.location = rest
            continue
        if cur is not None and not cur.bullets and cur.employer is None and not ranges and not _has_title_word(rest):
            cur.employer = rest  # "Title" line followed by "Employer" line
            continue
        title, employer, location = _split_title_employer(rest)
        cur = JobEntry(title=title, employer=employer, location=location, line=l.no)
        if ranges:
            _set_dates(cur, ranges[0])
        jobs.append(cur)
    return jobs


def _set_dates(entry, rng: DateRange) -> None:
    entry.start, entry.end = rng.start.normalized, rng.end.normalized
    if hasattr(entry, "start_raw"):
        entry.start_raw, entry.end_raw = human(rng.start), human(rng.end)


def _parse_education(lines: list[Line]) -> list[EducationEntry]:
    out: list[EducationEntry] = []
    cur: EducationEntry | None = None
    for l in lines:
        if l.is_bullet:
            continue
        ranges = find_ranges(l.text)
        text = _strip_range(l.text, ranges[0]) if ranges else l.text
        singles = [] if ranges else find_dates(text)
        is_new = bool(DEGREE_RE.search(text) or INSTITUTION_RE.search(text))
        if is_new or cur is None:
            cur = EducationEntry(line=l.no)
            out.append(cur)
            parts = [p.strip(" ,|") for p in re.split(r"\s+[—–]\s+|\s*\|\s*|,\s+(?=[A-Z])", text) if p.strip(" ,|")]
            for p in parts:
                if find_dates(p) and not DEGREE_RE.search(p) and not INSTITUTION_RE.search(p):
                    continue
                if DEGREE_RE.search(p) and cur.degree is None:
                    cur.degree = p
                elif INSTITUTION_RE.search(p) and cur.institution is None:
                    cur.institution = p
        if ranges:
            cur.start, cur.end = ranges[0].start.normalized, ranges[0].end.normalized
        elif singles and cur.end is None:
            cur.end = singles[-1].normalized
    return out


def _parse_skills(lines: list[Line]) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()
    for l in lines:
        text = l.text
        if ":" in text and len(text.split(":", 1)[0].split()) <= 4:
            text = text.split(":", 1)[1]
        for item in re.split(r"[,;|•·]|\s{2,}", text):
            item = item.strip(" .")
            if not item or len(item.split()) > 5:
                continue
            canon = canonical_skill(item)
            name = canon or item
            if name.lower() in seen:
                continue
            seen.add(name.lower())
            out.append({"name": name, "line": l.no, "canonical": canon is not None})
    return out


def _detect_contact(header: list[Line], first_lines: list[Line]) -> tuple[list[ContactField], int | None]:
    found: list[ContactField] = []
    pool = header if header else first_lines
    for l in pool:
        for m in EMAIL_RE.finditer(l.text):
            found.append(ContactField("email", m.group(0), l.no))
        for m in PHONE_RE.finditer(l.text):
            found.append(ContactField("phone", m.group(0).strip(), l.no))
        no_email = EMAIL_RE.sub(" ", l.text)
        for m in URL_RE.finditer(no_email):
            url = m.group(0)
            kind = "linkedin" if "linkedin" in url.lower() else "github" if "github" in url.lower() else "website"
            found.append(ContactField(kind, url, l.no))
    name_line = None
    for l in pool[:3]:
        words = l.text.split()
        if (2 <= len(words) <= 4 and not re.search(r"[\d@|/:]", l.text)
                and all(w[:1].isupper() for w in words) and not _has_title_word(l.text)):
            name_line = l.no
            break
    return found, name_line


def parse_resume(path: str | Path, document: Document | None = None) -> ParsedResume:
    path = Path(path)
    doc = document or load_document(path)
    lines = _join_lines(doc)

    sections: dict[str, Section] = {}
    header: list[Line] = []
    current: Section | None = None
    for l in lines:
        name = None if l.is_bullet else detect_heading(l.text)
        if name:
            current = sections.get(name) or Section(name, l.text, l.no)
            sections[name] = current
            l.section = name
            continue
        if current is None:
            l.section = "header"
            header.append(l)
        else:
            l.section = current.name
            current.lines.append(l)

    body_lines = [l for l in lines if l.section != "header"]
    contact, name_line = _detect_contact(header, lines[:6])

    dates: list[DateMention] = []
    skip = {c.line for c in contact}
    for l in body_lines:
        if l.no in skip:
            continue
        for d in find_dates(l.text):
            dates.append(DateMention(l.no, d.raw, d.normalized, d.style, l.section))

    mentioned: dict[str, int] = {}
    for l in body_lines:
        for hit in find_skills(l.text):
            mentioned.setdefault(hit.skill, l.no)

    parsed = ParsedResume(
        source_name=path.name,
        source_type=doc.source_type,
        pages=doc.pages,
        pages_estimated=doc.pages_estimated,
        nlp_backend=nlp.backend(),
        lines=lines,
        header_lines=header,
        sections=sections,
        contact=contact,
        name_line=name_line,
        experience=_parse_experience(sections["experience"].lines) if "experience" in sections else [],
        education=_parse_education(sections["education"].lines) if "education" in sections else [],
        skills=_parse_skills(sections["skills"].lines) if "skills" in sections else [],
        skills_mentioned=[{"name": k, "line": v} for k, v in mentioned.items()],
        dates=dates,
        word_count=doc.word_count,
    )
    # Never log contact values or line text - counts only.
    log.info("parsed %s document: %d pages, %d lines, %d sections, %d jobs",
             doc.source_type, doc.pages, len(lines), len(sections), len(parsed.experience))
    return parsed
