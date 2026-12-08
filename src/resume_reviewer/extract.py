"""Turn a PDF or DOCX file into an ordered list of text lines.

Each line keeps its 1-based line number and page so every later finding can
cite where it came from. Nothing here logs line text.
"""

from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

# pdfminer's DEBUG output includes raw PDF text operands (i.e. résumé content and
# contact details). Keep third-party PDF loggers at WARNING even if the root
# logger is set to DEBUG, so personal data never reaches log files.
for _name in ("pdfminer", "pdfplumber", "pypdf"):
    logging.getLogger(_name).setLevel(logging.WARNING)

# "(cid:127)" etc. is how pdfminer reports bullet glyphs from fonts without a Unicode map
BULLET_RE = re.compile(r"^\s*([•●▪■◦‣·*]|\(cid:\d+\)|-(?=\s)|–(?=\s))\s*")
WORDS_PER_PAGE_ESTIMATE = 450  # used for DOCX, which has no fixed pagination


@dataclass
class RawLine:
    no: int
    page: int
    text: str
    is_bullet: bool = False
    x0: float | None = None  # left edge in PDF points (None for DOCX)


@dataclass
class Document:
    lines: list[RawLine] = field(default_factory=list)
    pages: int = 1
    pages_estimated: bool = False
    source_type: str = ""

    @property
    def word_count(self) -> int:
        return sum(len(l.text.split()) for l in self.lines)


class UnsupportedFileError(ValueError):
    pass


def _clean(text: str) -> str:
    text = text.replace(" ", " ").replace("\t", " ")
    # an unmapped glyph standing alone or between two dates is almost always a dash
    text = re.sub(r"(?<=\d)\s*�\s*(?=\d|[A-Za-z])|(?<=\s)�(?=\s)", " – ", text)
    return re.sub(r"\s{2,}", "  ", text).strip()


def _split_bullet(text: str) -> tuple[str, bool]:
    m = BULLET_RE.match(text)
    if m:
        return text[m.end():].strip(), True
    return text, False


def load_document(path: str | Path) -> Document:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _from_pdf(path)
    if suffix == ".docx":
        return _from_docx(path)
    raise UnsupportedFileError(f"Unsupported file type '{suffix}'. Use .pdf or .docx.")


# --------------------------------------------------------------------- PDF
def _from_pdf(path: Path) -> Document:
    doc = Document(source_type="pdf")
    try:
        import pdfplumber
    except ImportError:  # pragma: no cover - pdfplumber is a hard dependency
        return _from_pdf_pypdf(path)

    n = 0
    with pdfplumber.open(str(path)) as pdf:
        doc.pages = len(pdf.pages) or 1
        for page_no, page in enumerate(pdf.pages, start=1):
            for item in page.extract_text_lines(layout=False, strip=True, return_chars=False):
                text = _clean(item.get("text", ""))
                if not text:
                    continue
                text, is_bullet = _split_bullet(text)
                if not text:
                    continue
                n += 1
                doc.lines.append(RawLine(n, page_no, text, is_bullet, float(item.get("x0", 0.0))))
    if not doc.lines:  # e.g. pdfplumber found no text layer; try pypdf before giving up
        return _from_pdf_pypdf(path)
    return doc


def _from_pdf_pypdf(path: Path) -> Document:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    doc = Document(source_type="pdf", pages=len(reader.pages) or 1)
    n = 0
    for page_no, page in enumerate(reader.pages, start=1):
        for raw in (page.extract_text() or "").splitlines():
            text = _clean(raw)
            if not text:
                continue
            text, is_bullet = _split_bullet(text)
            n += 1
            doc.lines.append(RawLine(n, page_no, text, is_bullet))
    return doc


# -------------------------------------------------------------------- DOCX
def _from_docx(path: Path) -> Document:
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    d = docx.Document(str(path))
    doc = Document(source_type="docx", pages_estimated=True)
    page_breaks = 0
    n = 0

    def add_paragraph(p: Paragraph) -> None:
        nonlocal n, page_breaks
        xml = p._p.xml
        page_breaks += xml.count('w:type="page"')
        style = (p.style.name if p.style is not None else "") or ""
        has_numbering = "<w:numPr>" in xml
        for raw in p.text.splitlines():
            text = _clean(raw)
            if not text:
                continue
            text, is_bullet = _split_bullet(text)
            is_bullet = is_bullet or "List" in style or has_numbering
            n += 1
            doc.lines.append(RawLine(n, 1, text, is_bullet))

    body = d.element.body
    for child in body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            add_paragraph(Paragraph(child, d))
        elif tag == "tbl":
            for row in Table(child, d).rows:
                for cell in row.cells:
                    for p in cell.paragraphs:
                        add_paragraph(p)

    estimate = max(1, math.ceil(doc.word_count / WORDS_PER_PAGE_ESTIMATE))
    doc.pages = max(estimate, page_breaks + 1)
    return doc
