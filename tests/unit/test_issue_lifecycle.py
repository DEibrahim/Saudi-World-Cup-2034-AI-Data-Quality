"""Phase 7 tests: issue state machine, verification gate, and reporting tables."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from deltalake import DeltaTable

from data_generation.generate_all import generate_all
from data_quality.issue_management.issue_manager import transition_issue
from data_quality.validation.run_validation import run_validation
from databricks.common import build_spark
from databricks.silver.run_silver import TRANSFORMS
from ingestion.ingest import ingest_dataset

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config" / "generation.yaml"
REGISTRY = yaml.safe_load((ROOT / "config" / "datasets.yaml").read_text(encoding="utf-8"))["datasets"]


def load_all(base: Path, generated: Path, bronze: str, silver: str) -> None:
    manifest = generate_all(CONFIG, generated)
    for dataset, spec in REGISTRY.items():
        ingest_dataset(
            dataset,
            spec,
            generated / f"{dataset}.csv",
            manifest["datasets"][dataset],
            bronze_dir=base / bronze,
            metadata_path=base / f"{bronze}_runs.jsonl",
            quarantine_dir=base / f"{bronze}_quarantine",
            platform_as_of=manifest["platform_as_of"],
        )


@pytest.fixture(scope="module")
def pipeline(tmp_path_factory):
    base = tmp_path_factory.mktemp("issue_lifecycle")
    load_all(base, base / "generated", "bronze", "silver")

    # A clean run provides PASS findings for verification.
    clean_config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    clean_config["defects"] = {key: 0 for key in clean_config["defects"]}
    clean_config_path = base / "clean_generation.yaml"
    clean_config_path.write_text(yaml.safe_dump(clean_config), encoding="utf-8")

    manifest_clean = generate_all(clean_config_path, base / "clean_generated")
    for dataset, spec in REGISTRY.items():
        ingest_dataset(
            dataset,
            spec,
            base / "clean_generated" / f"{dataset}.csv",
            manifest_clean["datasets"][dataset],
            bronze_dir=base / "clean_bronze",
            metadata_path=base / "clean_runs.jsonl",
            quarantine_dir=base / "clean_quarantine",
            platform_as_of=manifest_clean["platform_as_of"],
        )

    spark = build_spark("swc2034-lifecycle-tests")
    try:
        for transform in TRANSFORMS.values():
            transform(spark, base / "bronze", base / "silver")
            transform(spark, base / "clean_bronze", base / "clean_silver")
        defective = run_validation(spark, silver_dir=base / "silver", gold_dir=base / "gold")
        clean = run_validation(spark, silver_dir=base / "clean_silver", gold_dir=base / "gold")
        yield base, defective, clean
    finally:
        spark.stop()


def read_gold(base: Path, table: str) -> list[dict]:
    return DeltaTable(str(base / "gold" / table)).to_pyarrow_table(engine="datafusion").to_pylist()


def issue_for_rule(base: Path, rule_id: str) -> dict:
    return next(row for row in read_gold(base, "gold_dq_issue") if row["rule_id"] == rule_id)


def test_illegal_direct_resolution(pipeline) -> None:
    base, _, clean = pipeline
    issue = issue_for_rule(base, "DQ-M01")
    with pytest.raises(ValueError, match="ILLEGAL_TRANSITION"):
        transition_issue(
            issue["issue_id"],
            "Resolved",
            actor="Data Steward",
            rationale="skip states",
            verification_run_id=clean["run_id"],
            gold_dir=base / "gold",
        )


def test_verification_gate(pipeline) -> None:
    base, _, clean = pipeline
    issue = issue_for_rule(base, "DQ-M02")
    issue_id = issue["issue_id"]

    transition_issue(issue_id, "In Progress", actor="Data Steward", rationale="investigating", gold_dir=base / "gold")
    with pytest.raises(ValueError, match="VERIFICATION_REQUIRED"):
        transition_issue(issue_id, "Resolved", actor="Data Steward", rationale="fix done", gold_dir=base / "gold")
    with pytest.raises(ValueError, match="VERIFICATION_FAILED"):
        transition_issue(
            issue_id,
            "Resolved",
            actor="Data Steward",
            rationale="fix done",
            verification_run_id="val-does-not-exist",
            gold_dir=base / "gold",
        )

    resolved = transition_issue(
        issue_id,
        "Resolved",
        actor="Data Steward",
        rationale="re-run passed",
        verification_run_id=clean["run_id"],
        gold_dir=base / "gold",
    )
    assert resolved["status"] == "Resolved"
    assert resolved["verification_run_id"] == clean["run_id"]


def test_reopen_after_regression(pipeline) -> None:
    base, _, clean = pipeline
    issue = issue_for_rule(base, "DQ-M04")
    issue_id = issue["issue_id"]
    transition_issue(issue_id, "In Progress", actor="Data Steward", rationale="investigating", gold_dir=base / "gold")
    transition_issue(
        issue_id,
        "Resolved",
        actor="Data Steward",
        rationale="verified",
        verification_run_id=clean["run_id"],
        gold_dir=base / "gold",
    )
    reopened = transition_issue(
        issue_id, "Open", actor="Data Steward", rationale="regression detected", gold_dir=base / "gold"
    )
    assert reopened["status"] == "Open"
    assert reopened["verification_run_id"] is None


def test_status_changes_are_audited(pipeline) -> None:
    base, _, _ = pipeline
    changes = [row for row in read_gold(base, "gold_audit_log") if row["action"] == "STATUS_CHANGE"]
    assert changes
    assert all(row["actor"] == "Data Steward" for row in changes)


def test_reporting_tables_are_populated(pipeline) -> None:
    base, defective, clean = pipeline
    trend = read_gold(base, "gold_dq_trend")
    assert len(trend) == defective["trend_rows"] + clean["trend_rows"]
    assert {row["health_status"] for row in trend} <= {"CRITICAL", "DEGRADED", "HEALTHY"}

    summary = read_gold(base, "gold_dq_issue_summary")
    assert summary
    assert all(row["total_count"] >= row["open_count"] for row in summary)
