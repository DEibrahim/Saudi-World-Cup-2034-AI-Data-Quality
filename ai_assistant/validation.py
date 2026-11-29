"""Validate LLM responses before they are shown to a data engineer."""

from __future__ import annotations

import json
import re
from typing import Any

FORBIDDEN_CLAIMS = (
    "issue is resolved",
    "issue has been resolved",
    "was resolved",
    "has been fixed",
    "data has been corrected",
)


def parse_json_response(text: str) -> dict[str, Any] | None:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        payload = json.loads(cleaned)
    except (json.JSONDecodeError, TypeError):
        return None
    return payload if isinstance(payload, dict) else None


def _valid_refs(refs: Any, context: dict[str, Any]) -> list[str]:
    allowed = set(context.get("evidence_refs", []))
    if not isinstance(refs, list):
        return []
    cleaned: list[str] = []
    for ref in refs:
        if not isinstance(ref, str):
            continue
        if ref in allowed:
            cleaned.append(ref)
        elif f"finding:{ref}" in allowed:
            # Some models drop the `finding:` prefix; still grounded.
            cleaned.append(f"finding:{ref}")
    return cleaned


def _contains_forbidden_claim(payload: dict[str, Any]) -> bool:
    blob = json.dumps(payload, sort_keys=True, default=str).lower()
    return any(phrase in blob for phrase in FORBIDDEN_CLAIMS)


def _contains_unknown_issue_id(payload: dict[str, Any], context: dict[str, Any]) -> bool:
    known = set()
    issue = context.get("issue_context", {}).get("issue")
    if issue:
        known.add(issue["issue_id"])
    blob = json.dumps(payload, sort_keys=True, default=str)
    return any(issue_id not in known for issue_id in re.findall(r"ISS-[A-Za-z0-9-]+", blob))


def validate_analysis(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any] | None:
    refs = _valid_refs(payload.get("evidence_refs"), context)
    if not refs or _contains_forbidden_claim(payload) or _contains_unknown_issue_id(payload, context):
        return None
    return {
        "issue_id": context.get("issue_context", {}).get("issue", {}).get("issue_id"),
        "issue_description": str(payload.get("issue_description", "")),
        "severity_acknowledged": str(payload.get("severity_acknowledged", "")),
        "affected_dataset": str(payload.get("affected_dataset", "")),
        "affected_table_columns": str(payload.get("affected_table_columns", "")),
        "confirmed_findings": _string_list(payload.get("confirmed_findings")),
        "potential_root_causes": _string_list(payload.get("potential_root_causes")),
        "potential_impact": _string_list(payload.get("potential_impact")),
        "recommended_actions": _string_list(payload.get("recommended_actions")),
        "evidence_refs": refs,
        "uncertainty_note": str(payload.get("uncertainty_note", "")),
        "human_control_statement": "No source data was modified; no issue was resolved by the assistant.",
        "fallback": False,
    }


def validate_answer(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any] | None:
    refs = _valid_refs(payload.get("evidence_refs"), context)
    answer = str(payload.get("answer", "")).strip()
    if not answer or not refs:
        return None
    if _contains_forbidden_claim(payload) or _contains_unknown_issue_id(payload, context):
        return None
    return {
        "answer": answer,
        "confirmed_findings": _string_list(payload.get("confirmed_findings")),
        "evidence_refs": refs,
        "uncertainty_note": str(payload.get("uncertainty_note", "")),
        "human_control_statement": "No source data was modified; no issue was resolved by the assistant.",
        "fallback": False,
    }


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value if isinstance(item, (str, int, float))]
