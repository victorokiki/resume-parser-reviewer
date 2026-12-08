"""Light NLP layer: spaCy's blank English tokenizer when available, regex otherwise.

No pretrained model is needed (or downloaded). ``spacy.blank("en")`` gives a
rule-based tokenizer plus ``like_num`` lexical attributes, which is all the
reviewer uses. If spaCy is missing or fails to import, a regex tokenizer with
the same interface takes over, so behaviour degrades gracefully.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

NUMBER_WORDS = {
    "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
    "eleven", "twelve", "fifteen", "twenty", "thirty", "fifty", "hundred",
    "hundreds", "thousand", "thousands", "million", "millions", "billion",
    "dozen", "dozens", "double", "doubled", "triple", "tripled", "half", "halved",
}
_TOKEN_RE = re.compile(r"[A-Za-z]+(?:'[a-z]+)?|\d+(?:[.,]\d+)*%?|[$€£%]|[^\sA-Za-z\d]")

_backend_name = "regex"
_nlp = None


@dataclass
class Tok:
    text: str
    like_num: bool
    is_punct: bool


def _init_spacy() -> None:
    global _nlp, _backend_name
    try:
        import spacy

        _nlp = spacy.blank("en")
        _backend_name = "spacy-blank-en"
    except Exception:  # ImportError, or a broken install on a new Python
        _nlp = None
        _backend_name = "regex"


_init_spacy()


def backend() -> str:
    return _backend_name


def set_backend(name: str) -> None:
    """Force a backend ('spacy' or 'regex'); used by tests and the --nlp flag."""
    global _nlp, _backend_name
    if name == "regex":
        _nlp = None
        _backend_name = "regex"
    elif name == "spacy":
        _init_spacy()
        if _nlp is None:
            raise RuntimeError("spaCy is not available in this environment")
    else:
        raise ValueError(name)


def tokens(text: str) -> list[Tok]:
    if _nlp is not None:
        return [Tok(t.text, bool(t.like_num), bool(t.is_punct)) for t in _nlp.make_doc(text)]
    out = []
    for m in _TOKEN_RE.finditer(text):
        t = m.group(0)
        like_num = bool(re.fullmatch(r"\d+(?:[.,]\d+)*%?", t)) or t.lower() in NUMBER_WORDS
        out.append(Tok(t, like_num, not any(c.isalnum() for c in t)))
    return out


def words(text: str) -> list[str]:
    return [t.text for t in tokens(text) if not t.is_punct]


def has_quantity(text: str) -> bool:
    """True if a line contains a number, percentage, money or a number word."""
    if re.search(r"\d|[$€£%]", text):
        return True
    for t in tokens(text):
        low = t.text.lower()
        if low == "one":  # "one of the..." is not a result
            continue
        if t.like_num or low in NUMBER_WORDS:
            return True
    return False
