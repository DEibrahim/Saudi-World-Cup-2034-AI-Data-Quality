"""Print the dashboard query results locally using Spark SQL.

Usage (from repository root):
    python -m dashboards.preview_dashboard [--gold-dir data/gold]
"""

from __future__ import annotations

import argparse
from pathlib import Path

from databricks.common import build_spark, read_delta

TABLES = (
    "gold_dataset_health",
    "gold_dq_metric",
    "gold_dq_issue",
    "gold_dq_finding",
    "gold_dq_trend",
    "gold_dq_issue_summary",
)

QUERIES = {
    "1) Overall data quality status": """
        SELECT dataset_name, health_status, published_score,
               open_issue_count, critical_issue_count
        FROM gold_dataset_health
        WHERE run_id = (SELECT MAX(run_id) FROM gold_dataset_health)
        ORDER BY published_score ASC
    """,
    "2) Issues by severity": """
        SELECT severity,
               COUNT(*) AS total_issues,
               SUM(CASE WHEN status <> 'Resolved' THEN 1 ELSE 0 END) AS open_issues
        FROM gold_dq_issue
        GROUP BY severity
        ORDER BY total_issues DESC
    """,
    "3) Issues by dataset and dimension": """
        SELECT severity, dataset_name, dimension, open_count, total_count
        FROM gold_dq_issue_summary
        WHERE run_id = (SELECT MAX(run_id) FROM gold_dq_issue_summary)
        ORDER BY open_count DESC
    """,
    "4) Quality trend": """
        SELECT computed_at, dataset_name, published_score, health_status
        FROM gold_dq_trend
        ORDER BY computed_at, dataset_name
    """,
    "5) Duplicate and integrity violations": """
        SELECT dataset_name, duplicate_count, integrity_violations,
               completeness_rate, uniqueness_rate, validity_rate,
               consistency_rate, timeliness_rate
        FROM gold_dq_metric
        WHERE run_id = (SELECT MAX(run_id) FROM gold_dq_metric)
        ORDER BY published_score ASC
    """,
    "6) Recent failed rules with evidence counts": """
        SELECT rule_id, dimension, dataset, severity, checked_count, failed_count
        FROM gold_dq_finding
        WHERE run_id = (SELECT MAX(run_id) FROM gold_dq_finding)
          AND status = 'FAIL'
        ORDER BY failed_count DESC
    """,
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Preview data quality dashboard results")
    parser.add_argument("--gold-dir", default="data/gold")
    args = parser.parse_args()

    spark = build_spark("swc2034-dashboard-preview")
    try:
        for table in TABLES:
            read_delta(spark, Path(args.gold_dir) / table).createOrReplaceTempView(table)
        for title, sql in QUERIES.items():
            print(f"\n=== {title} ===")
            spark.sql(sql).show(truncate=False)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
