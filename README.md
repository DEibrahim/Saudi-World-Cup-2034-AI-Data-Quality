# Saudi World Cup 2034 — AI Data Quality Assistant

**End-to-end batch data engineering platform with a grounded LLM assistant.**

> **Independent educational and portfolio project.** Not affiliated with FIFA, the Saudi World Cup 2034 organizing committee, or any government body. All operational data is **synthetic** and clearly labeled as such.

---

## 1. Overview

This platform ingests synthetic data from three simulated World Cup operational domains, processes it through a **Medallion Lakehouse** (Bronze → Silver → Gold), runs a **deterministic Data Quality Engine**, tracks issues, and exposes an **AI Data Quality Assistant** that explains findings and answers natural-language questions — without ever modifying data or generating SQL.

| Domain | Example datasets |
|---|---|
| Match | `match`, `stadium` |
| Stadium & Attendance | `attendance_ticket` |
| Transportation | `transportation_trip` |
| Public historical (real) | `match_history` — 335 FIFA World Cup matches 1990–2022 from Kaggle, `PUBLIC_HISTORICAL`, CC BY-SA 4.0 |

See `docs/DATA_SOURCES.md` for attribution. Operational 2034 data remains synthetic because no real records exist for a future event.

**Core principle:** deterministic rules detect issues; the LLM only interprets the results.

---

## 2. Technology stack

| Layer | Technology |
|---|---|
| Language | Python 3.12 |
| Processing | PySpark 3.5.7 |
| Storage | Delta Lake (`deltalake` locally, Unity Catalog on Databricks) |
| Validation | Config-driven rules in Python/PySpark |
| AI | OpenAI-compatible LLM API + read-only orchestration |
| Reporting | Databricks notebook + SQL, plus local SQL preview |
| Testing | pytest |

Apache Kafka, ML models, Airflow, Docker, and CI/CD are intentionally out of scope for V1.

---

## 3. Repository structure

```text
config/              generation, dataset registry, DQ rules, scoring, LLM, Databricks
data_generation/     deterministic synthetic generators + defect injection
ingestion/           CSV/JSON → Bronze with run metadata and quarantine
databricks/          PySpark Silver transformations
data_quality/        rules, validation, metrics, issue management
ai_assistant/        context retrieval, prompts, LLM provider, validator
dashboards/          SQL queries + Databricks notebook + local preview
scripts/             Databricks deployment script
docs/                BRS, SRS, architecture, ERD, data dictionary, diagrams
tests/               unit tests for every phase
data/                synthetic CSVs and Bronze/Silver/Gold Delta tables
```

> Python packages use underscores (`data_generation`, `data_quality`, `ai_assistant`) so they import cleanly.

---

## 4. Quick start

### 4.1 Install

```powershell
python -m pip install -r requirements.txt
```

Java 17+ is required for PySpark. On Windows, `databricks/common.py` automatically repairs a stale `JAVA_HOME` and locates `winutils.exe` / `hadoop.dll`.

### 4.2 Run the full pipeline

```powershell
python -m data_generation.generate_all
python -m scripts.download_history        # optional: real historical matches (needs Kaggle token)
python -m ingestion.ingest
python -m databricks.silver.run_silver
python -m data_quality.validation.run_validation
```

### 4.3 Run the tests

```powershell
python -m pytest tests -q
```

### 4.4 Preview the dashboard locally

```powershell
python -m dashboards.preview_dashboard
```

### 4.5 Use the AI assistant (fallback works without a key)

```powershell
python -m ai_assistant.assistant --ask "What are the critical data quality issues?"
python -m ai_assistant.assistant --analyze "ISS-<finding-id>"

# Enable the LLM:
$env:LLM_API_KEY = "..."
python -m ai_assistant.assistant --ask "Why does attendance exceed capacity?"

# Live LLM smoke test (fails if the assistant falls back):
python -m scripts.smoke_llm
```

The live test `tests/unit/test_llm_live.py` is skipped unless `LLM_API_KEY` is set, so CI stays deterministic. The key is read from a git-ignored `.env`.

Verified live configuration: Google Gemini free tier through the OpenAI-compatible endpoint (`gemini-3.1-flash-lite`). Run `python -m scripts.smoke_llm` — a successful run prints `LLM_SMOKE_OK`. If the provider is unavailable or returns an error, the assistant safely falls back to evidence-only mode instead of inventing an answer.

---

## 4b. CI

`.github/workflows/tests.yml` runs `python -m pytest tests -q` on every push and pull request (Python 3.12 + Java 17). No secrets are needed in CI.

## 4c. Orchestration

`orchestration/dags/swc2034_pipeline.py` is an Airflow DAG chaining `ingest → silver → validate → assistant` with retries. It calls the same modules as the local CLI — no duplicated logic. See `docs/architecture/ORCHESTRATION.md`.

---

## 5. Data quality engine

