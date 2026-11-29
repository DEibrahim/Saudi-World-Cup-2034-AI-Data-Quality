"""Prompt templates. The LLM receives structured context only."""

from __future__ import annotations

import json
from typing import Any

SYSTEM_PROMPT = """You are the AI Data Quality Assistant for an independent educational
portfolio project simulating a centralized data platform. You are NOT affiliated with
FIFA or any official organization.

Rules you must obey:
1. Use ONLY the structured context provided. Never invent metrics, issue IDs, rule IDs, or findings.
2. Separate confirmed findings (from validation results) from potential causes (hypotheses).
3. State uncertainty explicitly when the context is insufficient.
4. Never claim an issue is resolved. You cannot modify data or run SQL.
5. Keep final decisions and corrections under human control.
6. Identify affected datasets, tables, and columns when available.
7. Respond with valid JSON only, using the requested keys.
"""


def _serialize(context: dict[str, Any]) -> str:
    return json.dumps(context, indent=2, sort_keys=True, default=str)


def issue_analysis_prompt(context: dict[str, Any]) -> str:
    return f"""{SYSTEM_PROMPT}

TASK: Analyze the data quality issue below and return JSON with exactly these keys:
- issue_description
- severity_acknowledged
- affected_dataset
- affected_table_columns
- confirmed_findings (list of strings grounded in context)
- potential_root_causes (list of strings, clearly hypothetical)
- potential_impact (list of strings)
- recommended_actions (list of strings)
- evidence_refs (list of finding IDs taken from the context, each copied EXACTLY
  as `finding:<finding_id>` from the context's evidence_refs field)
- uncertainty_note

STRUCTURED CONTEXT:
{_serialize(context)}
"""


def query_prompt(question: str, context: dict[str, Any]) -> str:
    return f"""{SYSTEM_PROMPT}

TASK: Answer the engineer's question using only the structured context.
Return JSON with exactly these keys:
- answer (a clear technical explanation)
- confirmed_findings (list of strings grounded in the context)
- evidence_refs (list of IDs taken from the context, copied EXACTLY as shown)
- uncertainty_note

QUESTION: {question}

STRUCTURED CONTEXT:
{_serialize(context)}
"""


def evidence_only_fallback(issue: dict[str, Any] | None, refs: list[str], note: str) -> str:
    payload = {
        "issue_id": issue["issue_id"] if issue else None,
        "issue_description": issue["description"] if issue else "Evidence-only summary",
        "severity_acknowledged": issue["severity"] if issue else "",
        "affected_dataset": issue["dataset_name"] if issue else "",
        "affected_table_columns": f"{issue['table_name']}.{issue['column_name']}" if issue else "",
        "confirmed_findings": [issue["description"]] if issue else [],
        "potential_root_causes": [],
        "potential_impact": [],
        "recommended_actions": [],
        "evidence_refs": refs,
        "uncertainty_note": note,
        "human_control_statement": "No source data was modified; no issue was resolved by the assistant.",
        "fallback": True,
    }
    return json.dumps(payload, sort_keys=True)
