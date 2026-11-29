"""Controlled read-only access to Gold-layer DQ results.

These functions are the ONLY way the assistant can reach platform data. They
return predefined views; the LLM never receives SQL execution capability.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from deltalake import DeltaTable


def _read(table: str, gold_dir: str | Path) -> list[dict[str, Any]]:
    path = Path(gold_dir) / table
    if not DeltaTable.is_deltatable(str(path)):
        return []
    return DeltaTable(str(path)).to_pyarrow_table(engine="datafusion").to_pylist()


def get_findings(gold_dir: str | Path = "data/gold", run_id: str | None = None) -> list[dict[str, Any]]:
    rows = _read("gold_dq_finding", gold_dir)
    if run_id:
        rows = [row for row in rows if row["run_id"] == run_id]
    return rows


def get_finding(finding_id: str, gold_dir: str | Path = "data/gold") -> dict[str, Any] | None:
    return next((row for row in get_findings(gold_dir) if row["finding_id"] == finding_id), None)


def get_issues(gold_dir: str | Path = "data/gold") -> list[dict[str, Any]]:
    return _read("gold_dq_issue", gold_dir)


def get_issue(issue_id: str, gold_dir: str | Path = "data/gold") -> dict[str, Any] | None:
    return next((row for row in get_issues(gold_dir) if row["issue_id"] == issue_id), None)


def get_metrics(gold_dir: str | Path = "data/gold") -> list[dict[str, Any]]:
    return _read("gold_dq_metric", gold_dir)


def get_health(gold_dir: str | Path = "data/gold") -> list[dict[str, Any]]:
    return _read("gold_dataset_health", gold_dir)


def get_dataset_metadata(
    gold_dir: str | Path = "data/gold", synthetic_dir: str | Path = "data/synthetic"
) -> list[dict[str, Any]]:
    manifest_path = Path(synthetic_dir) / "manifest.json"
    health = {row["dataset_name"]: row for row in get_health(gold_dir)}
    datasets: list[dict[str, Any]] = []
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for name, details in manifest["datasets"].items():
            datasets.append(
                {
                    "name": name,
                    "classification": details["classification"],
                    "row_count": details["row_count"],
                    "source_as_of": details["source_as_of"],
                    "health_status": health.get(name, {}).get("health_status", "UNKNOWN"),
                }
            )

    history_manifest = (
        Path(synthetic_dir).parent / "raw" / "public_historical" / "manifest.json"
    )
    if history_manifest.exists():
        details = json.loads(history_manifest.read_text(encoding="utf-8"))
        datasets.append(
            {
                "name": details["dataset"],
                "classification": details["classification"],
                "row_count": details["row_count"],
                "source_as_of": details["source_as_of"],
                "source": details["source"],
                "license": details["license"],
                "attribution": details["attribution"],
                "health_status": health.get(details["dataset"], {}).get("health_status", "UNKNOWN"),
            }
        )
    return datasets


def get_rules_config(rules_path: str | Path = "config/dq_rules.yaml") -> list[dict[str, Any]]:
    import yaml

    raw = yaml.safe_load(Path(rules_path).read_text(encoding="utf-8"))
    return [
        {
            "rule_id": rule["id"],
            "description": rule["description"],
            "dimension": rule["dimension"],
            "severity": rule["severity"],
        }
        for rule in raw["rules"]
    ]


# ---- Allowlisted query functions (SRS section 9.4) -------------------------

def _finding_evidence(findings: list[dict[str, Any]]) -> list[str]:
    return [f"finding:{row['finding_id']}" for row in findings]


def q1_critical_issues(gold_dir: str | Path) -> dict[str, Any]:
    issues = [
        issue
        for issue in get_issues(gold_dir)
        if issue["severity"] == "Critical" and issue["status"] != "Resolved"
    ]
    return {
        "query_id": "Q1",
        "data": issues,
        "evidence_refs": [f"finding:{issue['finding_id']}" for issue in issues],
    }


def q2_most_duplicates(gold_dir: str | Path) -> dict[str, Any]:
    metrics = sorted(get_metrics(gold_dir), key=lambda row: row["duplicate_count"], reverse=True)
    findings = [row for row in get_findings(gold_dir) if row["dimension"] == "uniqueness" and row["status"] == "FAIL"]
    return {
        "query_id": "Q2",
        "data": [
            {"dataset_name": row["dataset_name"], "duplicate_count": row["duplicate_count"]}
            for row in metrics
        ],
        "evidence_refs": _finding_evidence(findings),
    }


def q3_attendance_capacity(gold_dir: str | Path) -> dict[str, Any]:
    findings = [row for row in get_findings(gold_dir) if row["rule_id"] == "DQ-A03"]
    return {"query_id": "Q3", "data": findings, "evidence_refs": _finding_evidence(findings)}


def q4_transport_invalid(gold_dir: str | Path) -> dict[str, Any]:
    findings = [
        row
        for row in get_findings(gold_dir)
        if row["dataset"] == "transportation_trip" and row["status"] == "FAIL"
    ]
    return {"query_id": "Q4", "data": findings, "evidence_refs": _finding_evidence(findings)}


def q5_missing_values(gold_dir: str | Path) -> dict[str, Any]:
    findings = [
        row
        for row in get_findings(gold_dir)
        if row["dimension"] == "completeness" and row["status"] == "FAIL"
    ]
    return {"query_id": "Q5", "data": findings, "evidence_refs": _finding_evidence(findings)}


def q6_overall_status(gold_dir: str | Path) -> dict[str, Any]:
    health = get_health(gold_dir)
    metrics = get_metrics(gold_dir)
    return {
        "query_id": "Q6",
        "data": {
            "health": health,
            "scores": [
                {
                    "dataset_name": row["dataset_name"],
                    "base_score": row["base_score"],
                    "published_score": row["published_score"],
                }
                for row in metrics
            ],
        },
        "evidence_refs": [f"run:{row['run_id']}" for row in health],
    }


def q7_downstream_impact(gold_dir: str | Path) -> dict[str, Any]:
    lineage = {
        "match": ["gold_match_analytics"],
        "attendance_ticket": ["gold_attendance_analytics"],
        "transportation_trip": ["gold_transportation_analytics"],
        "stadium": ["gold_match_analytics", "gold_attendance_analytics"],
        "match_history": ["gold_match_history_analytics"],
    }
    health = get_health(gold_dir)
    data = [
        {
            "dataset_name": row["dataset_name"],
            "health_status": row["health_status"],
            "downstream_tables": lineage.get(row["dataset_name"], []),
        }
        for row in health
    ]
    return {
        "query_id": "Q7",
        "data": data,
        "evidence_refs": [f"run:{row['run_id']}" for row in health],
    }


def q8_investigation_steps(issue_id: str | None, gold_dir: str | Path) -> dict[str, Any]:
    issue = get_issue(issue_id, gold_dir) if issue_id else None
    rules = get_rules_config()
    rule = next((r for r in rules if r["rule_id"] == issue["rule_id"]), None) if issue else None
    data = {
        "issue": issue,
        "rule_definition": rule,
        "steps": [
            "Open the linked finding and inspect its evidence sample.",
            "Confirm the affected dataset and columns from the rule definition.",
            "Trace the Bronze source row via run_id and record_hash.",
            "Apply an approved correction as a data engineer (outside the assistant).",
            "Re-run validation and verify the rule passes before resolving the issue.",
        ],
    }
    refs = [f"finding:{issue['finding_id']}"] if issue else []
    return {"query_id": "Q8", "data": data, "evidence_refs": refs}


QUERY_FUNCTIONS = {
    "Q1": q1_critical_issues,
    "Q2": q2_most_duplicates,
    "Q3": q3_attendance_capacity,
    "Q4": q4_transport_invalid,
    "Q5": q5_missing_values,
    "Q6": q6_overall_status,
    "Q7": q7_downstream_impact,
    "Q8": q8_investigation_steps,
}
