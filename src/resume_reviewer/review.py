"""Rule-based résumé review with an explainable 0-100 score.

Score = 100 minus the sum of per-rule deductions. Each rule has a penalty per
finding and a cap, so one noisy rule cannot sink the whole score. Every
finding carries the line (or line range) it came from.
"""

from __future__ import annotations

import datetime as _dt
import logging
import re
from collections import Counter
from dataclasses import asdict, dataclass, field

from . import nlp
from .dates import find_ranges, parse_token, styles_compatible
from .parser import ParsedResume
from .skills import find_misspellings

log = logging.getLogger("resume_reviewer")


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    penalty: float
    cap: float
    severity: str


RULES: dict[str, Rule] = {r.id: r for r in [
    Rule("missing_section", "Missing core section", 8, 24, "high"),
    Rule("missing_recommended_section", "Missing recommended section", 3, 6, "medium"),
    Rule("missing_contact", "No email address found", 5, 5, "high"),
    Rule("bullet_no_metric", "Bullet without a number or result", 2, 14, "medium"),
    Rule("weak_verb", "Weak or passive opening", 2, 10, "medium"),
    Rule("long_bullet", "Overly long bullet", 1, 5, "low"),
    Rule("inconsistent_dates", "Inconsistent date formats", 4, 4, "medium"),
    Rule("employment_gap", "Employment gap over threshold", 3, 9, "medium"),
    Rule("first_person", "First-person pronoun", 1, 5, "low"),
    Rule("too_long", "Résumé longer than recommended", 5, 5, "medium"),
    Rule("tech_spelling", "Misspelled tech term", 1, 5, "low"),
]}

REQUIRED_SECTIONS = ["experience", "education", "skills"]
DATED_SECTIONS = {"experience", "education"}
RECOMMENDED_SECTIONS = ["summary", "projects"]

WEAK_OPENERS = {
    "responsible for": "Owned / Led / Delivered",
    "duties included": "state the result instead",
    "tasked with": "Delivered / Built",
    "helped": "Contributed to / Built / Improved",
    "assisted": "Supported / Co-developed",
    "worked on": "Built / Developed / Shipped",
    "involved in": "Contributed to / Drove",
    "participated in": "Contributed to / Led",
    "was part of": "Contributed to",
    "handled": "Managed / Resolved",
    "utilized": "Used / Applied",
    "used": "Applied / Implemented",
    "did": "Completed / Delivered",
    "tried to": "state what you achieved",
    "in charge of": "Led / Managed",
}
FIRST_PERSON = {"i", "me", "my", "mine", "myself"}


@dataclass
class Finding:
    rule: str
    severity: str
    message: str
    suggestion: str
    line: int | None
    end_line: int | None
    excerpt: str
    penalty: float = 0.0

    @property
    def cite(self) -> str:
        if self.line is None:
            return "whole document"
        if self.end_line and self.end_line != self.line:
            return f"L{self.line}-{self.end_line}"
        return f"L{self.line}"


@dataclass
class ReviewConfig:
    long_bullet_words: int = 30
    gap_months: int = 6
    max_pages: int = 2
    today: _dt.date = field(default_factory=_dt.date.today)


@dataclass
class ReviewResult:
    score: float
    findings: list[Finding]
    deductions: list[dict]
    summary: dict
    match: dict | None = None
    llm: dict | None = None

    def to_dict(self) -> dict:
        return {
            "score": self.score,
            "max_score": 100,
            "deductions": self.deductions,
            "findings": [dict(asdict(f), cite=f.cite) for f in self.findings],
            "summary": self.summary,
            "match": self.match,
            "llm": self.llm,
        }


# ------------------------------------------------------------------ helpers
def _excerpt(parsed: ParsedResume, line_no: int | None, limit: int = 140) -> str:
    if line_no is None:
        return ""
    if line_no in parsed.contact_lines:
        return "[contact line redacted]"
    l = parsed.line(line_no)
    if not l:
        return ""
    return l.text if len(l.text) <= limit else l.text[: limit - 1].rstrip() + "…"


def _finding(parsed: ParsedResume, rule_id: str, message: str, suggestion: str,
             line: int | None, end_line: int | None = None) -> Finding:
    r = RULES[rule_id]
    if line is not None and end_line is None:
        l = parsed.line(line)
        end_line = l.end_no if l else line
    return Finding(rule_id, r.severity, message, suggestion, line, end_line, _excerpt(parsed, line), r.penalty)


