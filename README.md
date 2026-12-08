# Résumé Parser & Reviewer (offline)

A résumé parser and reviewer that runs fully offline with no paid API.

- **Parse** PDF and DOCX résumés into structured JSON. Output covers the contact block (detected, masked by default, never logged), sections (summary, experience, education, skills, projects, certifications), job entries (title, employer, location, dates), education entries, a skills list and normalised dates.
- **Review** with rule-based checks and an **explainable 0-100 score**. Every finding cites the line, or line range, it came from.
- **Match** against a job description using skill overlap plus TF-IDF cosine similarity. The output lists matched and missing skills with line citations on both sides.
- **Optional LLM review** (Claude, `claude-opus-5-5`) sits behind an interface that is **off by default**. It is never required and never called in tests.
- **CLI** (`parse`, `review`, `match`, `serve`) and a small **FastAPI + HTML** web UI. Output is JSON, Markdown or HTML.

All sample résumés in `samples/` are **fictional**. They use invented names, `example.com` emails, 555-01xx phone numbers, "Example University" / "Sample Polytechnic" schools and stock fictional company names.

## Quick start (Windows, Python 3.14)

```powershell
cd resume-parser-reviewer
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m pip install -e .

# parse -> JSON (contact values masked unless --show-contact)
.venv\Scripts\python -m resume_reviewer parse samples\alex_rivera.pdf

# review -> Markdown (also --format json | html), optionally against a JD
.venv\Scripts\python -m resume_reviewer review samples\jordan_lee.docx --jd samples\job_description.txt

# match only
.venv\Scripts\python -m resume_reviewer match samples\sam_patel.pdf --jd samples\job_description.txt --format json

# local web UI at http://127.0.0.1:8000  (upload form + JSON API at /api/parse, /api/review, /api/match)
.venv\Scripts\python -m resume_reviewer serve

# tests
.venv\Scripts\python -m pytest -q
```

After `pip install -e .`, the same commands are also available as `resume-reviewer ...`.
To regenerate the sample DOCX/PDF files, run `.venv\Scripts\python scripts\make_samples.py`.

`uv` was not installed on the build machine, so the setup uses a plain `venv`. With `uv` installed, `uv venv` and `uv pip install -r requirements.txt` work the same way.

## How it works

| Stage | Module | Approach |
|---|---|---|
| Extract | `extract.py` | **pdfplumber** gives text lines with x-positions; pypdf is the fallback. **python-docx** reads paragraphs and tables in document order. Word list styles and `•`, `-`, `(cid:N)` glyphs mark bullets. |
| Lines | `parser.py` | Wrapped PDF bullet lines are re-joined using indentation, so a long bullet is cited as e.g. `L9-11`. |
| Sections | `sections.py` | Heading aliases (e.g. "About Me" → summary, "Licenses & Certifications" → certifications). |
| Dates | `dates.py` | Accepts `Jan 2021`, `January 2021`, `03/2021`, `2021-03`, `2021`, `Present`. Normalises to `YYYY-MM` / `YYYY` / `present` and records the style for the consistency rule. |
| Entries | `parser.py` | Splits title/employer on `—`, `\|`, ` - `, ` at `, `,`, using job-title keywords to decide which side is the title. Handles title-line + date-line layouts. |
| Skills | `skills.py` | A curated vocabulary of 84 skills with aliases and boundary-aware matching. Short or common words (R, Go, Excel) match case-sensitively. |
| NLP | `nlp.py` | **spaCy 3.8** `spacy.blank("en")` tokenizer (`like_num`, punctuation) if installed. A regex tokenizer with the same interface takes over otherwise. No pretrained model is needed or downloaded. |
| Match | `match.py` | Skill overlap (required ×2, preferred ×1, inferred from JD headings like "Requirements" / "Nice to have") plus TF-IDF cosine. Uses **scikit-learn** if installed, otherwise an equivalent pure-Python implementation. |

On Python 3.14.7, `spacy 3.8.18` and `scikit-learn 1.9.1` both installed from wheels and are used by default. Both are optional: `--nlp regex` forces the fallback tokenizer, and the tests run the rules under both backends.

### Review rules and scoring

Score = 100 minus the sum of per-rule deductions. Each rule has a penalty per finding and a **cap**, so one noisy rule can't sink the score. The report prints the arithmetic.

| Rule | Per finding | Cap | What it checks |
|---|---|---|---|
| Missing core section | 8 | 24 | Experience, Education, Skills headings |
| Missing recommended section | 3 | 6 | Summary, Projects |
| No email address | 5 | 5 | email in the header block |
| Bullet without a number/result | 2 | 14 | digits, %, $, number words ("twelve", "doubled") |
| Weak opening | 2 | 10 | "Responsible for", "Helped", "Worked on", "Assisted", "Utilized", ... |
| Overly long bullet | 1 | 5 | > 30 words (`--long-bullet-words`) |
| Inconsistent date formats | 4 | 4 | mixed styles among Experience/Education dates |
| Employment gap | 3 | 9 | > 6 months between roles, overlap-aware (`--gap-months`) |
| First-person pronoun | 1 | 5 | I / me / my (not headings, not "I/O") |
| Too long | 5 | 5 | > 2 pages (`--max-pages`). PDF pages are exact; DOCX pages are **estimated** at about 450 words per page. |
| Misspelled tech term | 1 | 5 | e.g. Javascript→JavaScript, Pyhton→Python, Github→GitHub (skips URLs and contact lines) |

Missing-section findings have no single source line. They cite "whole document" and list the headings that *were* detected, with their line numbers.

