# Data Quality Dashboard (Databricks-ready)

This folder contains the reporting layer for the AI Data Quality Assistant.

## Files

| File | Purpose |
|---|---|
| `dq_queries.sql` | Plain SQL queries over the Gold DQ tables. |
| `swc2034_dq.lvdash.json` | Versioned AI/BI dashboard source (13 widgets). Regenerate with `python -m scripts.build_dashboard_v2`. |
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

The published AI/BI dashboard itself has a single page with 13 widgets:

1. **4 KPI counters** — datasets scored, critical issues, CRITICAL datasets, open issues.
2. **Dataset health table** — conditional colors: red for CRITICAL / score &lt; 50, green for HEALTHY / score ≥ 90.
3. **Severity pie** — Critical red, High amber, Medium green.
4. **Quality trend line** — with a `49` horizontal annotation showing the critical score cap.
5. **Dimension bar** — open issues by DQ dimension.
6. **Failed rules table** — checked vs failed counts.
7. **Real historical data section** — summary + recent matches from the Kaggle dataset.

Edit `swc2034_dq.lvdash.json` locally as the source of truth, then `databricks bundle deploy` (or patch via the API) to publish.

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
