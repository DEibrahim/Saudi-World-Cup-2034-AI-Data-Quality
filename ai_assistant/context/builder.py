"""Assemble structured context payloads for the LLM."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ai_assistant.context import retrieval


def _allowlist() -> list[dict[str, str]]:
    return [
        {"id": "Q1", "description": "Critical open data quality issues"},
        {"id": "Q2", "description": "Dataset with the most duplicate records"},
        {"id": "Q3", "description": "Why attendance exceeds stadium capacity"},
        {"id": "Q4", "description": "Potential causes of invalid transportation records"},
        {"id": "Q5", "description": "Tables with missing values"},
        {"id": "Q6", "description": "Overall data quality status"},
        {"id": "Q7", "description": "Downstream impact of the issues"},
        {"id": "Q8", "description": "How to investigate an issue"},
    ]


def _platform_context(gold_dir: str | Path) -> dict[str, Any]:
    return {
        "datasets": retrieval.get_dataset_metadata(gold_dir=gold_dir),
        "rules": retrieval.get_rules_config(),
        "metric_snapshot": retrieval.get_metrics(gold_dir),
        "dataset_health": retrieval.get_health(gold_dir),
    }


def build_issue_context(issue_id: str, gold_dir: str | Path = "data/gold") -> dict[str, Any]:
    issue = retrieval.get_issue(issue_id, gold_dir)
    if issue is None:
        raise ValueError(f"Issue not found: {issue_id}")
    finding = retrieval.get_finding(issue["finding_id"], gold_dir) or {}
    return {
        "platform_context": _platform_context(gold_dir),
        "issue_context": {
            "issue": issue,
            "finding": finding,
        },
        "query_context": {"allowlisted_queries": _allowlist()},
        "evidence_refs": [f"finding:{issue['finding_id']}"],
    }


def build_query_context(
    query_id: str, result: dict[str, Any], gold_dir: str | Path = "data/gold"
) -> dict[str, Any]:
    return {
        "platform_context": _platform_context(gold_dir),
        "query_context": {
            "query_id": query_id,
            "result": result,
            "allowlisted_queries": _allowlist(),
        },
        "evidence_refs": result["evidence_refs"],
    }


def context_size(payload: dict[str, Any]) -> int:
    return len(json.dumps(payload, sort_keys=True, default=str))
