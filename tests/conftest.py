import datetime as dt
from pathlib import Path

import pytest

from resume_reviewer import nlp
from resume_reviewer.extract import Document, RawLine, _split_bullet
from resume_reviewer.parser import parse_resume
from resume_reviewer.review import ReviewConfig

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"
JD_PATH = SAMPLES / "job_description.txt"
TODAY = dt.date(2026, 12, 1)


def make_parsed(lines: list[str], pages: int = 1, source_type: str = "docx", page_of=None):
    """Build a ParsedResume from plain text lines (no file needed)."""
    raws = []
    for i, text in enumerate(lines, start=1):
        t, is_bullet = _split_bullet(text)
        raws.append(RawLine(i, page_of(i) if page_of else 1, t, is_bullet))
    doc = Document(raws, pages=pages, pages_estimated=source_type == "docx", source_type=source_type)
    return parse_resume(Path(f"synthetic.{source_type}"), document=doc)


GOOD_HEADER = ["Taylor Example", "taylor@example.com | 555-0100"]


@pytest.fixture
def cfg():
    return ReviewConfig(today=TODAY)


@pytest.fixture
def jd_text():
    return JD_PATH.read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def _restore_nlp_backend():
    yield
    try:
        nlp.set_backend("spacy")
    except RuntimeError:
        nlp.set_backend("regex")
