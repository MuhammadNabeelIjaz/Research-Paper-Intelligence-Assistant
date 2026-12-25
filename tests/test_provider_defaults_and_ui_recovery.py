"""Regression tests: retired LLM defaults, PDF parsing lock, and UI re-index recovery."""

from __future__ import annotations

import inspect

import httpx
import pytest

from research_assistant.api import app as api_app
from research_assistant.rag import evidence
from research_assistant.rag.llm import create_llm_provider
from research_assistant.ui import app as ui_app


@pytest.mark.parametrize(
    ("provider", "url", "model"),
    [
        ("groq", "https://api.groq.com/openai/v1/chat/completions", "openai/gpt-oss-20b"),
        ("openrouter", "https://openrouter.ai/api/v1/chat/completions", "openrouter/free"),
        ("huggingface", "https://router.huggingface.co/v1/chat/completions", "openai/gpt-oss-20b"),
    ],
)
def test_default_endpoint_and_model(monkeypatch, provider, url, model):
    sent = {}

    def fake_post(target, **kwargs):
        sent.update(url=target, model=kwargs["json"]["model"])
        body = {"choices": [{"message": {"content": "ok"}}]}
        return httpx.Response(200, json=body, request=httpx.Request("POST", target))

    monkeypatch.setattr(httpx, "post", fake_post)
    assert create_llm_provider(provider, api_key="test-key").generate("s", "u") == "ok"
    assert sent == {"url": url, "model": model}


def test_huggingface_honours_base_url():
    llm = create_llm_provider("huggingface", api_key="k", base_url="http://localhost:9/v1/")
    assert llm._base_url == "http://localhost:9/v1"


@pytest.mark.parametrize("call", ["retry_processing", "refresh_metadata"])
def test_pdf_reparsing_runs_under_the_upload_lock(call):
    lines = inspect.getsource(api_app.create_app).splitlines()
    index = next(i for i, line in enumerate(lines) if f"doc_service.{call}(" in line)
    assert "with upload_lock" in lines[index - 1]


def test_ui_offers_reindex_for_broken_index():
    source = inspect.getsource(ui_app.main)
    assert '"Re-index"' in source and "/index\"" in source


@pytest.mark.parametrize("question", ["How long did training take?", "By what percentage is the model smaller?"])
def test_question_phrasing_is_not_treated_as_a_topic(question):
    terms = evidence.content_terms(question)
    assert "long" not in terms and not any(t.startswith("percentag") for t in terms)


def test_long_as_a_topic_is_still_a_term():
    assert "long" in evidence.content_terms("How do models use long contexts?")
