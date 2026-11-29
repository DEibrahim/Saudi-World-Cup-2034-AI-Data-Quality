"""Live LLM smoke test.

Requires a real LLM_API_KEY. Exits 1 if the assistant falls back to
evidence-only mode, because that means the LLM path was not actually tested.

Usage (from repository root):
    $env:LLM_API_KEY = "..."
    python -m scripts.smoke_llm
"""

from __future__ import annotations

import json

from ai_assistant.assistant import ask
from ai_assistant.context.retrieval import get_issues
from ai_assistant.assistant import analyze_issue


def main() -> None:
    issues = get_issues("data/gold")
    if not issues:
        raise SystemExit("NO_ISSUES: run the validation pipeline first")

    analysis = analyze_issue(issues[0]["issue_id"], gold_dir="data/gold")
    answer = ask("What are the critical data quality issues?", gold_dir="data/gold")

    print("ANALYSIS:")
    print(json.dumps(analysis, indent=2, ensure_ascii=False, sort_keys=True, default=str))
    print("ANSWER:")
    print(json.dumps(answer, indent=2, ensure_ascii=False, sort_keys=True, default=str))

    if analysis.get("fallback") or answer.get("fallback"):
        raise SystemExit("LLM_SMOKE_FAILED: assistant used the evidence-only fallback")
    print("LLM_SMOKE_OK")


if __name__ == "__main__":
    main()
