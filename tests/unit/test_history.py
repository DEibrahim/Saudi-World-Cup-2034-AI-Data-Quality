"""Tests for the real public historical match domain (Kaggle, CC BY-SA 4.0)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from deltalake import DeltaTable

from conftest import ingest_all, prepare_sources
from data_quality.validation.run_validation import run_validation
from databricks.common import build_spark, read_delta
from databricks.silver.run_silver import TRANSFORMS

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def pipeline(tmp_path_factory):
    base = tmp_path_factory.mktemp("history_pipeline")
    prepare_sources(base)
    ingest_all(base)
    spark = build_spark("swc2034-history-tests")
    try:
        for transform in TRANSFORMS.values():
            transform(spark, base / "bronze", base / "silver")
        summary = run_validation(spark, silver_dir=base / "silver", gold_dir=base / "gold")
        yield base, summary, spark
    finally:
        spark.stop()


def read_gold(base: Path, table: str) -> list[dict]:
    return DeltaTable(str(base / "gold" / table)).to_pyarrow_table(engine="datafusion").to_pylist()


def test_history_manifest_is_public_historical() -> None:
    manifest = json.loads(
        (ROOT / "data" / "raw" / "public_historical" / "manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["classification"] == "PUBLIC_HISTORICAL"
    assert manifest["license"] == "CC BY-SA 4.0"
    assert manifest["years"][0] == 1990
    assert manifest["years"][-1] == 2022
    assert "attribution" in manifest


def test_history_silver_is_standardized(pipeline) -> None:
    base, _, spark = pipeline
    silver = read_delta(spark, base / "silver" / "silver_match_history")
    rows = silver.collect()
    assert len(rows) == 20  # committed sample
    assert {row["match_year"] for row in rows} <= set(range(1990, 2023))
    assert all(row["match_id"].startswith("H-") for row in rows)
    assert all(row["home_team_id"].startswith("T-") for row in rows)
    assert "match_year" in [field.name for field in silver.schema.fields]
    assert "match_date" not in [field.name for field in silver.schema.fields]


def test_history_rules_pass(pipeline) -> None:
    base, _, _ = pipeline
    findings = {row["rule_id"]: row for row in read_gold(base, "gold_dq_finding")}
    for rule_id in ("DQ-H01", "DQ-H02", "DQ-H03", "DQ-H04", "DQ-H05", "DQ-H06"):
        assert findings[rule_id]["status"] == "PASS", rule_id
        assert findings[rule_id]["dataset"] == "match_history"


def test_history_metrics_and_analytics(pipeline) -> None:
    base, _, _ = pipeline
    metrics = {
        row["dataset_name"]: row for row in read_gold(base, "gold_dq_metric")
    }
    assert metrics["match_history"]["published_score"] == 100.0

    analytics = read_gold(base, "gold_match_history_analytics")
    assert len(analytics) == 20
    assert all("home_team_name" in row for row in analytics)
