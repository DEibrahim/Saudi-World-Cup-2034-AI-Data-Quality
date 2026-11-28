"""Dashboard-ready monitoring tables derived from validation outputs."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from deltalake import DeltaTable

from data_quality.common import append_rows


def _read(table: str, gold_dir: str | Path) -> list[dict[str, Any]]:
    path = Path(gold_dir) / table
    if not DeltaTable.is_deltatable(str(path)):
        return []
    return DeltaTable(str(path)).to_pyarrow_table(engine="datafusion").to_pylist()


def _date_string(value: Any) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    return str(value)[:10]


def build_reporting_tables(gold_dir: str | Path = "data/gold") -> dict[str, int]:
    """Append one trend row per dataset and grouped issue counts per run."""
    metrics = _read("gold_dq_metric", gold_dir)
    health = _read("gold_dataset_health", gold_dir)
    issues = _read("gold_dq_issue", gold_dir)
    if not metrics:
        return {"trend_rows": 0, "summary_rows": 0}

    run_id = metrics[-1]["run_id"]
    computed_at = metrics[-1]["computed_at"]
    health_by_key = {
        (row["run_id"], row["dataset_name"]): row["health_status"] for row in health
    }
    trend = [
        {
            "trend_id": f"TRD-{row['metric_id']}",
            "run_id": row["run_id"],
            "dataset_name": row["dataset_name"],
            "computed_at": row["computed_at"],
            "base_score": row["base_score"],
            "published_score": row["published_score"],
            "health_status": health_by_key.get((row["run_id"], row["dataset_name"]), "UNKNOWN"),
        }
        for row in metrics
    ]

    grouped: dict[tuple[str, str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for issue in issues:
        key = (
            run_id,
            _date_string(issue["detection_timestamp"]),
            issue["severity"],
            issue["dataset_name"],
            issue["issue_type"],
        )
        grouped[key].append(issue)

    summary: list[dict[str, Any]] = []
    for index, (key, rows) in enumerate(sorted(grouped.items())):
        run, snapshot_date, severity, dataset, dimension = key
        summary.append(
            {
                "summary_id": f"SUM-{run}-{index:04d}",
                "run_id": run,
                "snapshot_date": snapshot_date,
                "severity": severity,
                "dataset_name": dataset,
                "dimension": dimension,
                "open_count": sum(1 for row in rows if row["status"] in {"Open", "In Progress"}),
                "total_count": len(rows),
                "computed_at": computed_at or datetime.now(timezone.utc).replace(tzinfo=None),
            }
        )

    append_rows(None, trend, Path(gold_dir) / "gold_dq_trend")
    append_rows(None, summary, Path(gold_dir) / "gold_dq_issue_summary")
    return {"trend_rows": len(trend), "summary_rows": len(summary)}
