"""AI Data Quality Assistant orchestration.

Usage (from repository root):
    python -m ai_assistant.assistant --analyze ISS-<finding-id>
    python -m ai_assistant.assistant --ask "What are the critical issues?"

The assistant is read-only: it cannot run SQL, modify data, or resolve issues.
"""

from __future__ import annotations

import argparse
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ai_assistant.context.builder import build_issue_context, build_query_context
from ai_assistant.context.retrieval import QUERY_FUNCTIONS, get_issue
from ai_assistant.llm.provider import LLMProvider, load_provider
from ai_assistant.prompts.templates import evidence_only_fallback, issue_analysis_prompt, query_prompt
from ai_assistant.validation import parse_json_response, validate_analysis, validate_answer
from data_quality.common import append_rows

KEYWORDS = {
    "Q1": ("critical", "حرج", "severity"),
    "Q2": ("duplicate", "تكرار", "duplicates"),
    "Q3": ("attendance", "capacity", "حضور", "سعة"),
    "Q4": ("transport", "نقل", "transportation"),
    "Q5": ("missing", "null", "ناقص", "completeness"),
    "Q6": ("overall", "status", "عام", "حالة", "score"),
    "Q7": ("impact", "downstream", "تأثير"),
    "Q8": ("investigate", "how", "كيف", "تحقيق", "steps"),
}

REFUSAL = {
    "allowed": False,
    "answer": (
        "That question is outside the controlled query set. Available queries: "
        "Q1 critical issues, Q2 duplicates, Q3 attendance vs capacity, "
        "Q4 transportation invalidity, Q5 missing values, Q6 overall status, "
        "Q7 downstream impact, Q8 investigation steps."
    ),
    "evidence_refs": [],
    "human_control_statement": "No source data was modified; no issue was resolved by the assistant.",
}


def route_question(question: str) -> str | None:
    text = question.lower()
    scores = {query_id: sum(1 for word in words if word in text) for query_id, words in KEYWORDS.items()}
    best = max(scores, key=lambda query_id: scores[query_id])
    return best if scores[best] > 0 else None


def _audit(action: str, entity_id: str, rationale: str, gold_dir: str | Path) -> None:
    append_rows(
        None,
        [
            {
                "audit_id": f"AUD-{uuid.uuid4().hex[:12]}",
                "entity_type": "AI",
                "entity_id": entity_id,
                "action": action,
                "from_status": None,
                "to_status": None,
                "actor": "AI_ASSISTANT",
                "timestamp": datetime.now(timezone.utc).replace(tzinfo=None),
                "rationale": rationale[:500],
                "run_id_ref": None,
            }
        ],
        Path(gold_dir) / "gold_audit_log",
    )


def _call_provider(provider: LLMProvider, prompt: str) -> str | None:
    try:
        return provider.generate(prompt)
    except Exception:  # noqa: BLE001 - any provider failure must degrade safely
        return None


def analyze_issue(
    issue_id: str,
    *,
    provider: LLMProvider | None = None,
    gold_dir: str | Path = "data/gold",
) -> dict[str, Any]:
    context = build_issue_context(issue_id, gold_dir)
    issue = context["issue_context"]["issue"]
    raw = _call_provider(provider or load_provider(), issue_analysis_prompt(context))
    payload = parse_json_response(raw) if raw else None
    validated = validate_analysis(payload, context) if payload else None

    if validated is None:
        validated = json.loads(
            evidence_only_fallback(
                issue,
                context["evidence_refs"],
                "LLM unavailable or response failed grounding validation; showing evidence only.",
            )
        )

    _audit("AI_ANALYSIS", issue_id, f"analysis for {issue_id}", gold_dir)
    return validated


def ask(
    question: str,
    *,
    provider: LLMProvider | None = None,
    gold_dir: str | Path = "data/gold",
) -> dict[str, Any]:
    query_id = route_question(question)
    if query_id is None:
        return dict(REFUSAL)

    issue_ids = re.findall(r"ISS-[A-Za-z0-9-]+", question)
    issue_id = issue_ids[0] if issue_ids and get_issue(issue_ids[0], gold_dir) else None
    result = QUERY_FUNCTIONS[query_id](issue_id, gold_dir) if query_id == "Q8" else QUERY_FUNCTIONS[query_id](gold_dir)

    context = build_query_context(query_id, result, gold_dir)
    raw = _call_provider(provider or load_provider(), query_prompt(question, context))
    payload = parse_json_response(raw) if raw else None
    validated = validate_answer(payload, context) if payload else None

    if validated is None:
        validated = {
            "answer": "Evidence-only summary (LLM unavailable or response rejected): "
            + json.dumps(result["data"], sort_keys=True, default=str)[:1200],
            "confirmed_findings": [],
            "evidence_refs": result["evidence_refs"],
            "uncertainty_note": "No LLM interpretation was applied; only stored results are shown.",
            "human_control_statement": "No source data was modified; no issue was resolved by the assistant.",
            "fallback": True,
        }
    validated["query_id"] = query_id
    validated["allowed"] = True
    _audit("AI_QUERY", query_id, question, gold_dir)
    return validated


def main() -> None:
    parser = argparse.ArgumentParser(description="AI Data Quality Assistant")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--analyze", metavar="ISSUE_ID", help="Analyze a detected issue")
    group.add_argument("--ask", metavar="QUESTION", help="Ask an allowlisted data quality question")
    parser.add_argument("--gold-dir", default="data/gold")
    args = parser.parse_args()

    result = analyze_issue(args.analyze, gold_dir=args.gold_dir) if args.analyze else ask(args.ask, gold_dir=args.gold_dir)
    print(json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
