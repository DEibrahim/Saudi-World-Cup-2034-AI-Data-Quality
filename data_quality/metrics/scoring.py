"""Data quality metrics and critical-failure-aware scoring (SRS section 7)."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Mapping

DIMENSIONS = (
    "completeness",
    "uniqueness",
    "validity",
    "consistency",
    "integrity",
    "timeliness",
)


def _rate(findings: list[Mapping[str, Any]], dimension: str) -> float:
    applicable = [f for f in findings if f["dimension"] == dimension and f["checked_count"] > 0]
    if not applicable:
        return 100.0
    rates = [(f["checked_count"] - f["failed_count"]) / f["checked_count"] * 100 for f in applicable]
    return round(sum(rates) / len(rates), 2)


def compute_metrics(
    findings: list[Mapping[str, Any]],
    issues: list[Mapping[str, Any]],
    scoring: Mapping[str, Any],
    run_id: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    by_dataset: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for finding in findings:
        by_dataset[finding["dataset"]].append(finding)

    open_issues: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for issue in issues:
        if issue["status"] in {"Open", "In Progress"}:
            open_issues[issue["dataset_name"]].append(issue)

    weights = scoring["weights"]
    cap = int(scoring["critical_score_cap"])
    timestamp = datetime.now(timezone.utc).replace(tzinfo=None)
    metrics: list[dict[str, Any]] = []
    health: list[dict[str, Any]] = []

    for dataset in sorted(by_dataset):
        dataset_findings = by_dataset[dataset]
        rates = {dimension: _rate(dataset_findings, dimension) for dimension in DIMENSIONS}
        base = round(
            sum(float(weights[dimension]) * rates[dimension] for dimension in DIMENSIONS), 2
        )
        critical = sum(1 for issue in open_issues[dataset] if issue["severity"] == "Critical")
        high = sum(1 for issue in open_issues[dataset] if issue["severity"] == "High")
        published = min(base, cap) if critical else base
        status = "CRITICAL" if critical else "DEGRADED" if high else "HEALTHY"

        metrics.append(
            {
                "metric_id": f"MET-{run_id}-{dataset}",
                "run_id": run_id,
                "dataset_name": dataset,
                "completeness_rate": rates["completeness"],
                "uniqueness_rate": rates["uniqueness"],
                "validity_rate": rates["validity"],
                "consistency_rate": rates["consistency"],
                "timeliness_rate": rates["timeliness"],
                "integrity_violations": sum(
                    f["failed_count"] for f in dataset_findings if f["dimension"] == "integrity"
                ),
                "duplicate_count": sum(
                    f["failed_count"] for f in dataset_findings if f["dimension"] == "uniqueness"
                ),
                "base_score": base,
                "published_score": published,
                "computed_at": timestamp,
            }
        )
        health.append(
            {
                "health_id": f"HLTH-{run_id}-{dataset}",
                "run_id": run_id,
                "dataset_name": dataset,
                "health_status": status,
                "open_issue_count": len(open_issues[dataset]),
                "critical_issue_count": critical,
                "published_score": published,
                "computed_at": timestamp,
            }
        )
    return metrics, health
