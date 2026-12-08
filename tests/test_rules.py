"""One focused test (positive + negative) per review rule, plus scoring."""

import pytest

from resume_reviewer import nlp
from resume_reviewer.parser import parse_resume
from resume_reviewer.review import RULES, ReviewConfig, review_resume

from conftest import GOOD_HEADER, SAMPLES, TODAY, make_parsed

BASE = GOOD_HEADER + [
    "Summary", "Analyst with 5 years of experience.",
    "Experience", "Data Analyst — Contoso | Jan 2020 – Present",
    "• Cut reporting time by 40% for 6 teams.",
    "Education", "B.Sc. Statistics — Example University | Sep 2015 – Apr 2019",
    "Skills", "Python, SQL",
    "Projects", "Forecast tool", "• Built a model with 7% error.",
]


def findings(lines, rule, **cfg_kw):
    p = make_parsed(lines, pages=cfg_kw.pop("pages", 1), source_type=cfg_kw.pop("source_type", "docx"),
                    page_of=cfg_kw.pop("page_of", None))
    r = review_resume(p, ReviewConfig(today=TODAY, **cfg_kw))
    return [f for f in r.findings if f.rule == rule], r


def test_clean_baseline_scores_100():
    _, r = findings(BASE, "none")
    assert r.findings == [] and r.score == 100


def test_missing_core_and_recommended_sections():
    lines = [l for l in BASE if l not in ("Education", "B.Sc. Statistics — Example University | Sep 2015 – Apr 2019",
                                          "Summary", "Analyst with 5 years of experience.")]
    core, r = findings(lines, "missing_section")
    rec = [f for f in r.findings if f.rule == "missing_recommended_section"]
    assert [f.message for f in core] == ["No 'Education' section heading was found."]
    assert [f.message for f in rec] == ["No 'Summary' section heading was found."]
    assert core[0].line is None and core[0].cite == "whole document"
    assert "Experience (L" in core[0].suggestion  # explains which headings were seen


def test_missing_contact_email():
    fs, _ = findings(["Taylor Example", "555-0100"] + BASE[2:], "missing_contact")
    assert len(fs) == 1 and fs[0].line == 1 and fs[0].end_line == 2
    assert fs[0].excerpt == "[contact line redacted]"
    assert findings(BASE, "missing_contact")[0] == []


@pytest.mark.parametrize("backend", ["spacy", "regex"])
def test_bullet_without_metric(backend):
    nlp.set_backend(backend)
    lines = BASE + ["• Improved onboarding documentation for new hires.", "• Trained twelve interns."]
    fs, _ = findings(lines, "bullet_no_metric")
    assert [f.excerpt for f in fs] == ["Improved onboarding documentation for new hires."]
    assert fs[0].line == len(lines) - 1


def test_weak_verbs():
    lines = BASE[:6] + ["• Responsible for 3 dashboards.", "• Helped migrate 20 jobs.", "• Led 4 launches."] + BASE[6:]
    fs, _ = findings(lines, "weak_verb")
    assert [f.line for f in fs] == [7, 8]
    assert "responsible for" in fs[0].message and "Owned" in fs[0].suggestion


def test_long_bullet_threshold_is_configurable():
    long = "• Built " + " ".join(["robust"] * 32) + " pipelines for 3 teams."
    fs, _ = findings(BASE + [long], "long_bullet")
    assert len(fs) == 1 and "words (limit 30)" in fs[0].message
    assert findings(BASE + [long], "long_bullet", long_bullet_words=60)[0] == []


def test_inconsistent_date_formats_cites_odd_lines():
    lines = BASE[:6] + ["Analyst — Globex | 03/2017 - 12/2019", "• Saved $2M."] + BASE[6:]
    fs, _ = findings(lines, "inconsistent_dates")
    assert len(fs) == 1 and fs[0].line == 7
    assert "MM/YYYY" in fs[0].message and "Mon YYYY" in fs[0].message


