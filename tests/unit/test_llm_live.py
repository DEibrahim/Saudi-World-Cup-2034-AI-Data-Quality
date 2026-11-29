"""Live LLM check. Skipped unless LLM_API_KEY is set in the environment."""

from __future__ import annotations

import os

import pytest

from ai_assistant.assistant import ask
from ai_assistant.context.retrieval import get_issues


@pytest.mark.skipif(not os.getenv("LLM_API_KEY"), reason="LLM_API_KEY not set")
def test_live_llm_answer_is_grounded() -> None:
    issues = get_issues("data/gold")
    if not issues:
        pytest.skip("No Gold issues available locally")
    result = ask("What are the critical data quality issues?", gold_dir="data/gold")
    assert result["allowed"] is True
    assert result["fallback"] is False
    assert result["evidence_refs"]
