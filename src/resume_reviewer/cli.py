"""Command line: ``resume-reviewer parse|review|match|serve``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import nlp
from .llm import get_llm_reviewer
from .match import match_resume
from .parser import parse_resume
from .report import match_only_markdown, parse_markdown, review_html, review_markdown
from .review import ReviewConfig, review_resume


def _emit(text: str, out: str | None) -> None:
    if out:
        Path(out).write_text(text, encoding="utf-8")
        print(f"wrote {out}", file=sys.stderr)
    else:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        print(text)


def _read_jd(path: str | None) -> str | None:
    return Path(path).read_text(encoding="utf-8") if path else None


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="resume-reviewer", description="Offline résumé parser and reviewer.")
    p.add_argument("--nlp", choices=["auto", "spacy", "regex"], default="auto",
                   help="tokenizer backend (default: spaCy if installed, else regex)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("parse", help="parse a PDF/DOCX résumé into JSON")
    sp.add_argument("file")
    sp.add_argument("--format", choices=["json", "md"], default="json")
    sp.add_argument("--show-contact", action="store_true",
                    help="include unmasked contact details in the output (off by default)")
    sp.add_argument("-o", "--out")

    sr = sub.add_parser("review", help="rule-based review with an explainable score")
    sr.add_argument("file")
    sr.add_argument("--jd", help="optional job description (.txt) to match against")
    sr.add_argument("--format", choices=["json", "md", "html"], default="md")
    sr.add_argument("--long-bullet-words", type=int, default=30)
    sr.add_argument("--gap-months", type=int, default=6)
    sr.add_argument("--max-pages", type=int, default=2)
    sr.add_argument("--llm", action="store_true",
                    help="also ask Claude for feedback (needs ANTHROPIC_API_KEY; off by default)")
    sr.add_argument("-o", "--out")

    sm = sub.add_parser("match", help="match a résumé against a job description")
    sm.add_argument("file")
    sm.add_argument("--jd", required=True)
    sm.add_argument("--format", choices=["json", "md"], default="md")
    sm.add_argument("-o", "--out")

    sv = sub.add_parser("serve", help="run the local web UI")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8000)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.nlp != "auto":
        nlp.set_backend(args.nlp)

    if args.cmd == "serve":
        import uvicorn

        uvicorn.run("resume_reviewer.web:app", host=args.host, port=args.port)
        return 0

    parsed = parse_resume(args.file)

    if args.cmd == "parse":
        d = parsed.to_dict(include_contact=args.show_contact)
        _emit(json.dumps(d, indent=2, ensure_ascii=False) if args.format == "json" else parse_markdown(d), args.out)
    elif args.cmd == "review":
        cfg = ReviewConfig(long_bullet_words=args.long_bullet_words, gap_months=args.gap_months,
                           max_pages=args.max_pages)
        reviewer = get_llm_reviewer(enabled=args.llm) if args.llm else None
        result = review_resume(parsed, cfg, jd_text=_read_jd(args.jd), llm_reviewer=reviewer)
        if args.format == "json":
            _emit(json.dumps(result.to_dict(), indent=2, ensure_ascii=False), args.out)
        elif args.format == "html":
            _emit(review_html(result), args.out)
        else:
            _emit(review_markdown(result), args.out)
    elif args.cmd == "match":
        m = match_resume(parsed, _read_jd(args.jd) or "").to_dict()
        _emit(json.dumps(m, indent=2, ensure_ascii=False) if args.format == "json"
              else match_only_markdown(m, parsed.source_name), args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
