"""Readable Markdown and HTML reports."""

from __future__ import annotations

import html

from .review import RULES, ReviewResult


def _md_escape(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def match_markdown(m: dict) -> list[str]:
    out = ["## Job-description match", "",
           f"**Match score: {m['match_score']} / 100** "
           f"(skill coverage {m['skill_coverage']:.0%}, weighted {m['weighted_skill_coverage']:.0%}, "
           f"TF-IDF cosine {m['tfidf_cosine']:.3f} via {m['tfidf_backend']})", "",
           f"Formula: `{m['formula']}`", ""]
    out += ["### Matched skills", ""]
    if m["matched"]:
        out += ["| Skill | Priority | JD line | Résumé lines |", "|---|---|---|---|"]
        out += [f"| {s['skill']} | {s['priority']} | L{s['jd_line']} | "
                f"{', '.join(f'L{n}' for n in s['resume_lines'])} |" for s in m["matched"]]
    else:
        out.append("_None._")
    out += ["", "### Missing skills", ""]
    if m["missing"]:
        out += ["| Skill | Priority | JD line |", "|---|---|---|"]
        out += [f"| {s['skill']} | {s['priority']} | L{s['jd_line']} |" for s in m["missing"]]
    else:
        out.append("_None - every vocabulary skill in the JD appears in the résumé._")
    if m.get("missing_keywords"):
        out += ["", "### Other JD keywords not in the résumé (top TF-IDF terms)", "",
                ", ".join(f"`{k['term']}` (L{k['jd_line']})" if k["jd_line"] else f"`{k['term']}`"
                          for k in m["missing_keywords"])]
    out.append("")
    return out


def review_markdown(r: ReviewResult) -> str:
    s = r.summary
    out = [f"# Résumé review: {s['source']}", "",
           f"**Score: {r.score} / 100**", "",
           f"- File type: {s['type']}, pages: {s['pages']}{' (estimated)' if s['pages_estimated'] else ''}",
           f"- Sections found: {', '.join(s['sections_found']) or 'none'}",
           f"- Jobs parsed: {s['jobs']}, bullets checked: {s['bullets_checked']}, skills listed: {s['skills_listed']}",
           f"- Contact details detected (values hidden): {', '.join(s['contact_detected']) or 'none'}",
           f"- NLP backend: {s['nlp_backend']}", "",
           "## How the score was calculated", ""]
    if r.deductions:
        out += ["| Rule | Findings | Penalty each | Raw | Cap | Deducted |", "|---|---|---|---|---|---|"]
        out += [f"| {d['title']} | {d['count']} | {d['penalty_each']:g} | {d['raw']:g} | {d['cap']:g} | "
                f"-{d['applied']:g} |" for d in r.deductions]
        out += ["", f"100 - {sum(d['applied'] for d in r.deductions):g} = **{r.score}**", ""]
    else:
        out += ["No rule fired: 100 / 100.", ""]

    out += ["## Findings", ""]
    if not r.findings:
        out.append("_No findings._")
    for rule in RULES.values():
        fs = [f for f in r.findings if f.rule == rule.id]
        if not fs:
            continue
        out += [f"### {rule.title} ({len(fs)})", ""]
        for f in fs:
            quote = f' - "{_md_escape(f.excerpt)}"' if f.excerpt else ""
            out.append(f"- **{f.cite}**{quote}  ")
            out.append(f"  {f.message} _{f.suggestion}_")
        out.append("")

    if r.match:
        out += match_markdown(r.match)
    if r.llm:
        out += ["## LLM review (optional)", ""]
        if r.llm.get("feedback"):
            out += [f"Model: {r.llm.get('model')}", "", r.llm["feedback"], ""]
        else:
            out += [f"_{r.llm.get('reason') or r.llm.get('error')}_", ""]
    out += ["---", "_Rule-based, English-only review. Scores are heuristics, not a hiring prediction._", ""]
    return "\n".join(out)


def review_html(r: ReviewResult) -> str:
    e = html.escape
    s = r.summary
    rows = "".join(
        f"<tr><td>{e(d['title'])}</td><td>{d['count']}</td><td>{d['penalty_each']:g}</td>"
        f"<td>{d['cap']:g}</td><td>-{d['applied']:g}</td></tr>" for d in r.deductions
    ) or "<tr><td colspan=5>No rule fired.</td></tr>"
    items = "".join(
        f"<li class='{e(f.severity)}'><span class='cite'>{e(f.cite)}</span> "
        f"<strong>{e(RULES[f.rule].title)}</strong>: {e(f.message)}"
        + (f"<blockquote>{e(f.excerpt)}</blockquote>" if f.excerpt else "")
        + f"<div class='tip'>{e(f.suggestion)}</div></li>"
        for f in r.findings
    ) or "<li>No findings.</li>"
    match_html = ""
    if r.match:
        m = r.match
        matched = "".join(f"<li>{e(x['skill'])} <small>({x['priority']}; JD L{x['jd_line']}; résumé "
                          f"{', '.join(f'L{n}' for n in x['resume_lines'])})</small></li>" for x in m["matched"])
        missing = "".join(f"<li>{e(x['skill'])} <small>({x['priority']}; JD L{x['jd_line']})</small></li>"
                          for x in m["missing"])
        match_html = (f"<h2>Job-description match: {m['match_score']} / 100</h2>"
                      f"<p>Skill coverage {m['skill_coverage']:.0%} (weighted {m['weighted_skill_coverage']:.0%}), "
                      f"TF-IDF cosine {m['tfidf_cosine']:.3f} ({e(m['tfidf_backend'])}).</p>"
                      f"<div class='cols'><div><h3>Matched</h3><ul>{matched or '<li>None</li>'}</ul></div>"
                      f"<div><h3>Missing</h3><ul>{missing or '<li>None</li>'}</ul></div></div>")
    llm_html = ""
    if r.llm:
        body = r.llm.get("feedback") or r.llm.get("reason") or r.llm.get("error") or ""
        llm_html = f"<h2>LLM review (optional)</h2><pre>{e(body)}</pre>"
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Résumé review: {e(s['source'])}</title>
<style>
body{{font-family:system-ui,Segoe UI,sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem;color:#1d2433;line-height:1.5}}
.score{{font-size:2.5rem;font-weight:700}} table{{border-collapse:collapse;width:100%}}
td,th{{border-bottom:1px solid #dde2ea;padding:.35rem .5rem;text-align:left}}
li{{margin:.6rem 0}} .cite{{font-family:ui-monospace,monospace;background:#eef1f6;padding:0 .3rem;border-radius:3px}}
li.high{{border-left:3px solid #c0392b;padding-left:.5rem}} li.medium{{border-left:3px solid #d68910;padding-left:.5rem}}
li.low{{border-left:3px solid #7f8c8d;padding-left:.5rem}} blockquote{{margin:.2rem 0;color:#555;font-style:italic}}
.tip{{color:#2e5d8a;font-size:.92rem}} .cols{{display:flex;gap:2rem}} small{{color:#666}} pre{{white-space:pre-wrap}}
</style></head><body>
<h1>Résumé review</h1><p>{e(s['source'])} - {e(s['type'])}, {s['pages']} page(s){' (estimated)' if s['pages_estimated'] else ''}</p>
<div class="score">{r.score} / 100</div>
<p>Sections: {e(', '.join(s['sections_found']) or 'none')}. Contact details detected (values hidden): {e(', '.join(s['contact_detected']) or 'none')}.</p>
<h2>Score breakdown</h2><table><tr><th>Rule</th><th>Findings</th><th>Each</th><th>Cap</th><th>Deducted</th></tr>{rows}</table>
<h2>Findings</h2><ul>{items}</ul>{match_html}{llm_html}
<p><small>Rule-based, English-only review. Scores are heuristics, not a hiring prediction.</small></p>
</body></html>"""


def parse_markdown(d: dict) -> str:
    src = d["source"]
    out = [f"# Parsed résumé: {src['name']}", "",
           f"- Type: {src['type']}, pages: {src['pages']}{' (estimated)' if src['pages_estimated'] else ''}, "
           f"words: {src['word_count']}, NLP backend: {src['nlp_backend']}",
           "- Contact: " + ", ".join(f"{k} (L{v['line']}): {v['value']}" for k, v in d["contact"].items()
                                     if v.get("present")), "",
           "## Sections", ""]
    out += [f"- **{k}** - heading '{v['heading']}' at L{v['heading_line']} "
            f"(L{v['line_range'][0]}-L{v['line_range'][1]})" for k, v in d["sections"].items()]
    out += ["", "## Experience", ""]
    for j in d["experience"]:
        out.append(f"- **{j['title'] or '?'}** at {j['employer'] or '?'} ({j['start'] or '?'} to {j['end'] or '?'}) "
                   f"- L{j['line']}, {len(j['bullets'])} bullets")
    out += ["", "## Education", ""]
    out += [f"- {e['degree'] or '?'} - {e['institution'] or '?'} ({e['start'] or ''}-{e['end'] or ''}) L{e['line']}"
            for e in d["education"]] or ["_none found_"]
    out += ["", "## Skills", "", ", ".join(s["name"] for s in d["skills"]) or "_none found_", ""]
    return "\n".join(out)


def match_only_markdown(m: dict, source: str) -> str:
    return "\n".join([f"# Match report: {source}", ""] + match_markdown(m))
