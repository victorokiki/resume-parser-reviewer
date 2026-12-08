import json

import pytest

from resume_reviewer.dates import find_dates, find_ranges, parse_token
from resume_reviewer.extract import UnsupportedFileError, load_document
from resume_reviewer.parser import parse_resume
from resume_reviewer.sections import detect_heading

from conftest import SAMPLES, make_parsed

EXPECTED = {
    "alex_rivera": {
        "sections": {"summary", "experience", "education", "skills", "projects", "certifications"},
        "jobs": [("Senior Data Analyst", "Northwind Analytics", "2021-01", "present", 4),
                 ("Data Analyst", "Contoso Retail", "2018-06", "2020-12", 3),
                 ("Junior Data Analyst", "Fabrikam Logistics", "2016-07", "2018-05", 2)],
        "education": [("B.Sc. in Statistics", "Example University", "2012-09", "2016-04")],
        "skills_include": {"Python", "SQL", "Power BI", "A/B Testing", "scikit-learn", "SQL Server"},
        "contact": {"email", "phone", "website"},
    },
    "jordan_lee": {
        "sections": {"summary", "experience", "skills", "projects"},
        "jobs": [("Web Developer", "Initech Solutions", "2021-03", "present", 3),
                 ("Junior Developer", "Globex Corporation", "2018-01", "2019-06", 3)],
        "education": [],
        "skills_include": {"JavaScript", "React", "Node.js", "Pyhton", "GitHub", "SQL"},
        "contact": {"email", "phone"},
    },
    "sam_patel": {
        "sections": {"summary", "experience", "education", "skills", "projects", "certifications"},
        "jobs": [("Machine Learning Engineer", "Globex Corp", "2022", "present", 4),
                 ("Data Scientist", "Initech", "2019", "2021", 3)],
        "education": [("M.Sc. Computer Science", "Sample Polytechnic", "2017", "2019"),
                      ("B.Eng. Software Engineering", "Example University", "2013", "2017")],
        "skills_include": {"PyTorch", "TensorFlow", "Kubernetes", "CI/CD", "AWS"},
        "contact": {"email", "phone", "website"},
    },
}
CASES = [(name, ext) for name in EXPECTED for ext in ("pdf", "docx")]


@pytest.mark.parametrize("name,ext", CASES)
def test_sample_sections(name, ext):
    p = parse_resume(SAMPLES / f"{name}.{ext}")
    assert set(p.sections) == EXPECTED[name]["sections"]
    assert p.source_type == ext


@pytest.mark.parametrize("name,ext", CASES)
def test_sample_jobs(name, ext):
    p = parse_resume(SAMPLES / f"{name}.{ext}")
    got = [(j.title, j.employer, j.start, j.end, len(j.bullets)) for j in p.experience]
    assert got == EXPECTED[name]["jobs"]
    for j in p.experience:
        assert j.line > 0 and all(b["line"] > j.line for b in j.bullets)


@pytest.mark.parametrize("name,ext", CASES)
def test_sample_education(name, ext):
    p = parse_resume(SAMPLES / f"{name}.{ext}")
    assert [(e.degree, e.institution, e.start, e.end) for e in p.education] == EXPECTED[name]["education"]


@pytest.mark.parametrize("name,ext", CASES)
def test_sample_skills(name, ext):
    p = parse_resume(SAMPLES / f"{name}.{ext}")
    names = {s["name"] for s in p.skills}
    assert EXPECTED[name]["skills_include"] <= names
    assert all(isinstance(s["line"], int) for s in p.skills)


@pytest.mark.parametrize("name,ext", CASES)
def test_sample_contact_detected_but_masked(name, ext):
    p = parse_resume(SAMPLES / f"{name}.{ext}")
    assert {c.kind for c in p.contact} == EXPECTED[name]["contact"]
    assert p.name_line == 1
    d = p.to_dict()
    blob = json.dumps(d)
    first = name.split("_")[0]
    assert f"{first}." not in blob  # e.g. "alex.rivera@example.com" never appears
    assert d["contact"]["email"]["value"].startswith(first[0] + "***@")
    assert d["contact"]["name"]["value"] == "[redacted]"
    full = p.to_dict(include_contact=True)
    assert full["contact"]["email"]["value"] == f"{name.replace('_', '.')}@example.com"


