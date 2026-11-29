# Databricks Deployment Guide
## Saudi World Cup 2034 – AI Data Quality Assistant

> **Current model (after migration):** the workspace uses a **Databricks Git Folder** that mirrors this GitHub repo at `/Shared/SWC2034-DQ-git`, and a **Databricks Asset Bundle** (`databricks.yml`) that owns the Job and Dashboard. Earlier REST-created copies were removed.

| Field | Value |
|---|---|
| Document ID | DEP-SWC2034-DQ-011 |
| Version | 1.0 |
| Status | Deployed and verified |
| Workspace | `https://dbc-c46104c4-4222.cloud.databricks.com` |
| Workspace path | `/Shared/SWC2034-DQ` |
| SQL warehouse | `fc13a31d339edd97` (Serverless Starter Warehouse) |
| Catalog / schema / volume | `workspace.swc2034_dq.gold` |

> Security: the PAT is stored only in `.databricks_token` (git-ignored). It never appears in code, config, logs, or documentation.

---

## 1. Why REST API instead of the SDK

The repository contains a local package named `databricks/` (the PySpark processing layer). Importing `databricks.sdk` resolves to that local package first, so the deployment script uses the **Databricks REST API directly** via `requests`. No source folder had to be renamed.

## 2. Deployment target

Public DBFS root is **disabled** in this workspace. The deployment therefore uses **Unity Catalog Volumes**:

- Files are uploaded through the Files API to `Volumes/workspace/swc2034_dq/gold/...`.
- Gold Delta folders are registered as **managed UC tables** via `CREATE OR REPLACE TABLE ... AS SELECT * FROM delta.\`/Volumes/...\``.
- Declaring external tables inside managed volume storage is rejected by Unity Catalog, so managed tables are used instead.

## 3. What gets deployed

| Local artifact | Workspace destination |
|---|---|
| `dashboards/dq_dashboard_notebook.py` | `/Shared/SWC2034-DQ/dq_dashboard_notebook` (notebook, `gold_path` rewritten to the volume) |
| `dashboards/dq_queries.sql` | `/Shared/SWC2034-DQ/dq_queries.sql` |
| Python/YAML/Markdown sources (87 files) | `/Shared/SWC2034-DQ/repo/...` |
| `data/synthetic/*.csv`, `manifest.json` | `/Shared/SWC2034-DQ/data/synthetic/...` |
| `notebooks/*.py` | `/Shared/SWC2034-DQ/notebooks/00_setup` … `04_assistant` |
| `data/gold/gold_dq_finding` | `workspace.swc2034_dq.gold_dq_finding` |
| `data/gold/gold_dq_issue` | `workspace.swc2034_dq.gold_dq_issue` |
| `data/gold/gold_dq_metric` | `workspace.swc2034_dq.gold_dq_metric` |
| `data/gold/gold_dataset_health` | `workspace.swc2034_dq.gold_dataset_health` |
| `data/gold/gold_dq_trend` | `workspace.swc2034_dq.gold_dq_trend` |
| `data/gold/gold_dq_issue_summary` | `workspace.swc2034_dq.gold_dq_issue_summary` |

## 4. How to redeploy

1. Run the local pipeline so `data/gold` is current.
2. Put a valid PAT in `.databricks_token` (git-ignored).
3. Run:
```powershell
python -m scripts.deploy_databricks
```
4. The script prints `DEPLOYMENT_OK` and a verification query result.

## 5. Config

`config/databricks.yaml` holds only non-secret values (host, workspace path, warehouse ID, catalog/schema/volume). Override them there if the workspace changes.

## 6. Verification result

```
attendance_ticket  CRITICAL  score=49
match              CRITICAL  score=49
transportation_trip CRITICAL  score=49
stadium            HEALTHY   score=100
```

This matches the local Gold tables exactly, confirming the deployment is faithful.

## 7. Dashboard usage

Open `/Shared/SWC2034-DQ/dq_dashboard_notebook` in the workspace, attach the SQL warehouse, and run all cells. Each SQL cell can be converted into a visualization with Databricks widgets.

An **AI/BI Dashboard object** is also created and published:

- Name: `SWC2034 Data Quality Dashboard`
- Path: `/Shared/SWC2034-DQ/SWC2034 Data Quality Dashboard.lvdash.json`
- ID: `01f1ebc1c83316a8a47b2dd4351ecf87`
- Warehouse: `fc13a31d339edd97`
- 6 datasets / widgets: overall status, issues by severity, issues by dataset, quality trend (line chart), violations and rates, failed rules.

It appears under the workspace **Dashboards** tab. Recreate or update it with:
```powershell
python -m scripts.create_dashboard
```

## 8. Pipeline notebooks (entry points only)

| Notebook | Calls |
|---|---|
| `00_setup` | Adds `/Shared/SWC2034-DQ/repo` to `sys.path` |
| `01_ingest` | `ingestion.ingest_dataset` on workspace synthetic files |
| `02_silver` | `databricks.silver.run_silver.TRANSFORMS` with the workspace Spark session |
| `03_validate` | `data_quality.validation.run_validation` with workspace paths |
| `04_assistant` | `ai_assistant.assistant.ask` / `analyze_issue` (read-only) |

These notebooks contain no duplicated business logic. GitHub/local files remain the single source of truth; the CLI and the notebooks are two entry points to the same modules.

## 9. Pipeline Job

A **serverless Databricks Job** chains the notebooks in order:

| Task | Depends on |
|---|---|
| `ingest` | — |
| `silver` | `ingest` |
| `validate` | `silver` |
| `assistant` | `validate` |

| Field | Value |
|---|---|
| Job name | `SWC2034 DQ Pipeline` |
| Job ID | `758533224138817` |
| Compute | Serverless (workspace does not allow classic job clusters) |
| Recreate / update | `python -m scripts.create_job` |

The job is now owned by the **Asset Bundle** `databricks.yml`, not by `scripts/create_job.py`. The old REST-created job/dashboard were deleted before the bundle deploy.

## 10. Git Folder + Asset Bundle (current)

| Item | Value |
|---|---|
| Git folder | `/Shared/SWC2034-DQ-git` (mirrors the public GitHub repo, branch `main`) |
| Bundle | `swc2034_dq`, target `dev` |
| Bundle path | `/Workspace/Users/1ibshasan@gmail.com/.bundle/swc2034_dq/dev` |
| Job (dev) | `873003815142421` — `[dev 1ibshasan] SWC2034 DQ Pipeline` |
| Dashboard (dev) | `01f1ebe200e31979be7f33e42fd1d706` — published |

Commands:

```powershell
$env:DATABRICKS_HOST = "https://dbc-c46104c4-4222.cloud.databricks.com"
$env:DATABRICKS_TOKEN = (Get-Content .databricks_token).Trim()
databricks bundle validate
databricks bundle deploy
databricks bundle run swc2034_pipeline
```

GitHub remains the source of truth; the Git folder reflects it and the bundle deploys the workspace resources. No tokens are stored in either file.
