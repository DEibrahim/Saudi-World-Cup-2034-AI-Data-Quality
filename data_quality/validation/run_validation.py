"""Validate Silver datasets and publish findings, issues, and metrics to Gold.

Usage (from repository root):
    python -m data_quality.validation.run_validation [--silver-dir data/silver] [--gold-dir data/gold]
"""

from __future__ import annotations

import argparse
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pyspark.sql import DataFrame, SparkSession, functions as F

from data_quality.common import append_rows
from data_quality.issue_management.issue_manager import create_issues, get_issues
from data_quality.metrics.monitoring import build_reporting_tables
from data_quality.metrics.scoring import compute_metrics
from data_quality.rules import checks
from data_quality.rules.catalog import RuleCatalog, RuleSpec, load_rules
from databricks.common import build_spark, read_delta, write_delta

DATASETS = ("stadium", "match", "attendance_ticket", "transportation_trip", "match_history")


def new_run_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    return f"val-{stamp}-{uuid.uuid4().hex[:8]}"


def _load_frames(spark: SparkSession, silver_dir: str | Path) -> dict[str, DataFrame]:
    return {name: read_delta(spark, Path(silver_dir) / f"silver_{name}") for name in DATASETS}


def _enrich_attendance(frames: dict[str, DataFrame]) -> DataFrame:
    """Attach stadium capacity so DQ-A03 can compare attendance with capacity."""
    attendance = frames["attendance_ticket"].alias("att")
    # Deduplicate dimensions first: a duplicated match_id must not multiply
    # attendance rows during the capacity join.
    matches = (
        frames["match"]
        .select("match_id", "stadium_id")
        .dropDuplicates(["match_id"])
        .select(
            F.col("match_id").alias("_dq_match_id"),
            F.col("stadium_id").alias("_dq_stadium_id"),
        )
        .alias("m")
    )
    stadiums = (
        frames["stadium"]
        .select("stadium_id", "capacity")
        .dropDuplicates(["stadium_id"])
        .select(
            F.col("stadium_id").alias("_dq_s_stadium_id"),
            F.col("capacity").alias("capacity"),
        )
        .alias("s")
    )
    return (
        attendance.join(matches, F.col("att.match_id") == F.col("m._dq_match_id"), "left")
        .join(stadiums, F.col("m._dq_stadium_id") == F.col("s._dq_s_stadium_id"), "left")
        .select(F.col("att.*"), F.col("capacity"))
    )


def _run_check(
    rule: RuleSpec, df: DataFrame, frames: dict[str, DataFrame], catalog: RuleCatalog
):
    if rule.check == "fk_exists":
        return checks.fk_exists(df, frames[rule.params["parent"]], rule.columns)
    if rule.check == "freshness":
        row = df.select("source_as_of", "platform_as_of").first()
        lag = 0.0
        if row is not None:
            lag = (row["platform_as_of"] - row["source_as_of"]).total_seconds() / 3600
        return checks.freshness(lag, rule.params["sla_hours"])
    func = getattr(checks, rule.check)
    if rule.check in {"date_window", "allowed_values", "value_range"}:
        return func(df, rule.columns, rule.params)
    return func(df, rule.columns)


def execute_rules(
    spark: SparkSession,
    silver_dir: str | Path,
    catalog: RuleCatalog,
    run_id: str,
) -> list[dict[str, Any]]:
    frames = _load_frames(spark, silver_dir)
    enriched_attendance = _enrich_attendance(frames)
    detected_at = datetime.now(timezone.utc).replace(tzinfo=None)
    findings: list[dict[str, Any]] = []

    for rule in catalog.rules:
        df = (
            enriched_attendance
            if rule.dataset == "attendance_ticket" and rule.check == "less_or_equal"
            else frames[rule.dataset]
        )
        checked, failed, evidence = _run_check(rule, df, frames, catalog)
        status = "FAIL" if failed > 0 else "PASS"
        findings.append(
            {
                "finding_id": f"{run_id}-{rule.id}",
                "run_id": run_id,
                "rule_id": rule.id,
                "rule_version": catalog.version,
                "dimension": rule.dimension,
                "dataset": rule.dataset,
                "table_name": f"silver_{rule.dataset}",
                "column_name": ",".join(rule.columns),
                "status": status,
                "checked_count": int(checked),
                "failed_count": int(failed),
                "severity": rule.severity,
                "evidence": json.dumps(evidence, sort_keys=True, default=str),
                "description": rule.description,
                "detected_at": detected_at,
            }
        )
    return findings


def run_validation(
    spark: SparkSession,
    *,
    silver_dir: str | Path = "data/silver",
    gold_dir: str | Path = "data/gold",
    rules_path: str | Path = "config/dq_rules.yaml",
    scoring_path: str | Path = "config/scoring.yaml",
) -> dict[str, Any]:
    catalog = load_rules(rules_path, scoring_path)
    run_id = new_run_id()
    findings = execute_rules(spark, silver_dir, catalog, run_id)

    append_rows(spark, findings, Path(gold_dir) / "gold_dq_finding")
    created_issues = create_issues(spark, findings, gold_dir, run_id)
    # Health must reflect ALL open issues, not only those created in this run.
    open_issues = [
        issue
        for issue in get_issues(gold_dir)
        if issue["status"] in {"Open", "In Progress"}
    ]
    metrics, health = compute_metrics(findings, open_issues, catalog.scoring, run_id)
    append_rows(spark, metrics, Path(gold_dir) / "gold_dq_metric")
    append_rows(spark, health, Path(gold_dir) / "gold_dataset_health")

    # Curated analytics for the real historical matches, readable from UC too.
    history = read_delta(spark, Path(silver_dir) / "silver_match_history")
    history_ok = history.filter(F.col("quality_flag") == "OK").select(
        "match_id",
        "match_year",
        "stage",
        "home_team_name",
        "away_team_name",
        "home_goals",
        "away_goals",
        "result",
        "venue",
        "run_id",
    )
    write_delta(history_ok, Path(gold_dir) / "gold_match_history_analytics")

    reporting = build_reporting_tables(gold_dir)

    return {
        "run_id": run_id,
        "rules_executed": len(findings),
        "failed_findings": sum(1 for finding in findings if finding["status"] == "FAIL"),
        "critical_findings": sum(
            1 for finding in findings if finding["status"] == "FAIL" and finding["severity"] == "Critical"
        ),
        "issues_created": len(created_issues),
        "datasets_scored": len(metrics),
        "trend_rows": reporting["trend_rows"],
        "summary_rows": reporting["summary_rows"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run deterministic data quality validation")
    parser.add_argument("--silver-dir", default="data/silver")
    parser.add_argument("--gold-dir", default="data/gold")
    parser.add_argument("--rules", default="config/dq_rules.yaml")
    parser.add_argument("--scoring", default="config/scoring.yaml")
    args = parser.parse_args()

    spark = build_spark("swc2034-dq-validation")
    try:
        summary = run_validation(
            spark,
            silver_dir=args.silver_dir,
            gold_dir=args.gold_dir,
            rules_path=args.rules,
            scoring_path=args.scoring,
        )
        for key, value in summary.items():
            print(f"{key}={value}")
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
