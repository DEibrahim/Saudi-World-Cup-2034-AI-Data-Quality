# Airflow Orchestration
## Saudi World Cup 2034 – AI Data Quality Assistant

| Field | Value |
|---|---|
| Document ID | ORCH-SWC2034-DQ-014 |
| Version | 1.0 |
| Status | Implemented and structurally tested |

## 1. Purpose

Airflow schedules the batch pipeline and enforces task order. It contains **no business logic** — each task calls the same CLI entry point used locally.

```
ingest → silver → validate → assistant
```

## 2. DAG

| Field | Value |
|---|---|
| DAG ID | `swc2034_pipeline` |
| File | `orchestration/dags/swc2034_pipeline.py` |
| Schedule | `None` (manual trigger; enable a cron when needed) |
| Retries | 1, with 2-minute delay |
| Catchup | disabled |

Tasks:

| Task | Command invoked |
|---|---|
| `ingest` | `python -m ingestion.ingest` |
| `silver` | `python -m databricks.silver.run_silver` |
| `validate` | `python -m data_quality.validation.run_validation` |
| `assistant` | `python -m ai_assistant.assistant --ask "..."` |

## 3. Relationship to Databricks Job

The Databricks Job (`SWC2034 DQ Pipeline`) and this Airflow DAG are **two schedulers over the same modules**:

- Databricks Job is the cloud-native option for the workspace.
- Airflow DAG is the local/CI-friendly option and demonstrates orchestration skills.

Neither duplicates transformation or DQ logic.

## 4. Local usage

Airflow 3 officially supports POSIX systems; on Windows use WSL2 (or Linux container). The DAG file itself imports and validates on Windows.

### Windows prerequisite: WSL2 + Ubuntu

Open **PowerShell as Administrator** once (the distro install requires elevation):

```powershell
wsl --install -d Ubuntu --web-download
```

Reboot if prompted, open Ubuntu from Start, and set a Linux username/password.

### Inside Ubuntu (verified setup)

Ubuntu ships Python 3.14, which PySpark 3.5 does not support. Use `uv` to fetch Python 3.12:

```bash
sudo apt update
sudo apt install -y openjdk-17-jre-headless
curl -LsSf https://astral.sh/uv/install.sh | sh
source $HOME/.local/bin/env

cd /mnt/d/OpenCode/DataEngineerAi
uv python install 3.12
uv venv --python 3.12 .venv-airflow312
source .venv-airflow312/bin/activate
uv pip install -r requirements.txt

export AIRFLOW_HOME=/tmp/airflow_swc2034
export AIRFLOW__CORE__DAGS_FOLDER=/mnt/d/OpenCode/DataEngineerAi/orchestration/dags
export SPARK_LOCAL_IP=127.0.0.1
airflow db migrate
airflow standalone
```

Then open `http://localhost:8080`. The terminal prints the admin username/password.

Verified result: `airflow dags test swc2034_pipeline 2026-11-29` runs all four tasks successfully in ~156s. A harmless SQLAlchemy `MissingGreenlet` message may appear at interpreter shutdown; the DagRun still reports `success`.

To test the DAG without the scheduler:

```bash
airflow dags test swc2034_pipeline 2026-11-29
```

Structural tests (no task execution) run in CI:
```
python -m pytest tests/unit/test_airflow_dag.py -q
```

## 5. Why Airflow and not Docker/Kafka

- **Docker** would only package the app; it adds no orchestration or data-engineering capability.
- **Kafka** would change the architecture from batch to streaming, which is outside the project scope.
- **Airflow** directly addresses the only remaining portfolio gap: scheduling, dependencies, retries, and observability of a batch pipeline.
