"""Job-description match: skill overlap plus TF-IDF cosine similarity.

match_score = 100 * (0.75 * weighted_skill_coverage + 0.25 * tfidf_cosine)
where required skills weigh 2 and preferred skills weigh 1. Every matched
skill cites the résumé line; every JD skill cites the JD line.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import asdict, dataclass, field

from .parser import ParsedResume
from .skills import find_skills

REQUIRED_HEADINGS = re.compile(r"^(requirements?|required|qualifications|must[- ]haves?|what you('ll)? bring|"
                               r"minimum qualifications|you have|skills required)\b", re.I)
PREFERRED_HEADINGS = re.compile(r"^(nice[- ]to[- ]haves?|preferred|bonus|desirable|preferred qualifications|"
                                r"pluses|good to have)\b", re.I)
OTHER_HEADINGS = re.compile(r"^(about (us|the role|the team)|responsibilities|what you('ll)? do|benefits|"
                            r"perks|how to apply|the role)\b", re.I)
PREFERRED_INLINE = re.compile(r"\b(preferred|nice to have|a plus|bonus|ideally)\b", re.I)

STOP_WORDS = set("""
a about above after again against all also am an and any are as at be because been before being below
between both but by can could did do does doing down during each etc few for from further had has have
having he her here hers him his how i if in into is it its itself just like may me more most my no nor
not of off on once only or other our ours out over own per same she should so some such than that the
their theirs them then there these they this those through to too under until up very was we were what
when where which while who whom why will with within would you your yours role team work working years
year experience strong ability etc using use including across new well able skills skill join looking
""".split())
WEIGHTS = {"required": 2.0, "preferred": 1.0}


@dataclass
class JDSkill:
    skill: str
    priority: str
    jd_line: int


@dataclass
class MatchResult:
    match_score: float
    skill_coverage: float
    weighted_skill_coverage: float
    tfidf_cosine: float
    tfidf_backend: str
    matched: list[dict] = field(default_factory=list)
    missing: list[dict] = field(default_factory=list)
    missing_keywords: list[dict] = field(default_factory=list)
    formula: str = "100 * (0.75 * weighted_skill_coverage + 0.25 * tfidf_cosine); required=2x, preferred=1x"

    def to_dict(self) -> dict:
        return asdict(self)


def extract_jd_skills(jd_text: str) -> list[JDSkill]:
    skills: dict[str, JDSkill] = {}
    mode = "required"
    for no, raw in enumerate(jd_text.splitlines(), start=1):
        line = raw.strip().lstrip("-*•").strip()
        if not line:
            continue
        head = line.rstrip(":")
        if len(head.split()) <= 5:
            if PREFERRED_HEADINGS.match(head):
                mode = "preferred"
                continue
            if REQUIRED_HEADINGS.match(head):
                mode = "required"
                continue
            if OTHER_HEADINGS.match(head):
                mode = "required"
        priority = "preferred" if mode == "preferred" or PREFERRED_INLINE.search(line) else "required"
        for hit in find_skills(line):
            existing = skills.get(hit.skill)
            if existing is None or (existing.priority == "preferred" and priority == "required"):
                skills[hit.skill] = JDSkill(hit.skill, priority, no)
    return list(skills.values())


# ------------------------------------------------------------------ TF-IDF
def _tokenize(text: str) -> list[str]:
    toks = re.findall(r"[a-z][a-z+#./-]*[a-z+#]|[a-z]", text.lower())
    toks = [t for t in toks if t not in STOP_WORDS and len(t) > 1]
    return toks + [f"{a} {b}" for a, b in zip(toks, toks[1:])]


def _tfidf_pure(docs: list[str]) -> tuple[list[dict[str, float]], float]:
    tfs = [Counter(_tokenize(d)) for d in docs]
    n = len(docs)
    df = Counter(t for tf in tfs for t in tf)
    vecs = []
    for tf in tfs:
        v = {t: (1 + math.log(c)) * (math.log((1 + n) / (1 + df[t])) + 1) for t, c in tf.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        vecs.append({t: x / norm for t, x in v.items()})
    cos = sum(vecs[0].get(t, 0.0) * x for t, x in vecs[1].items())
    return vecs, cos


def tfidf_similarity(a: str, b: str, backend: str = "auto") -> tuple[float, str, dict[str, float]]:
    """Cosine similarity of two texts; returns (cosine, backend, jd_term_weights)."""
    if backend in ("auto", "sklearn"):
        try:
            from sklearn.feature_extraction.text import TfidfVectorizer

            vec = TfidfVectorizer(tokenizer=_tokenize, lowercase=False, token_pattern=None,
                                  sublinear_tf=True, smooth_idf=True, norm="l2")
            m = vec.fit_transform([a, b])
            cos = float((m[0] @ m[1].T).toarray()[0][0])
            terms = vec.get_feature_names_out()
            row = m[1].toarray()[0]
            weights = {terms[i]: float(row[i]) for i in row.nonzero()[0]}
            return round(cos, 4), "scikit-learn", weights
        except ImportError:
            if backend == "sklearn":
                raise
    vecs, cos = _tfidf_pure([a, b])
    return round(cos, 4), "pure-python", vecs[1]


# -------------------------------------------------------------------- main
def match_resume(parsed: ParsedResume, jd_text: str, tfidf_backend: str = "auto") -> MatchResult:
    jd_skills = extract_jd_skills(jd_text)
    resume_skill_lines: dict[str, list[int]] = {}
    for l in parsed.lines:
        if l.no in parsed.contact_lines:
            continue
        for hit in find_skills(l.text):
            resume_skill_lines.setdefault(hit.skill, []).append(l.no)

    matched, missing = [], []
    total_w = got_w = 0.0
    for s in jd_skills:
        w = WEIGHTS[s.priority]
        total_w += w
        if s.skill in resume_skill_lines:
            got_w += w
            matched.append({"skill": s.skill, "priority": s.priority, "jd_line": s.jd_line,
                            "resume_lines": resume_skill_lines[s.skill][:5]})
        else:
            missing.append({"skill": s.skill, "priority": s.priority, "jd_line": s.jd_line})

    coverage = len(matched) / len(jd_skills) if jd_skills else 0.0
    weighted = got_w / total_w if total_w else 0.0
    resume_text = parsed.full_text(redact_contact=True)
    cos, backend, jd_weights = tfidf_similarity(resume_text, jd_text, tfidf_backend)

    resume_tokens = set(_tokenize(resume_text))
    skill_words = {w.lower() for s in jd_skills for w in s.skill.split()}
    jd_lines = jd_text.splitlines()
    gaps = []
    for term, wgt in sorted(jd_weights.items(), key=lambda kv: -kv[1]):
        if term in resume_tokens or " " in term or term in skill_words or len(term) < 3:
            continue
        line = next((i for i, t in enumerate(jd_lines, 1) if re.search(rf"\b{re.escape(term)}\b", t, re.I)), None)
        gaps.append({"term": term, "weight": round(wgt, 4), "jd_line": line})
        if len(gaps) == 10:
            break

    score = round(100 * (0.75 * weighted + 0.25 * cos), 1)
    return MatchResult(score, round(coverage, 4), round(weighted, 4), cos, backend, matched, missing, gaps)