Match score = `100 × (0.75 × weighted_skill_coverage + 0.25 × tfidf_cosine)`.

## Example output (generated by this repo)

The full files are in `examples/`. Scores for the three fictional PDFs reviewed against `samples/job_description.txt`:

| Sample | Review score | JD match score |
|---|---|---|
| `alex_rivera.pdf` (data analyst, quantified bullets) | 98.0 | 64.4 |
| `sam_patel.pdf` (ML engineer) | 93.0 | 26.5 |
| `jordan_lee.pdf` (weak on purpose) | 53.0 | 10.6 |

Excerpt from `examples/jordan_lee.review.md`:

```markdown
# Résumé review: jordan_lee.pdf

**Score: 53.0 / 100**

| Rule | Findings | Penalty each | Raw | Cap | Deducted |
|---|---|---|---|---|---|
| Missing core section | 1 | 8 | 8 | 24 | -8 |
| Bullet without a number or result | 7 | 2 | 14 | 14 | -14 |
| Weak or passive opening | 5 | 2 | 10 | 10 | -10 |
| Overly long bullet | 1 | 1 | 1 | 5 | -1 |
| Inconsistent date formats | 1 | 4 | 4 | 4 | -4 |
| Employment gap over threshold | 1 | 3 | 3 | 9 | -3 |
| First-person pronoun | 2 | 1 | 2 | 5 | -2 |
| Misspelled tech term | 8 | 1 | 8 | 5 | -5 |

100 - 47 = **53.0**

### Employment gap over threshold (1)

- **L6** - "Web Developer, Initech Solutions 03/2021 - Present"
  20-month gap between 'Junior Developer' (ended Jun 2019) and 'Web Developer' (started 03/2021).

### First-person pronoun (2)

- **L4** - "I am a hard-working developer who loves to code. My goal is to join a company where I can grow."
  First-person pronoun(s): I, My. _Drop pronouns; résumé bullets are implied first person._
```

Excerpt from `examples/sam_patel.review.md` (match section):

```markdown
**Match score: 26.5 / 100** (skill coverage 33%, weighted 33%, TF-IDF cosine 0.060 via scikit-learn)

| Skill | Priority | JD line | Résumé lines |
|---|---|---|---|
| Tableau | required | L7 | L18 |
| Python | required | L9 | L23 |
| AWS | preferred | L22 | L4, L8, L23, L29 |
```

Parsed job entry (`parse samples/jordan_lee.pdf`):

```json
{
  "title": "Junior Developer", "employer": "Globex Corporation", "location": null,
  "start": "2018-01", "end": "2019-06", "start_raw": "Jan 2018", "end_raw": "Jun 2019",
  "line": 12,
  "bullets": [{"line": 14, "text": "Assisted senior developers with testing."}, ...]
}
```

## Privacy

- Contact details (name, email, phone, URLs) are detected so the reviewer can check they exist. In JSON they are **masked by default** (`a***@example.com`, `[redacted]`). `--show-contact` reveals them, locally only.
- The app logs counts only (pages, lines, sections, score), never line text or contact values. The `pdfminer`/`pdfplumber`/`pypdf` loggers are pinned to WARNING because pdfminer's DEBUG output contains raw PDF text. A test enforces this.
- Findings that point at a contact line show `[contact line redacted]` instead of the text.
- The web UI writes each upload to a temp file, parses it and deletes it straight away. It binds to `127.0.0.1` by default.
- `.gitignore` excludes `private/` and `uploads/` so real résumés don't get committed by accident.

## Optional LLM review (off by default)

```powershell
.venv\Scripts\python -m pip install anthropic
$env:ANTHROPIC_API_KEY = "..."   # set in your own shell; never commit it
.venv\Scripts\python -m resume_reviewer review samples\alex_rivera.pdf --llm
```

The LLM review runs only when **all** of the following hold: `--llm` is passed, `ANTHROPIC_API_KEY` is set, and the `anthropic` package is installed. In every other case the report says why it was skipped. It uses model `claude-opus-5-5` with server-side refusal fallback. Contact lines are removed from the text before sending, and the key is never printed, logged or returned. Tests use a fake client and patch `anthropic.Anthropic` to raise if it's ever constructed.

## Limits

- **Rule-based and English-only.** Section aliases, weak-verb lists, pronouns and date patterns are English.
- **Layout assumptions.** It works best on single-column résumés. Multi-column PDFs, text in images (scans; there is no OCR), headers/footers and tables used for layout can scramble line order.
- **Fixed skill vocabulary.** It's 84 hand-picked tech/data skills, and unknown skills are missed by both the extractor and the matcher. "Dashboards" counts as Data Visualization, which may be generous.
- **Heuristic job parsing.** Unusual title/employer layouts may be split wrongly. Year-only dates are widened to Jan/Dec for gap maths.
- **DOCX page count is an estimate.**
- **TF-IDF on two documents** has a tiny IDF base, so treat the cosine as a rough lexical-overlap signal, not a semantic score.
- The score is a writing-quality heuristic, **not** a prediction of hiring outcomes, and it shouldn't be used to screen candidates.
- The optional LLM path has been checked against the installed `anthropic` SDK's method signature but **has not been run against the live API**.

## Project layout

```
src/resume_reviewer/   extract, nlp, dates, sections, skills, parser, review, match, llm, report, cli, web
samples/               3 fictional résumés (DOCX + PDF) + a sample job description
scripts/make_samples.py  regenerates the samples
examples/              outputs generated by the CLI from the samples
tests/                 pytest suite (parsing, every rule, matching, LLM gating, CLI, web, privacy)
```

## Licence

Code: MIT, see [LICENSE](LICENSE).