# -------------------------------------------------------------------- rules
def check_sections(p: ParsedResume, cfg: ReviewConfig) -> list[Finding]:
    out = []
    found = ", ".join(f"{s.heading} (L{s.heading_line})" for s in p.sections.values()) or "none"
    for name in REQUIRED_SECTIONS:
        if name not in p.sections:
            out.append(_finding(p, "missing_section", f"No '{name.title()}' section heading was found.",
                                f"Add a clearly labelled '{name.title()}' heading. Headings detected: {found}.", None))
    for name in RECOMMENDED_SECTIONS:
        if name not in p.sections:
            out.append(_finding(p, "missing_recommended_section", f"No '{name.title()}' section heading was found.",
                                f"Consider adding a short '{name.title()}' section. Headings detected: {found}.", None))
    return out


def check_contact(p: ParsedResume, cfg: ReviewConfig) -> list[Finding]:
    if any(c.kind == "email" for c in p.contact):
        return []
    first = p.header_lines[0].no if p.header_lines else (p.lines[0].no if p.lines else None)
    last = p.header_lines[-1].end_no if p.header_lines else first
    return [_finding(p, "missing_contact", "No email address was detected in the header block.",
                     "Put an email address near your name at the top.", first, last)]


def check_bullet_metrics(p: ParsedResume, cfg: ReviewConfig) -> list[Finding]:
    return [
        _finding(p, "bullet_no_metric", "Bullet has no number, percentage, money amount or scale.",
                 "Quantify the outcome (how much, how many, how fast, how often).", b.no)
        for b in p.bullets() if not nlp.has_quantity(b.text)
    ]


def check_weak_verbs(p: ParsedResume, cfg: ReviewConfig) -> list[Finding]:
    out = []
    for b in p.bullets():
        low = b.text.lower().lstrip("•-* ")
        for phrase, better in WEAK_OPENERS.items():
            if re.match(rf"{re.escape(phrase)}\b", low):
                out.append(_finding(p, "weak_verb", f"Bullet opens with weak phrasing: '{phrase}'.",
                                    f"Start with a strong action verb, e.g. {better}.", b.no))
                break
    return out


def check_long_bullets(p: ParsedResume, cfg: ReviewConfig) -> list[Finding]:
    out = []
    for b in p.bullets(("experience", "projects", "summary", "education", "certifications")):
        n = len(nlp.words(b.text))
        if n > cfg.long_bullet_words:
            out.append(_finding(p, "long_bullet", f"Bullet is {n} words (limit {cfg.long_bullet_words}).",
                                "Split it or cut to the action and the result.", b.no))
    return out


def check_date_formats(p: ParsedResume, cfg: ReviewConfig) -> list[Finding]:
    # Only dated entries (roles, degrees) need a consistent format; a year after a
    # certification or project name is conventional and not flagged.
    mentions = [d for d in p.dates if d.style != "present" and d.section in DATED_SECTIONS]
    if len(mentions) < 2:
        return []
    counts: Counter[str] = Counter()
    for d in mentions:
        for s in d.style.split("|"):
            counts[s] += 1
    dominant = counts.most_common(1)[0][0]
    odd = [d for d in mentions if not styles_compatible(d.style, dominant)]
    if not odd:
        return []
    lines = sorted({d.line for d in odd})
    examples = ", ".join(sorted({f"'{d.raw}' ({d.style}, L{d.line})" for d in odd})[:4])
    f = _finding(p, "inconsistent_dates",
                 f"Dates use more than one format. Most use {dominant}; these differ: {examples}.",
                 f"Pick one format (e.g. 'Jan 2021') and use it everywhere.", lines[0])
    f.message += f" Lines: {', '.join(f'L{n}' for n in lines)}."
    return [f]


