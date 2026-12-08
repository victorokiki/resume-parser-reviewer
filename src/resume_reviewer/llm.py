"""Optional LLM review - OFF by default, never required, never called in tests.

It runs only when the caller asks for it explicitly (``--llm`` / ``llm=True``)
AND ``ANTHROPIC_API_KEY`` is set AND the ``anthropic`` package is installed.
Contact lines are removed before any text leaves the machine. The key is
never read into a variable that gets printed, logged or returned.
"""

from __future__ import annotations

import logging
import os
from typing import Protocol

log = logging.getLogger("resume_reviewer")

DEFAULT_MODEL = "claude-opus-5-5"
SYSTEM_PROMPT = (
    "You are an experienced technical recruiter reviewing a résumé. Give concise, specific "
    "feedback: the three strongest points, the three most important improvements, and, if a job "
    "description is provided, how well the résumé fits it. Quote the résumé text you refer to. "
    "Do not invent facts about the candidate."
)


class LLMReviewer(Protocol):
    name: str

    def review(self, resume_text: str, jd_text: str | None = None) -> dict: ...


class DisabledLLMReviewer:
    name = "disabled"

    def __init__(self, reason: str):
        self.reason = reason

    def review(self, resume_text: str, jd_text: str | None = None) -> dict:
        return {"enabled": False, "reason": self.reason}


class AnthropicLLMReviewer:
    """Claude via the official Anthropic SDK. Untested against the live API in this repo."""

    name = "anthropic"

    def __init__(self, model: str = DEFAULT_MODEL, client=None):
        self.model = model
        self._client = client

    def _get_client(self):
        if self._client is None:
            import anthropic

            self._client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
        return self._client

    def review(self, resume_text: str, jd_text: str | None = None) -> dict:
        import anthropic

        content = f"<resume>\n{resume_text}\n</resume>"
        if jd_text:
            content += f"\n<job_description>\n{jd_text}\n</job_description>"
        try:
            response = self._get_client().beta.messages.create(
                model=self.model,
                max_tokens=16000,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",  # re-run on a fallback model if the request is declined
                output_config={"effort": "medium"},
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": content}],
            )
        except anthropic.APIStatusError as e:
            log.warning("LLM review failed with HTTP %s", e.status_code)
            return {"enabled": True, "model": self.model, "error": f"API error (HTTP {e.status_code})"}
        except anthropic.APIConnectionError:
            log.warning("LLM review failed: connection error")
            return {"enabled": True, "model": self.model, "error": "connection error"}

        if response.stop_reason == "refusal":
            return {"enabled": True, "model": response.model, "error": "request declined by the model"}
        text = "\n".join(b.text for b in response.content if getattr(b, "type", None) == "text")
        return {"enabled": True, "model": response.model, "feedback": text}


def get_llm_reviewer(enabled: bool = False, model: str = DEFAULT_MODEL) -> LLMReviewer:
    if not enabled:
        return DisabledLLMReviewer("LLM review is off (pass --llm to enable).")
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return DisabledLLMReviewer("ANTHROPIC_API_KEY is not set; skipping LLM review.")
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return DisabledLLMReviewer("The 'anthropic' package is not installed (pip install anthropic).")
    return AnthropicLLMReviewer(model=model)
