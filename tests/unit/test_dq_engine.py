"""Phase 5 tests: deterministic findings, issues, metrics, and critical override."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from deltalake import DeltaTable

from data_generation.generate_all import generate_all
from data_quality.validation.run_validation import run_validation
from databricks.common import build_spark
from databricks.silver.run_silver import TRANSFORMS
from ingestion.ingest import ingest_dataset

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config" / "generation.yaml"
REGISTRY = yaml.safe_load((ROOT / "config" / "datasets.yaml").read_text(encoding="utf-8"))["datasets"]


@pytest.fixture(scope="module")
def pipeline(tmp_path_factory):
    base = tmp_path_factory.mktemp("dq_pipeline")
    generated = base / "generated"
    manifest = generate_all(CONFIG, generated)
    for dataset, spec in REGISTRY.items():
        ingest_dataset(
            dataset,
            spec,
            generated / f"{dataset}.csv",
            manifest["datasets"][dataset],
            bronze_dir=base / "bronze",
            metadata_path=base / "metadata" / "ingestion_runs.jsonl",
            quarantine_dir=base / "quarantine",
            platform_as_of=manifest["platform_as_of"],
        )
    spark = build_spark("swc2034-dq-tests")
    try:
        for transform in TRANSFORMS.values():
            transform(spark, base / "bronze", base / "silver")
        summary = run_validation(spark, silver_dir=base / "silver", gold_dir=base / "gold")
        yield base, manifest, summary
    finally:
        spark.stop()


def read_gold(base: Path, table: str) -> list[dict]:
    return DeltaTable(str(base / "gold" / table)).to_pyarrow_table(engine="datafusion").to_pylist()


def test_validation_summary(pipeline) -> None:
    _, _, summary = pipeline
    assert summary["rules_executed"] == 25
    assert summary["failed_findings"] == 12
    assert summary["critical_findings"] == 3
    assert summary["issues_created"] == 12
    assert summary["datasets_scored"] == 4


def test_expected_rules_detected_injected_defects(pipeline) -> None:
    base, _, _ = pipeline
    findings = {row["rule_id"]: row for row in read_gold(base, "gold_dq_finding")}
    expected_failures = {
        "DQ-M01": 2,
        "DQ-M02": 2,
        "DQ-M04": 1,
        "DQ-M05": 1,
        "DQ-M06": 2,
        "DQ-A02": 4,
        "DQ-A03": 3,
        "DQ-A04": 2,
        "DQ-T03": 3,
        "DQ-T04": 3,
        "DQ-T05": 2,
        "DQ-G06": 1,
    }
    for rule_id, failed in expected_failures.items():
        assert findings[rule_id]["status"] == "FAIL", rule_id
        assert findings[rule_id]["failed_count"] == failed, rule_id


def test_issues_are_open_and_linked_to_findings(pipeline) -> None:
    base, _, _ = pipeline
    findings = {row["finding_id"] for row in read_gold(base, "gold_dq_finding") if row["status"] == "FAIL"}
    issues = read_gold(base, "gold_dq_issue")
    assert len(issues) == len(findings)
    assert all(issue["status"] == "Open" for issue in issues)
    assert all(issue["finding_id"] in findings for issue in issues)


def test_confirmed_findings_carry_evidence(pipeline) -> None:
    base, _, _ = pipeline
    for finding in read_gold(base, "gold_dq_finding"):
        if finding["status"] == "FAIL":
            assert json.loads(finding["evidence"]), finding["rule_id"]


def test_critical_failure_caps_published_score(pipeline) -> None:
    base, _, _ = pipeline
    health = {row["dataset_name"]: row for row in read_gold(base, "gold_dataset_health")}
    for dataset in ("match", "attendance_ticket", "transportation_trip"):
        assert health[dataset]["health_status"] == "CRITICAL"
        assert health[dataset]["published_score"] == 49.0
        assert health[dataset]["critical_issue_count"] == 1
    assert health["stadium"]["health_status"] == "HEALTHY"
    assert health["stadium"]["published_score"] == 100.0


def test_issue_created_audit_records(pipeline) -> None:
    base, _, _ = pipeline
    audit = [row for row in read_gold(base, "gold_audit_log") if row["action"] == "ISSUE_CREATED"]
    assert len(audit) == 12
    assert all(row["actor"] == "DQ_ENGINE" for row in audit)