- **25 deterministic rules** across Completeness, Uniqueness, Validity, Consistency, Referential Integrity, and Timeliness.
- One `finding` per rule per run, with checked/failed counts and stored evidence.
- New `FAIL` findings create `Open` issues with an audit record.
- Issues move `Open → In Progress → Resolved`, and **resolution requires a passing verification run**.
- Overall score uses documented weights, but **any open Critical issue caps the published score at 49** so an average cannot hide a failure.

Current result on the seeded synthetic data:

| Dataset | Health | Published score |
|---|---|---|
| match | CRITICAL | 49 |
| attendance_ticket | CRITICAL | 49 |
| transportation_trip | CRITICAL | 49 |
| stadium | HEALTHY | 100 |

---

## 6. AI assistant safety

- Receives only a structured context payload with finding IDs and metadata.
- Routes questions to **Q1–Q8 allowlisted functions** using deterministic keyword matching — **no AI-generated SQL**.
- Validates every response: rejects fabricated evidence IDs, unknown issue IDs, and resolution claims.
- Cannot write to Bronze/Silver/Gold or resolve issues.
- Without an API key it degrades to an evidence-only summary.

---

## 7. Databricks workspace

The workspace uses a **Databricks Git Folder** that mirrors this GitHub repo, plus a **Databricks Asset Bundle** (`databricks.yml`) that deploys the Job and Dashboard. Gold Delta files and synthetic inputs are uploaded to a Unity Catalog volume (public DBFS root is disabled).

```powershell
python -m scripts.deploy_databricks          # Git folder + data + UC tables
databricks bundle deploy                     # Job + Dashboard from databricks.yml
```

The workspace notebooks under `/Shared/SWC2034-DQ/notebooks` (`00_setup` → `04_assistant`) import the **same Python modules** used locally. They are entry points only — no business logic is duplicated, and GitHub remains the source of truth.

An AI/BI **Dashboard object** named `SWC2034 Data Quality Dashboard` is also created and published, so it appears in the workspace **Dashboards** tab. Its source is `dashboards/swc2034_dq.lvdash.json` (13 widgets: KPI counters, conditional-colored health table, severity pie, trend line with critical-cap annotation, dimension bar, failed-rules table, and a real historical data section). Regenerate it with `python -m scripts.build_dashboard_v2`. Its source is `dashboards/swc2034_dq.lvdash.json`.

A serverless **Databricks Job** `SWC2034 DQ Pipeline` chains `01_ingest → 02_silver → 03_validate → 04_assistant` and appears under **Jobs & Pipelines**.

See `docs/architecture/DATABRICKS_DEPLOYMENT.md` for the workspace path, warehouse ID, and security notes. The PAT must be placed in `.databricks_token` (git-ignored).

---

## 8. Configuration and secrets

| File | Purpose |
|---|---|
| `config/generation.yaml` | seed, row counts, defect injection |
| `config/datasets.yaml` | dataset registry |
| `config/dq_rules.yaml` | rule catalog, thresholds, allowed values |
| `config/scoring.yaml` | dimension weights and critical score cap |
| `config/llm.yaml` | provider/model settings (no key) |
| `config/databricks.yaml` | workspace target (no secret) |

Secrets come only from environment variables (`LLM_API_KEY`) or the git-ignored `.databricks_token`. **Never commit credentials.**

---

## 9. Documentation index

- `docs/business-requirements/BRS.md` — business objectives, stakeholders, rules, boundaries.
- `docs/system-requirements/SRS.md` — functional/non-functional requirements and contracts.
- `docs/architecture/ARCHITECTURE.md` — architecture and decision log.
- `docs/architecture/DATABRICKS_DEPLOYMENT.md` — workspace deployment.
- `docs/data-dictionary/DATA_DICTIONARY.md` — field-level definitions.
- `docs/data-dictionary/SOURCE_TO_TARGET.md` — mappings and reconciliation.
- `docs/diagrams/ERD.md` — entity relationships.
- `docs/diagrams/ARCHITECTURE_DIAGRAMS.md` — component and sequence diagrams.
- `dashboards/README.md` — reporting layer.

---

## 9b. Screenshots

| Asset | What it shows |
|---|---|
| `docs/export/screenshots/databricks_dashboard.pdf` | Published 13-widget AI/BI dashboard export. |
| `docs/export/screenshots/airflow_dag.svg` | The `swc2034_pipeline` DAG graph: `ingest → silver → validate → assistant`. |

The Airflow UI can also be launched locally with `bash scripts/start_airflow_wsl.sh` (see `docs/architecture/ORCHESTRATION.md`).

## 9c. Portfolio site

`site/` is the source of truth for the portfolio. After editing it, run
`python -m scripts.sync_site` to mirror it into the repository root, which is
what GitHub Pages serves. Then commit and push.

`site/` contains a static HTML + CSS portfolio (no JS, no build) featuring both
projects — SWC2034 and Personal Data Lakehouse — plus CV and contact details.
See `site/README.md` for GitHub Pages setup.

## 10. Deferred by design

Power BI `.pbix`, Kafka, ML/anomaly detection, Airflow, Docker, CI/CD, RAG over large documentation sets, and multi-user production auth. These require a defined requirement before introduction.