def test_year_after_certification_is_not_a_date_format_problem():
    fs, _ = findings(BASE + ["Certifications", "Cloud Practitioner (2023)"], "inconsistent_dates")
    assert fs == []


def test_employment_gap():
    lines = BASE[:6] + ["Junior Analyst — Globex | Jan 2017 – Jun 2018", "• Built 5 reports."] + BASE[6:]
    fs, _ = findings(lines, "employment_gap")
    assert len(fs) == 1 and fs[0].line == 6  # cites the role that starts after the gap
    assert "18-month gap" in fs[0].message
    assert findings(lines, "employment_gap", gap_months=24)[0] == []


def test_overlapping_roles_are_not_gaps():
    lines = BASE[:6] + ["Contractor — Globex | Jan 2015 – Dec 2021", "• Built 5 reports."] + BASE[6:]
    assert findings(lines, "employment_gap")[0] == []


@pytest.mark.parametrize("backend", ["spacy", "regex"])
def test_first_person(backend):
    nlp.set_backend(backend)
    lines = BASE[:3] + ["I am an analyst; my focus is SQL."] + BASE[4:] + ["• Tuned I/O for 3 servers."]
    fs, _ = findings(lines, "first_person")
    assert [f.line for f in fs] == [4]
    assert "I" in fs[0].message and "my" in fs[0].message


def test_about_me_heading_is_not_flagged():
    lines = BASE[:2] + ["About Me", "Analyst with 5 years of experience."] + BASE[4:]
    assert findings(lines, "first_person")[0] == []


def test_too_long_pdf_cites_first_line_on_page_three():
    lines = BASE + [f"• Delivered project {i} on time." for i in range(1, 7)]
    fs, _ = findings(lines, "too_long", pages=3, source_type="pdf", page_of=lambda i: 1 if i <= 16 else 3)
    assert len(fs) == 1 and fs[0].line == 17 and "3 pages" in fs[0].message
    assert findings(BASE, "too_long", pages=2, source_type="pdf")[0] == []


def test_too_long_docx_says_estimated():
    fs, _ = findings(BASE, "too_long", pages=3, source_type="docx")
    assert "estimated" in fs[0].message


def test_tech_spelling_but_not_urls_or_contact():
    lines = ["Taylor Example", "taylor@example.com | github.com/taylor-example"] + BASE[2:] + \
            ["• Wrote Pyhton and Javascript for 2 apps, see example.com/github."]
    fs, _ = findings(lines, "tech_spelling")
    assert sorted(f.message for f in fs) == ["'Javascript' should be written 'JavaScript'.",
                                            "'Pyhton' should be written 'Python'."]


def test_score_is_100_minus_capped_deductions(cfg):
    p = parse_resume(SAMPLES / "jordan_lee.docx")
    r = review_resume(p, cfg)
    for d in r.deductions:
        rule = RULES[d["rule"]]
        assert d["applied"] == min(d["count"] * rule.penalty, rule.cap)
    assert r.score == 100 - sum(d["applied"] for d in r.deductions)
    spelling = next(d for d in r.deductions if d["rule"] == "tech_spelling")
    assert spelling["raw"] > spelling["cap"] == spelling["applied"]  # cap actually bites


def test_every_finding_cites_a_line_or_explains_why_not(cfg):
    for name in ("alex_rivera", "jordan_lee", "sam_patel"):
        for ext in ("pdf", "docx"):
            r = review_resume(parse_resume(SAMPLES / f"{name}.{ext}"), cfg)
            for f in r.findings:
                if f.line is None:
                    assert f.rule in {"missing_section", "missing_recommended_section"}
                else:
                    assert f.excerpt and f.cite.startswith("L")


def test_sample_scores_rank_sensibly(cfg):
    scores = {n: review_resume(parse_resume(SAMPLES / f"{n}.pdf"), cfg).score
              for n in ("alex_rivera", "jordan_lee", "sam_patel")}
    assert scores["alex_rivera"] > scores["sam_patel"] > scores["jordan_lee"]
