# Data Quality Dashboard (Databricks-ready)

This folder contains the reporting layer for the AI Data Quality Assistant.

## Files

| File | Purpose |
|---|---|
| `dq_queries.sql` | Plain SQL queries over the Gold DQ tables. |
| `dq_dashboard_notebook.py` | Databricks notebook with markdown + SQL cells and widget-friendly results. |

## How to use on Databricks

This project is already deployed to the configured workspace. The deployment is repeatable via:

```powershell
python -m scripts.deploy_databricks
```

It creates:

- Workspace notebook: `/Shared/SWC2034-DQ/dq_dashboard_notebook`
- Workspace SQL file: `/Shared/SWC2034-DQ/dq_queries.sql`
- UC tables: `workspace.swc2034_dq.gold_*`
- UC volume files: `Volumes/workspace/swc2034_dq/gold/...`

Open the notebook in the workspace, attach the SQL warehouse, and run all cells. Each SQL result can be turned into a visualization with the built-in widgets.

See `docs/architecture/DATABRICKS_DEPLOYMENT.md` for the full target and security notes.

## Tables consumed

- `gold_dataset_health` — overall status per dataset (HEALTHY / DEGRADED / CRITICAL).
- `gold_dq_metric` — completeness, uniqueness, validity, consistency, timeliness, base/published score.
- `gold_dq_issue` — issue lifecycle and severity.
- `gold_dq_finding` — per-rule evidence and failed counts.
- `gold_dq_trend` — one row per dataset per validation run.
- `gold_dq_issue_summary` — grouped issue counts by severity, dataset, and dimension.

## Local alternative

The same tables are readable locally with deltalake:

```python
from deltalake import DeltaTable
rows = DeltaTable("data/gold/gold_dataset_health").to_pyarrow_table(engine="datafusion").to_pylist()
```

No Databricks workspace is required to build or test the pipeline; this dashboard layer is simply import-ready when one is available.
