"""Small local web UI (FastAPI + plain HTML). Uploads are processed in a temp
file that is deleted straight away; nothing is stored or logged."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse

from .match import match_resume
from .parser import parse_resume
from .report import review_html
from .review import review_resume

MAX_BYTES = 5 * 1024 * 1024
app = FastAPI(title="Résumé Reviewer (offline)", docs_url="/docs")

FORM = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Résumé Reviewer</title>
<style>body{font-family:system-ui,Segoe UI,sans-serif;max-width:720px;margin:3rem auto;padding:0 1rem;color:#1d2433}
label{display:block;margin-top:1rem;font-weight:600} textarea{width:100%;height:10rem}
button{margin-top:1rem;padding:.5rem 1.2rem}</style></head><body>
<h1>Résumé Reviewer</h1>
<p>Runs locally and offline. Files are parsed in memory/temp and deleted immediately.</p>
<form action="/review" method="post" enctype="multipart/form-data">
<label>Résumé (.pdf or .docx)<input type="file" name="file" accept=".pdf,.docx" required></label>
<label>Job description (optional)<textarea name="jd" placeholder="Paste a job description to get a skill match"></textarea></label>
<button type="submit">Review</button></form>
<p><small>JSON API: POST /api/parse, /api/review, /api/match (multipart: file, jd).</small></p>
</body></html>"""


async def _parse_upload(file: UploadFile):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".pdf", ".docx"}:
        raise HTTPException(400, "Upload a .pdf or .docx file.")
    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "File too large (5 MB limit).")
    fd, tmp = tempfile.mkstemp(suffix=suffix)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        parsed = parse_resume(tmp)
        parsed.source_name = Path(file.filename or f"upload{suffix}").name
        return parsed
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "Could not read that file.")
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return FORM


@app.post("/review", response_class=HTMLResponse)
async def review_page(file: UploadFile = File(...), jd: str = Form("")) -> str:
    parsed = await _parse_upload(file)
    return review_html(review_resume(parsed, jd_text=jd.strip() or None))


@app.post("/api/parse")
async def api_parse(file: UploadFile = File(...)) -> JSONResponse:
    parsed = await _parse_upload(file)
    return JSONResponse(parsed.to_dict(include_contact=False))


@app.post("/api/review")
async def api_review(file: UploadFile = File(...), jd: str = Form("")) -> JSONResponse:
    parsed = await _parse_upload(file)
    return JSONResponse(review_resume(parsed, jd_text=jd.strip() or None).to_dict())


@app.post("/api/match")
async def api_match(file: UploadFile = File(...), jd: str = Form(...)) -> JSONResponse:
    parsed = await _parse_upload(file)
    return JSONResponse(match_resume(parsed, jd).to_dict())