def check_gaps(p: ParsedResume, cfg: ReviewConfig) -> list[Finding]:
    jobs = []
    for j in p.experience:
        if j.start and j.end:
            s, e = parse_token(j.start if j.start != "present" else "present"), parse_token(j.end)
            jobs.append((s.key(False, cfg.today), e.key(True, cfg.today), j))
    jobs.sort(key=lambda t: t[0])
    out = []
    latest_end = None
    prev_job = None
    for start, end, j in jobs:
        if latest_end is not None and start - latest_end - 1 > cfg.gap_months:
            gap = start - latest_end - 1
            out.append(_finding(
                p, "employment_gap",
                f"{gap}-month gap between '{prev_job.title or 'previous role'}' (ended {prev_job.end_raw}) "
                f"and '{j.title or 'next role'}' (started {j.start_raw}).",
                "If the gap is intentional (study, travel, caregiving), a one-line note avoids questions.",
                j.line))
        if latest_end is None or end > latest_end:
            latest_end, prev_job = end, j
    return out


def check_first_person(p: ParsedResume, cfg: ReviewConfig) -> list[Finding]:
    out = []
    for l in p.lines:
        if l.section == "header" or l.no in p.contact_lines or l.no in p.heading_lines:
            continue  # headings like "About Me" are labels, not prose
        toks = nlp.tokens(l.text)
        hits = []
        for i, t in enumerate(toks):
            low = t.text.lower()
            if low not in FIRST_PERSON:
                continue
            if t.text == "i" or (low == "i" and i + 1 < len(toks) and toks[i + 1].text == "/"):
                continue  # not the pronoun (e.g. "I/O")
            hits.append(t.text)
        if hits:
            out.append(_finding(p, "first_person", f"First-person pronoun(s): {', '.join(sorted(set(hits)))}.",
                                "Drop pronouns; résumé bullets are implied first person.", l.no))
    return out


def check_length(p: ParsedResume, cfg: ReviewConfig) -> list[Finding]:
    if p.pages <= cfg.max_pages:
        return []
    over = [l for l in p.lines if l.page > cfg.max_pages]
    line = over[0].no if over else (p.lines[-1].no if p.lines else None)
    est = " (estimated from word count; DOCX has no fixed pages)" if p.pages_estimated else ""
    return [_finding(p, "too_long", f"Document is {p.pages} pages{est}; recommended maximum is {cfg.max_pages}.",
                     "Trim older roles and repeated skills to fit the page limit.", line)]


def check_spelling(p: ParsedResume, cfg: ReviewConfig) -> list[Finding]:
    out = []
    for l in p.lines:
        if l.no in p.contact_lines:
            continue
        for wrong, right in find_misspellings(l.text):
            out.append(_finding(p, "tech_spelling", f"'{wrong}' should be written '{right}'.",
                                f"Use the official spelling: {right}.", l.no))
    return out


ALL_CHECKS = [check_sections, check_contact, check_bullet_metrics, check_weak_verbs, check_long_bullets,
              check_date_formats, check_gaps, check_first_person, check_length, check_spelling]


# ------------------------------------------------------------------- entry
def review_resume(parsed: ParsedResume, config: ReviewConfig | None = None,
                  jd_text: str | None = None, llm_reviewer=None) -> ReviewResult:
    cfg = config or ReviewConfig()
    findings: list[Finding] = []
    for check in ALL_CHECKS:
        findings.extend(check(parsed, cfg))

    deductions = []
    total = 0.0
    for rule in RULES.values():
        fs = [f for f in findings if f.rule == rule.id]
        if not fs:
            continue
        raw = sum(f.penalty for f in fs)
        applied = min(raw, rule.cap)
        total += applied
        deductions.append({"rule": rule.id, "title": rule.title, "count": len(fs), "penalty_each": rule.penalty,
                           "raw": raw, "cap": rule.cap, "applied": applied})
    score = max(0.0, round(100 - total, 1))

    summary = {
        "source": parsed.source_name,
        "type": parsed.source_type,
        "pages": parsed.pages,
        "pages_estimated": parsed.pages_estimated,
        "nlp_backend": parsed.nlp_backend,
        "sections_found": list(parsed.sections),
        "jobs": len(parsed.experience),
        "bullets_checked": len(parsed.bullets()),
        "skills_listed": len(parsed.skills),
        "contact_detected": sorted({c.kind for c in parsed.contact} | ({"name"} if parsed.name_line else set())),
    }
    result = ReviewResult(score, findings, deductions, summary)

    if jd_text:
        from .match import match_resume
        result.match = match_resume(parsed, jd_text).to_dict()
    if llm_reviewer is not None:
        result.llm = llm_reviewer.review(parsed.full_text(redact_contact=True), jd_text)
    log.info("review complete: score=%.1f findings=%d", score, len(findings))
    return result
