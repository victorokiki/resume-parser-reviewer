import json
import logging

import pytest
from fastapi.testclient import TestClient

from resume_reviewer import llm
from resume_reviewer.cli import main
from resume_reviewer.parser import parse_resume
from resume_reviewer.review import review_resume
from resume_reviewer.web import app

from conftest import JD_PATH, SAMPLES

CONTACT_VALUES = ["alex.rivera@example.com", "010-0142", "Alex Rivera", "alexrivera.example.com"]


# --------------------------------------------------------------------- LLM
@pytest.fixture(autouse=True)
def no_network_llm(monkeypatch):
    """Guarantee no test can construct a real Anthropic client."""
    def boom(*a, **k):
        raise AssertionError("tests must never call a real LLM")
    try:
        import anthropic
        monkeypatch.setattr(anthropic, "Anthropic", boom)
    except ImportError:
        pass


def test_llm_is_off_by_default(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")
    r = llm.get_llm_reviewer()
    assert isinstance(r, llm.DisabledLLMReviewer)
    assert r.review("text") == {"enabled": False, "reason": "LLM review is off (pass --llm to enable)."}


def test_llm_needs_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    r = llm.get_llm_reviewer(enabled=True)
    assert isinstance(r, llm.DisabledLLMReviewer) and "ANTHROPIC_API_KEY" in r.reason


def test_review_does_not_touch_llm_unless_given():
    r = review_resume(parse_resume(SAMPLES / "alex_rivera.docx"))
    assert r.llm is None and r.to_dict()["llm"] is None


def test_llm_reviewer_with_fake_client_redacts_contact_and_never_echoes_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-SECRET")
    pytest.importorskip("anthropic")
    sent = {}

    class FakeMessages:
        def create(self, **kw):
            sent.update(kw)

            class Block:
                type, text = "text", "Strong metrics."

            class Resp:
                stop_reason, model, content = "end_turn", kw["model"], [Block()]
            return Resp()

    class FakeClient:
        beta = type("B", (), {"messages": FakeMessages()})()

    reviewer = llm.AnthropicLLMReviewer(client=FakeClient())
    r = review_resume(parse_resume(SAMPLES / "alex_rivera.docx"), llm_reviewer=reviewer)
    assert r.llm == {"enabled": True, "model": "claude-opus-5-5", "feedback": "Strong metrics."}
    prompt = sent["messages"][0]["content"]
    assert all(v not in prompt for v in CONTACT_VALUES)
    assert "SECRET" not in json.dumps(r.to_dict())


# --------------------------------------------------------------------- CLI
def test_cli_parse_json_masks_contact(capsys):
    assert main(["parse", str(SAMPLES / "alex_rivera.pdf")]) == 0
    out = capsys.readouterr().out
    d = json.loads(out)
    assert d["experience"][0]["title"] == "Senior Data Analyst"
    assert all(v not in out for v in CONTACT_VALUES)


def test_cli_parse_show_contact(capsys):
    main(["parse", str(SAMPLES / "alex_rivera.pdf"), "--show-contact"])
    assert "alex.rivera@example.com" in capsys.readouterr().out


def test_cli_review_markdown_and_html(tmp_path, capsys):
    main(["review", str(SAMPLES / "jordan_lee.docx"), "--jd", str(JD_PATH)])
    md = capsys.readouterr().out
    assert "**Score:" in md and "## Job-description match" in md and "'Pyhton' should be written 'Python'" in md
    out = tmp_path / "r.html"
    main(["review", str(SAMPLES / "jordan_lee.docx"), "--format", "html", "-o", str(out)])
    html = out.read_text(encoding="utf-8")
    assert html.startswith("<!DOCTYPE html>") and "jordan.lee@example.com" not in html


def test_cli_match_json(capsys):
    main(["match", str(SAMPLES / "sam_patel.pdf"), "--jd", str(JD_PATH), "--format", "json"])
    d = json.loads(capsys.readouterr().out)
    assert set(d) >= {"match_score", "matched", "missing", "tfidf_cosine"}


def test_cli_regex_backend(capsys):
    main(["--nlp", "regex", "review", str(SAMPLES / "alex_rivera.pdf"), "--format", "json"])
    assert json.loads(capsys.readouterr().out)["summary"]["nlp_backend"] == "regex"


def test_cli_llm_flag_without_key_is_graceful(monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    main(["review", str(SAMPLES / "alex_rivera.pdf"), "--llm", "--format", "json"])
    d = json.loads(capsys.readouterr().out)
    assert d["llm"]["enabled"] is False


# ----------------------------------------------------------------- privacy
def test_logs_never_contain_contact_details(caplog):
    caplog.set_level(logging.DEBUG)
    for ext in ("pdf", "docx"):
        p = parse_resume(SAMPLES / f"alex_rivera.{ext}")
        review_resume(p, jd_text=JD_PATH.read_text(encoding="utf-8"))
    text = caplog.text
    assert "parsed" in text and "review complete" in text
    assert all(v not in text for v in CONTACT_VALUES)


# --------------------------------------------------------------------- web
client = TestClient(app)


def _upload(name):
    path = SAMPLES / name
    mime = "application/pdf" if name.endswith(".pdf") else \
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return {"file": (name, path.read_bytes(), mime)}


def test_web_index():
    r = client.get("/")
    assert r.status_code == 200 and "<form" in r.text


def test_web_review_html_and_api():
    jd = JD_PATH.read_text(encoding="utf-8")
    r = client.post("/review", files=_upload("alex_rivera.pdf"), data={"jd": jd})
    assert r.status_code == 200 and "Job-description match" in r.text
    assert "alex.rivera@example.com" not in r.text
    r = client.post("/api/review", files=_upload("jordan_lee.docx"), data={"jd": ""})
    d = r.json()
    assert r.status_code == 200 and d["score"] < 70 and d["match"] is None


def test_web_parse_and_match():
    d = client.post("/api/parse", files=_upload("sam_patel.docx")).json()
    assert d["contact"]["email"]["value"] == "s***@example.com"
    m = client.post("/api/match", files=_upload("sam_patel.pdf"),
                    data={"jd": JD_PATH.read_text(encoding="utf-8")}).json()
    assert 0 <= m["match_score"] <= 100


def test_web_rejects_other_types():
    r = client.post("/api/parse", files={"file": ("cv.txt", b"hello", "text/plain")})
    assert r.status_code == 400