@pytest.mark.parametrize("name", list(EXPECTED))
def test_pdf_and_docx_agree(name):
    a = parse_resume(SAMPLES / f"{name}.pdf")
    b = parse_resume(SAMPLES / f"{name}.docx")
    assert [(j.title, j.employer, j.start, j.end) for j in a.experience] == \
           [(j.title, j.employer, j.start, j.end) for j in b.experience]
    assert [s["name"] for s in a.skills] == [s["name"] for s in b.skills]


def test_wrapped_pdf_bullet_is_joined_with_line_range():
    p = parse_resume(SAMPLES / "jordan_lee.pdf")
    long = [l for l in p.lines if l.text.startswith("Worked on a REST API")][0]
    assert long.is_bullet and long.end_no > long.no
    assert long.text.endswith("used across departments.")


def test_docx_pages_are_estimated_pdf_pages_are_exact():
    assert parse_resume(SAMPLES / "alex_rivera.docx").pages_estimated is True
    pdf = parse_resume(SAMPLES / "alex_rivera.pdf")
    assert pdf.pages_estimated is False and pdf.pages == 1


def test_pdf_without_unicode_map_still_parses(tmp_path):
    """Standard Type1 fonts give '(cid:127)' bullets and U+FFFD dashes."""
    from reportlab.lib.pagesizes import LETTER
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph, SimpleDocTemplate

    st = ParagraphStyle("b", fontName="Helvetica", fontSize=10, leading=13, leftIndent=14, bulletIndent=4)
    story = [Paragraph("Experience", st), Paragraph("Analyst — Contoso | 2019 – 2021", st),
             Paragraph("Cut costs by 10% across 3 sites.", st, bulletText="•"),
             Paragraph("Skills", st), Paragraph("Python, SQL", st)]
    path = tmp_path / "helvetica.pdf"
    SimpleDocTemplate(str(path), pagesize=LETTER).build(story)
    p = parse_resume(path)
    assert [(j.title, j.employer, j.start, j.end, len(j.bullets)) for j in p.experience] == \
           [("Analyst", "Contoso", "2019", "2021", 1)]


def test_unsupported_file_type(tmp_path):
    f = tmp_path / "cv.txt"
    f.write_text("hello")
    with pytest.raises(UnsupportedFileError):
        load_document(f)


@pytest.mark.parametrize("raw,norm,style", [
    ("Jan 2021", "2021-01", "Mon YYYY"), ("January 2021", "2021-01", "Month YYYY"),
    ("Sept. 2019", "2019-09", "Mon YYYY"), ("03/2021", "2021-03", "MM/YYYY"),
    ("2020-07", "2020-07", "YYYY-MM"), ("2019", "2019", "YYYY"), ("Present", "present", "present"),
    ("May 2020", "2020-05", "Mon YYYY|Month YYYY"),
])
def test_date_normalisation(raw, norm, style):
    d = parse_token(raw)
    assert (d.normalized, d.style) == (norm, style)


def test_date_ranges_and_tokens():
    r = find_ranges("Data Analyst | Jun 2018 – Dec 2020")[0]
    assert (r.start.normalized, r.end.normalized) == ("2018-06", "2020-12")
    r = find_ranges("Globex 2016-2018")[0]
    assert (r.start.normalized, r.end.normalized) == ("2016", "2018")
    assert [d.normalized for d in find_dates("since 2020-03, ID 123456")] == ["2020-03"]


@pytest.mark.parametrize("text,expected", [
    ("EXPERIENCE", "experience"), ("Work Experience:", "experience"), ("Skills & Tools", "skills"),
    ("About Me", "summary"), ("Licenses & Certifications", "certifications"),
    ("Built a dashboard for experience teams", None),
])
def test_heading_detection(text, expected):
    assert detect_heading(text) == expected


def test_title_line_then_employer_line():
    p = make_parsed(["Experience", "Backend Developer", "Fabrikam", "Jan 2020 – Mar 2022", "• Shipped 4 APIs."])
    j = p.experience[0]
    assert (j.title, j.employer, j.start, j.end) == ("Backend Developer", "Fabrikam", "2020-01", "2022-03")
