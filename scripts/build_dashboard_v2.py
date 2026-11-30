"""Build the v2 AI/BI dashboard definition for the SWC2034 DQ platform.

Design: headline KPIs -> diagnostic charts -> evidence tables -> real data.
Output: dashboards/swc2034_dq.lvdash.json (the source of truth for the bundle).
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
T = "workspace.swc2034_dq"

# Semantic colors: failures red, healthy green, medium amber.
RED = "#FF7E5C"
GREEN = "#99DDB4"
AMBER = "#FFC998"


def dataset(name, display, sql):
    return {"name": name, "displayName": display, "queryLines": [sql.strip() + "\n"]}


def widget(name, ds, fields, spec, position, *, filters=None):
    query = {"datasetName": ds, "fields": fields, "disaggregated": spec["widgetType"] == "table"}
    if filters:
        query["filters"] = [{"expression": expression} for expression in filters]
    return {
        "widget": {
            "name": name,
            "queries": [{"name": "main_query", "query": query}],
            "spec": spec,
        },
        "position": position,
    }


def counter(name, title, field, ds, x, *, fmt=None, description=None):
    frame = {"showTitle": True, "title": title}
    if description:
        frame.update(showDescription=True, description=description)
    value = {"fieldName": field, "displayName": title}
    if fmt:
        value["format"] = fmt
    return widget(
        name,
        ds,
        [{"name": field, "expression": f"`{field}`"}],
        {"version": 2, "widgetType": "counter", "encodings": {"value": value}, "frame": frame},
        {"x": x, "y": 0, "width": 3, "height": 3},
    )


def table(name, title, ds, field_list, x, y, width, height):
    return widget(
        name,
        ds,
        [{"name": f, "expression": f"`{f}`"} for f in field_list],
        {
            "version": 2,
            "widgetType": "table",
            "encodings": {
                "columns": [{"fieldName": f, "displayName": f.replace("_", " ").title()} for f in field_list]
            },
            "frame": {"showTitle": True, "title": title},
        },
        {"x": x, "y": y, "width": width, "height": height},
    )


def build() -> dict:
    run = f"(SELECT MAX(run_id) FROM {T}.gold_dq_metric)"

    datasets = [
        dataset(
            "kpis",
            "Headline KPIs",
            f"""
            SELECT
              COUNT(*) AS datasets_scored,
              SUM(critical_issue_count) AS critical_issues,
              SUM(CASE WHEN health_status = 'CRITICAL' THEN 1 ELSE 0 END) AS critical_datasets,
              (SELECT COUNT(*) FROM {T}.gold_dq_issue
                WHERE status IN ('Open','In Progress')) AS open_issues
            FROM {T}.gold_dataset_health
            WHERE run_id = {run}
            """,
        ),
        dataset(
            "health_status",
            "Health status by dataset",
            f"""
            SELECT dataset_name, health_status, published_score,
                   critical_issue_count, open_issue_count
            FROM {T}.gold_dataset_health
            WHERE run_id = {run}
            ORDER BY published_score ASC
            """,
        ),
        dataset(
            "severity_mix",
            "Issues by severity",
            f"""
            SELECT severity, COUNT(*) AS issues
            FROM {T}.gold_dq_issue
            WHERE status IN ('Open','In Progress')
            GROUP BY severity
            ORDER BY issues DESC
            """,
        ),
        dataset(
            "dimension_mix",
            "Issues by quality dimension",
            f"""
            SELECT issue_type AS dimension, COUNT(*) AS issues
            FROM {T}.gold_dq_issue
            WHERE status IN ('Open','In Progress')
            GROUP BY issue_type
            ORDER BY issues DESC
            """,
        ),
        dataset(
            "quality_trend",
            "Quality trend",
            f"""
            SELECT computed_at, dataset_name, published_score
            FROM {T}.gold_dq_trend
            ORDER BY computed_at, dataset_name
            """,
        ),
        dataset(
            "failed_rules",
            "Failed rules",
            f"""
            SELECT rule_id, dimension, dataset, severity, checked_count, failed_count
            FROM {T}.gold_dq_finding
            WHERE run_id = {run} AND status = 'FAIL'
            ORDER BY failed_count DESC
            """,
        ),
        dataset(
            "history_summary",
            "Historical data summary",
            f"""
            SELECT COUNT(*) AS matches, MIN(match_year) AS first_year,
                   MAX(match_year) AS last_year,
                   COUNT(DISTINCT team_name) AS teams
            FROM (
              SELECT match_year, home_team_name AS team_name
              FROM {T}.gold_match_history_analytics
              UNION
              SELECT match_year, away_team_name AS team_name
              FROM {T}.gold_match_history_analytics
            )
            """,
        ),
        dataset(
            "history_matches",
            "Historical matches",
            f"""
            SELECT match_id, match_year, stage, home_team_name, away_team_name,
                   home_goals, away_goals, result
            FROM {T}.gold_match_history_analytics
            ORDER BY match_year DESC, match_id DESC
            LIMIT 50
            """,
        ),
    ]

    layout = []

    # Header
    layout.append(
        {
            "widget": {
                "name": "header",
                "multilineTextboxSpec": {
                    "lines": [
                        "# Saudi World Cup 2034 - Data Quality Control Tower\n",
                        "\n",
                        "Independent educational simulation. 2034 operational data is SYNTHETIC; "
                        "the historical match domain is PUBLIC_HISTORICAL (Kaggle, CC BY-SA 4.0).",
                    ]
                },
            },
            "position": {"x": 0, "y": 0, "width": 12, "height": 2},
        }
    )

    # KPI row
    layout.append(counter("kpi_datasets", "Datasets scored", "datasets_scored", "kpis", 0))
    layout.append(
        counter(
            "kpi_critical",
            "Critical issues",
            "critical_issues",
            "kpis",
            3,
            description="Open or In Progress, severity Critical",
        )
    )
    layout.append(counter("kpi_critical_ds", "CRITICAL datasets", "critical_datasets", "kpis", 6))
    layout.append(counter("kpi_open", "Open issues", "open_issues", "kpis", 9))

    # Health table with conditional score coloring
    health_table = table(
        "health_status",
        "Dataset health (latest run)",
        "health_status",
        ["dataset_name", "health_status", "published_score", "critical_issue_count", "open_issue_count"],
        0,
        3,
        7,
        6,
    )
    columns = health_table["widget"]["spec"]["encodings"]["columns"]
    columns[1]["style"] = {
        "type": "basic",
        "rules": [
            {
                "condition": {"operand": {"type": "data-value", "value": "CRITICAL"}, "operator": "=="},
                "backgroundColor": RED,
            },
            {
                "condition": {"operand": {"type": "data-value", "value": "HEALTHY"}, "operator": "=="},
                "backgroundColor": GREEN,
            },
        ],
    }
    columns[2]["style"] = {
        "type": "basic",
        "rules": [
            {
                "condition": {"operand": {"type": "data-value", "value": "50"}, "operator": "<"},
                "backgroundColor": RED,
            },
            {
                "condition": {"operand": {"type": "data-value", "value": "90"}, "operator": ">="},
                "backgroundColor": GREEN,
            },
        ],
    }
    layout.append(health_table)

    # Severity pie
    layout.append(
        widget(
            "severity_mix",
            "severity_mix",
            [
                {"name": "severity", "expression": "`severity`"},
                {"name": "issues", "expression": "`issues`"},
            ],
            {
                "version": 3,
                "widgetType": "pie",
                "encodings": {
                    "angle": {"fieldName": "issues", "scale": {"type": "quantitative"}},
                    "color": {
                        "fieldName": "severity",
                        "scale": {
                            "type": "categorical",
                            "mappings": [
                                {"value": "Critical", "color": RED},
                                {"value": "High", "color": AMBER},
                                {"value": "Medium", "color": GREEN},
                            ],
                        },
                    },
                    "label": {"show": True},
                },
                "frame": {"showTitle": True, "title": "Open issues by severity"},
            },
            {"x": 7, "y": 3, "width": 5, "height": 6},
        )
    )

    # Quality trend line with target annotation
    trend = widget(
        "quality_trend",
        "quality_trend",
        [
            {"name": "published_score", "expression": "`published_score`"},
            {"name": "computed_at", "expression": "`computed_at`"},
            {"name": "dataset_name", "expression": "`dataset_name`"},
        ],
        {
            "version": 3,
            "widgetType": "line",
            "encodings": {
                "x": {"fieldName": "computed_at", "scale": {"type": "temporal"}},
                "y": {"fieldName": "published_score", "scale": {"type": "quantitative"}},
                "color": {"fieldName": "dataset_name", "scale": {"type": "categorical"}},
            },
            "annotations": [
                {
                    "type": "horizontal-line",
                    "encodings": {
                        "y": {"dataValue": "49", "dataType": "INTEGER"},
                        "label": {"value": "Critical cap (49)"},
                        "color": {"value": RED},
                    },
                }
            ],
            "frame": {"showTitle": True, "title": "Published quality score over validation runs"},
        },
        {"x": 0, "y": 9, "width": 12, "height": 6},
    )
    layout.append(trend)

    # Dimension bar + failed rules table
    layout.append(
        widget(
            "dimension_mix",
            "dimension_mix",
            [
                {"name": "dimension", "expression": "`dimension`"},
                {"name": "issues", "expression": "`issues`"},
            ],
            {
                "version": 3,
                "widgetType": "bar",
                "encodings": {
                    "x": {"fieldName": "dimension", "scale": {"type": "categorical"}},
                    "y": {"fieldName": "issues", "scale": {"type": "quantitative"}},
                },
                "frame": {"showTitle": True, "title": "Open issues by DQ dimension"},
            },
            {"x": 0, "y": 15, "width": 5, "height": 6},
        )
    )
    layout.append(table("failed_rules", "Failed rules - evidence counts", "failed_rules", ["rule_id", "dimension", "dataset", "severity", "checked_count", "failed_count"], 5, 15, 7, 6))

    # Real historical data section
    layout.append(
        {
            "widget": {
                "name": "history_header",
                "multilineTextboxSpec": {
                    "lines": [
                        "## Real public historical data\n",
                        "\n",
                        "335 FIFA World Cup matches (1990-2022), Kaggle CC BY-SA 4.0. "
                        "This is the only real dataset; all 2034 operational data remains synthetic.",
                    ]
                },
            },
            "position": {"x": 0, "y": 21, "width": 12, "height": 2},
        }
    )
    layout.append(
        widget(
            "history_summary",
            "history_summary",
            [
                {"name": f, "expression": f"`{f}`"}
                for f in ("matches", "first_year", "last_year", "teams")
            ],
            {
                "version": 2,
                "widgetType": "table",
                "encodings": {
                    "columns": [
                        {"fieldName": f, "displayName": f.replace("_", " ").title()}
                        for f in ("matches", "first_year", "last_year", "teams")
                    ]
                },
                "frame": {"showTitle": True, "title": "Historical dataset at a glance"},
            },
            {"x": 0, "y": 23, "width": 12, "height": 3},
        )
    )
    layout.append(
        table(
            "history_matches",
            "Recent historical matches",
            "history_matches",
            ["match_id", "match_year", "stage", "home_team_name", "away_team_name", "home_goals", "away_goals", "result"],
            0,
            26,
            12,
            7,
        )
    )

    return {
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


def main() -> None:
    target = ROOT / "dashboards" / "swc2034_dq.lvdash.json"
    payload = build()
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"WROTE {target.relative_to(ROOT)}: {len(payload['datasets'])} datasets, {len(payload['pages'][0]['layout'])} widgets")


if __name__ == "__main__":
    main()
