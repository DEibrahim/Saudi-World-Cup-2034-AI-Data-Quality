"""Issue creation, lifecycle transitions, and verification-gated resolution."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pyarrow as pa
from deltalake import DeltaTable, write_deltalake
from pyspark.sql import SparkSession

from data_quality.common import SCHEMAS, append_rows

OPEN_STATUSES = {"Open", "In Progress"}
ALLOWED_TRANSITIONS = {
    "Open": {"In Progress"},
    "In Progress": {"Resolved", "Open"},
    "Resolved": {"Open"},
}


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _read_issues(gold_dir: str | Path) -> list[dict[str, Any]]:
    path = Path(gold_dir) / "gold_dq_issue"
    if not DeltaTable.is_deltatable(str(path)):
        return []
    return DeltaTable(str(path)).to_pyarrow_table(engine="datafusion").to_pylist()


def get_issues(gold_dir: str | Path = "data/gold") -> list[dict[str, Any]]:
    return _read_issues(gold_dir)


def get_issue(issue_id: str, gold_dir: str | Path = "data/gold") -> dict[str, Any] | None:
    return next((row for row in _read_issues(gold_dir) if row["issue_id"] == issue_id), None)


def create_issues(
    spark: SparkSession,
    findings: list[dict[str, Any]],
    gold_dir: str | Path,
    run_id: str,
) -> list[dict[str, Any]]:
    """Create one issue per new FAIL finding for a rule/dataset combination."""
    issues_path = Path(gold_dir) / "gold_dq_issue"
    known: set[tuple[str, str]] = set()
    if DeltaTable.is_deltatable(str(issues_path)):
        from databricks.common import read_delta

        existing = read_delta(spark, issues_path).collect()
        known = {
            (row["rule_id"], row["dataset_name"])
            for row in existing
            if row["status"] in OPEN_STATUSES
        }

    created: list[dict[str, Any]] = []
    audit: list[dict[str, Any]] = []
    for finding in findings:
        if finding["status"] != "FAIL":
            continue
        key = (finding["rule_id"], finding["dataset"])
        if key in known:
            continue
        issue_id = f"ISS-{finding['finding_id']}"
        timestamp = _now()
        created.append(
            {
                "issue_id": issue_id,
                "finding_id": finding["finding_id"],
                "rule_id": finding["rule_id"],
                "dataset_name": finding["dataset"],
                "table_name": finding["table_name"],
                "column_name": finding["column_name"],
                "issue_type": finding["dimension"],
                "severity": finding["severity"],
                "description": finding["description"],
                "detection_timestamp": timestamp,
                "status": "Open",
                "recommended_action": "",
                "resolution_notes": "",
                "verification_run_id": None,
            }
        )
        audit.append(
            {
                "audit_id": f"AUD-{issue_id}",
                "entity_type": "ISSUE",
                "entity_id": issue_id,
                "action": "ISSUE_CREATED",
                "from_status": None,
                "to_status": "Open",
                "actor": "DQ_ENGINE",
                "timestamp": timestamp,
                "rationale": f"FAIL finding {finding['finding_id']}",
                "run_id_ref": run_id,
            }
        )
        known.add(key)

    append_rows(spark, created, issues_path)
    append_rows(spark, audit, Path(gold_dir) / "gold_audit_log")
    return created


def _verification_passes(
    issue: dict[str, Any], verification_run_id: str, gold_dir: str | Path
) -> bool:
    path = Path(gold_dir) / "gold_dq_finding"
    if not DeltaTable.is_deltatable(str(path)):
        return False
    findings = DeltaTable(str(path)).to_pyarrow_table(engine="datafusion").to_pylist()
    matching = [
        row
        for row in findings
        if row["run_id"] == verification_run_id
        and row["rule_id"] == issue["rule_id"]
        and row["dataset"] == issue["dataset_name"]
    ]
    return bool(matching) and all(row["status"] == "PASS" for row in matching)


def transition_issue(
    issue_id: str,
    to_status: str,
    *,
    actor: str,
    rationale: str,
    verification_run_id: str | None = None,
    gold_dir: str | Path = "data/gold",
) -> dict[str, Any]:
    """Move an issue through its lifecycle, enforcing the resolution gate.

    Raises ValueError with a stable code for illegal transitions or missing /
    failed verification. The AI assistant cannot call this endpoint.
    """
    issue = get_issue(issue_id, gold_dir)
    if issue is None:
        raise ValueError(f"ISSUE_NOT_FOUND: {issue_id}")
    current = issue["status"]
    if to_status not in ALLOWED_TRANSITIONS.get(current, set()):
        raise ValueError(f"ILLEGAL_TRANSITION: {current}->{to_status}")

    if to_status == "Resolved":
        if not verification_run_id:
            raise ValueError("VERIFICATION_REQUIRED")
        if not _verification_passes(issue, verification_run_id, gold_dir):
            raise ValueError("VERIFICATION_FAILED")

    updated = dict(issue)
    updated["status"] = to_status
    if to_status == "Resolved":
        updated["verification_run_id"] = verification_run_id
        updated["resolution_notes"] = rationale
    elif to_status == "Open":
        updated["verification_run_id"] = None

    rows = [_replace(updated, row) for row in _read_issues(gold_dir)]
    path = Path(gold_dir) / "gold_dq_issue"
    write_deltalake(
        str(path),
        pa.Table.from_pylist(rows, schema=SCHEMAS["gold_dq_issue"]),
        mode="overwrite",
    )

    append_rows(
        None,
        [
            {
                "audit_id": f"AUD-{uuid4_short()}-{issue_id}",
                "entity_type": "ISSUE",
                "entity_id": issue_id,
                "action": "STATUS_CHANGE",
                "from_status": current,
                "to_status": to_status,
                "actor": actor,
                "timestamp": _now(),
                "rationale": rationale,
                "run_id_ref": verification_run_id,
            }
        ],
        Path(gold_dir) / "gold_audit_log",
    )
    return updated


def _replace(updated: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
    return updated if row["issue_id"] == updated["issue_id"] else row


def uuid4_short() -> str:
    import uuid

    return uuid.uuid4().hex[:10]
