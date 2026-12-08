import pytest

from resume_reviewer.match import extract_jd_skills, match_resume, tfidf_similarity
from resume_reviewer.parser import parse_resume

from conftest import SAMPLES


def test_jd_skill_extraction_priorities_and_lines(jd_text):
    skills = {s.skill: (s.priority, s.jd_line) for s in extract_jd_skills(jd_text)}
    assert skills["SQL"] == ("required", 9)
    assert skills["Power BI"] == ("required", 7)
    assert skills["Excel"] == ("required", 16)
    assert skills["dbt"] == ("preferred", 21)
    assert skills["Looker"] == ("preferred", 23)
    assert skills["AWS"] == ("preferred", 22)


def test_inline_preferred_marker():
    skills = {s.skill: s.priority for s in extract_jd_skills("Must know SQL.\nDocker is a plus.")}
    assert skills == {"SQL": "required", "Docker": "preferred"}


@pytest.mark.parametrize("ext", ["pdf", "docx"])
def test_alex_matches_most_skills(ext, jd_text):
    m = match_resume(parse_resume(SAMPLES / f"alex_rivera.{ext}"), jd_text)
    missing = {s["skill"] for s in m.missing}
    assert missing == {"Stakeholder Communication", "BigQuery", "dbt", "AWS", "Looker"}
    matched = {s["skill"]: s for s in m.matched}
    assert {"SQL", "Python", "Power BI", "Tableau", "A/B Testing", "Snowflake", "Airflow"} <= set(matched)
    assert all(s["resume_lines"] for s in m.matched)  # every match cites résumé lines
    assert m.weighted_skill_coverage > m.skill_coverage  # misses are mostly 'preferred'


def test_jordan_misspelled_python_does_not_count(jd_text):
    m = match_resume(parse_resume(SAMPLES / "jordan_lee.pdf"), jd_text)
    assert "Python" in {s["skill"] for s in m.missing}
    assert m.match_score < 25


def test_match_score_formula(jd_text):
    m = match_resume(parse_resume(SAMPLES / "sam_patel.docx"), jd_text)
    assert m.match_score == round(100 * (0.75 * m.weighted_skill_coverage + 0.25 * m.tfidf_cosine), 1)


def test_ranking_against_data_analyst_jd(jd_text):
    s = {n: match_resume(parse_resume(SAMPLES / f"{n}.pdf"), jd_text).match_score
         for n in ("alex_rivera", "jordan_lee", "sam_patel")}
    assert s["alex_rivera"] > s["sam_patel"] > s["jordan_lee"]


@pytest.mark.parametrize("backend", ["sklearn", "pure"])
def test_tfidf_bounds(backend):
    text = "python sql dashboards forecasting stakeholders"
    same, used, _ = tfidf_similarity(text, text, backend)
    assert same == pytest.approx(1.0, abs=1e-3)
    assert used == ("scikit-learn" if backend == "sklearn" else "pure-python")
    none, _, _ = tfidf_similarity("python sql pipelines", "gardening pottery baking", backend)
    assert none == 0.0


def test_tfidf_backends_roughly_agree():
    a = "Data analyst building dashboards in Power BI with SQL and Python forecasting."
    b = "We need a data analyst with SQL, Python and Power BI dashboards experience."
    sk, _, _ = tfidf_similarity(a, b, "sklearn")
    pure, _, _ = tfidf_similarity(a, b, "pure")
    assert sk == pytest.approx(pure, abs=0.02)


def test_missing_keywords_cite_jd_lines(jd_text):
    m = match_resume(parse_resume(SAMPLES / "alex_rivera.pdf"), jd_text)
    lines = jd_text.splitlines()
    for k in m.missing_keywords:
        assert k["jd_line"] and k["term"] in lines[k["jd_line"] - 1].lower()
