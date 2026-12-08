"""Find, normalise and classify dates and date ranges in résumé lines."""

from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass

MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}
_MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
    r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
)
_YEAR = r"(?:19|20)\d{2}"
_TOKEN = (
    rf"(?:{_MONTH}\s+{_YEAR}"
    rf"|(?:0?[1-9]|1[0-2])/{_YEAR}"
    rf"|{_YEAR}-(?:0[1-9]|1[0-2])"
    rf"|(?:0?[1-9]|1[0-2])-{_YEAR}"
    rf"|{_YEAR}/(?:0[1-9]|1[0-2])"
    rf"|{_YEAR}"
    r"|present|current|now|today|ongoing)"
)
TOKEN_RE = re.compile(rf"(?<![\w/-])({_TOKEN})(?![\w/])", re.I)
RANGE_RE = re.compile(
    rf"(?<![\w/-])(?P<start>{_TOKEN})\s*(?:–|—|-|to|until|through|thru)\s*(?P<end>{_TOKEN})(?![\w/])",
    re.I,
)
PRESENT_WORDS = {"present", "current", "now", "today", "ongoing"}


@dataclass
class DateValue:
    raw: str
    normalized: str  # "YYYY-MM", "YYYY" or "present"
    style: str  # "Mon YYYY", "Month YYYY", "MM/YYYY", "YYYY-MM", "MM-YYYY", "YYYY/MM", "YYYY", "present"
    year: int | None
    month: int | None

    def key(self, as_end: bool, today: _dt.date) -> int:
        """Months since year 0, for arithmetic. Year-only dates widen to Jan/Dec."""
        if self.normalized == "present":
            return today.year * 12 + today.month
        month = self.month or (12 if as_end else 1)
        return self.year * 12 + month  # type: ignore[operator]


@dataclass
class DateRange:
    start: DateValue
    end: DateValue
    span: tuple[int, int]

    def months(self, today: _dt.date) -> int:
        return max(0, self.end.key(True, today) - self.start.key(False, today) + 1)


def parse_token(raw: str) -> DateValue:
    s = raw.strip()
    low = s.lower().rstrip(".")
    if low in PRESENT_WORDS:
        return DateValue(s, "present", "present", None, None)
    m = re.fullmatch(rf"({_MONTH})\s+({_YEAR})", s, re.I)
    if m:
        word = m.group(1).rstrip(".")
        lw = word.lower()
        month = MONTHS[lw[:3]]
        if lw in {"may", "june", "july"}:
            style = "Mon YYYY|Month YYYY"  # short and full spellings look alike
        elif len(lw) == 3 or lw == "sept":
            style = "Mon YYYY"
        else:
            style = "Month YYYY"
        year = int(m.group(2))
        return DateValue(s, f"{year:04d}-{month:02d}", style, year, month)
    for pattern, style, order in (
        (rf"(\d{{1,2}})/({_YEAR})", "MM/YYYY", "my"),
        (rf"({_YEAR})-(\d{{2}})", "YYYY-MM", "ym"),
        (rf"(\d{{1,2}})-({_YEAR})", "MM-YYYY", "my"),
        (rf"({_YEAR})/(\d{{2}})", "YYYY/MM", "ym"),
    ):
        m = re.fullmatch(pattern, s)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            month, year = (a, b) if order == "my" else (b, a)
            return DateValue(s, f"{year:04d}-{month:02d}", style, year, month)
    if re.fullmatch(_YEAR, s):
        return DateValue(s, s, "YYYY", int(s), None)
    raise ValueError(f"not a date: {raw!r}")


def find_ranges(text: str) -> list[DateRange]:
    out = []
    for m in RANGE_RE.finditer(text):
        start, end = parse_token(m.group("start")), parse_token(m.group("end"))
        if start.normalized == "present":
            continue
        out.append(DateRange(start, end, m.span()))
    return out


def find_dates(text: str) -> list[DateValue]:
    """All individual date tokens (including those inside ranges)."""
    return [parse_token(m.group(1)) for m in TOKEN_RE.finditer(text)]


def styles_compatible(a: str, b: str) -> bool:
    return bool(set(a.split("|")) & set(b.split("|")))


def human(d: DateValue) -> str:
    return "Present" if d.normalized == "present" else d.raw
