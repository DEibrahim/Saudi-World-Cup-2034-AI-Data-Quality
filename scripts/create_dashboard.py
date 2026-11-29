"""Create or update a Databricks AI/BI dashboard for the Gold DQ tables.

Uses the Lakeview dashboard API via REST. The dashboard appears in the
workspace Dashboards tab and runs on the configured SQL warehouse.

Usage (from repository root):
    python -m scripts.create_dashboard
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import requests
import yaml

ROOT = Path(__file__).resolve().parents[1]
TABLES = "workspace.swc2034_dq"

DATASETS: list[dict[str, Any]] = [
    {
        "name": "overall_status",
        "displayName": "Overall status",
        "sql": f"""
            SELECT dataset_name, health_status, published_score,
                   open_issue_count, critical_issue_count
            FROM {TABLES}.gold_dataset_health
            WHERE run_id = (SELECT MAX(run_id) FROM {TABLES}.gold_dataset_health)
            ORDER BY published_score ASC
        """,
        "fields": [
            "dataset_name", "health_status", "published_score",
            "open_issue_count", "critical_issue_count",
        ],
        "title": "Overall data quality status (latest run)",
        "widget_type": "table",
        "x": 0, "y": 0, "width": 12, "height": 5,
    },
    {
        "name": "issues_severity",
        "displayName": "Issues by severity",
        "sql": f"""
            SELECT severity, COUNT(*) AS total_issues,
                   SUM(CASE WHEN status <> 'Resolved' THEN 1 ELSE 0 END) AS open_issues
            FROM {TABLES}.gold_dq_issue
            GROUP BY severity
            ORDER BY total_issues DESC
        """,
        "fields": ["severity", "total_issues", "open_issues"],
        "title": "Issues by severity",
        "widget_type": "table",
        "x": 0, "y": 5, "width": 6, "height": 5,
    },
    {
        "name": "issues_by_dataset",
        "displayName": "Issues by dataset",
        "sql": f"""
            SELECT severity, dataset_name, dimension, open_count, total_count
            FROM {TABLES}.gold_dq_issue_summary
            WHERE run_id = (SELECT MAX(run_id) FROM {TABLES}.gold_dq_issue_summary)
            ORDER BY open_count DESC
        """,
        "fields": ["severity", "dataset_name", "dimension", "open_count", "total_count"],
        "title": "Issues by dataset and dimension",
        "widget_type": "table",
        "x": 6, "y": 5, "width": 6, "height": 5,
    },
    {
        "name": "quality_trend",
        "displayName": "Quality trend",
        "sql": f"""
            SELECT computed_at, dataset_name, published_score
            FROM {TABLES}.gold_dq_trend
            ORDER BY computed_at, dataset_name
        """,
        "fields": ["computed_at", "dataset_name", "published_score"],
        "title": "Quality trend (published score)",
        "widget_type": "line",
        "x": 0, "y": 10, "width": 12, "height": 6,
    },
    {
        "name": "violations",
        "displayName": "Violations and rates",
        "sql": f"""
            SELECT dataset_name, duplicate_count, integrity_violations,
                   completeness_rate, uniqueness_rate, validity_rate,
                   consistency_rate, timeliness_rate
            FROM {TABLES}.gold_dq_metric
            WHERE run_id = (SELECT MAX(run_id) FROM {TABLES}.gold_dq_metric)
            ORDER BY published_score ASC
        """,
        "fields": [
            "dataset_name", "duplicate_count", "integrity_violations",
            "completeness_rate", "uniqueness_rate", "validity_rate",
            "consistency_rate", "timeliness_rate",
        ],
        "title": "Duplicates, integrity violations and quality rates",
        "widget_type": "table",
        "x": 0, "y": 16, "width": 12, "height": 5,
    },
    {
        "name": "failed_rules",
        "displayName": "Failed rules",
        "sql": f"""
            SELECT rule_id, dimension, dataset, severity, checked_count, failed_count
            FROM {TABLES}.gold_dq_finding
            WHERE run_id = (SELECT MAX(run_id) FROM {TABLES}.gold_dq_finding)
              AND status = 'FAIL'
            ORDER BY failed_count DESC
        """,
        "fields": ["rule_id", "dimension", "dataset", "severity", "checked_count", "failed_count"],
        "title": "Most recent rule failures",
        "widget_type": "table",
        "x": 0, "y": 21, "width": 12, "height": 6,
    },
]


def build_serialized() -> str:
    datasets = [
        {
            "name": item["name"],
            "displayName": item["displayName"],
            "queryLines": [item["sql"].strip() + "\n"],
        }
        for item in DATASETS
    ]
    layout: list[dict[str, Any]] = []
    for item in DATASETS:
        fields = [
            {"name": field, "expression": f"`{field}`"} for field in item["fields"]
        ]
        if item["widget_type"] == "line":
            spec = {
                "version": 3,
                "widgetType": "line",
                "encodings": {
                    "x": {"fieldName": "computed_at", "scale": {"type": "temporal"}},
                    "y": {"fieldName": "published_score", "scale": {"type": "quantitative"}},
                },
                "frame": {"showTitle": True, "title": item["title"]},
            }
        else:
            spec = {
                "version": 2,
                "widgetType": "table",
                "encodings": {
                    "columns": [
                        {"fieldName": field, "displayName": field.replace("_", " ").title()}
                        for field in item["fields"]
                    ]
                },
                "frame": {"showTitle": True, "title": item["title"]},
            }
        layout.append(
            {
                "widget": {
                    "name": item["name"],
                    "queries": [
                        {
                            "name": "main_query",
                            "query": {
                                "datasetName": item["name"],
                                "fields": fields,
                                "disaggregated": item["widget_type"] == "table",
                            },
                        }
                    ],
                    "spec": spec,
                },
                "position": {
                    "x": item["x"], "y": item["y"],
                    "width": item["width"], "height": item["height"],
                },
            }
        )
    payload = {
        "datasets": datasets,
        "pages": [
            {
                "name": "main",
                "displayName": "Data Quality Overview",
                "pageType": "PAGE_TYPE_CANVAS",
                "layoutVersion": "GRID_V1",
                "layout": layout,
            }
        ],
    }
    return json.dumps(payload, separators=(",", ":"))


def load_serialized() -> str:
    """Read the versioned dashboard definition when available.

    `dashboards/swc2034_dq.lvdash.json` is the source of truth. The inline
    builder is kept only as a fallback to regenerate that file.
    """
    source = ROOT / "dashboards" / "swc2034_dq.lvdash.json"
    if source.exists():
        return json.dumps(json.loads(source.read_text(encoding="utf-8")), separators=(",", ":"))
    return build_serialized()


def main() -> None:
    config = yaml.safe_load((ROOT / "config" / "databricks.yaml").read_text(encoding="utf-8"))
    token = (ROOT / ".databricks_token").read_text(encoding="utf-8").strip()
    host = config["host"].rstrip("/")
    warehouse_id = config["warehouse_id"]
    parent_path = config["workspace_path"]
    display_name = "SWC2034 Data Quality Dashboard"

    session = requests.Session()
    session.headers.update({"Authorization": f"Bearer {token}"})
    base = f"{host}/api/2.0/lakeview/dashboards"
    params = {"dataset_catalog": "workspace", "dataset_schema": "swc2034_dq"}

    existing = session.get(base, params={"view": "DASHBOARD_VIEW_BASIC"}, timeout=60).json()
    match = next((d for d in existing.get("dashboards", []) if d["display_name"] == display_name), None)

    body = {
        "display_name": display_name,
        "warehouse_id": warehouse_id,
        "parent_path": parent_path,
        "serialized_dashboard": load_serialized(),
    }

    if match:
        dashboard_id = match["dashboard_id"]
        current = session.get(f"{base}/{dashboard_id}", timeout=60).json()
        body["etag"] = current["etag"]
        response = session.patch(f"{base}/{dashboard_id}", json=body, timeout=60)
        action = "updated"
    else:
        response = session.post(base, json=body, params=params, timeout=60)
        action = "created"

    if not response.ok:
        raise RuntimeError(f"dashboard {action} failed -> {response.status_code}: {response.text[:600]}")
    dashboard = response.json()
    print(f"DASHBOARD_{action.upper()}", dashboard["dashboard_id"], dashboard["path"])

    publish = session.post(f"{base}/{dashboard['dashboard_id']}/published", json={}, timeout=60)
    print("PUBLISH", publish.status_code, publish.text[:200])


if __name__ == "__main__":
    main()
