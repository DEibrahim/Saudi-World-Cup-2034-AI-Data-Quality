"""Airflow DAG chaining the full SWC2034 batch pipeline.

The DAG calls the same Python module entry points used locally. It does not
duplicate business logic; it only schedules and orders it.

Run locally (WSL/Linux recommended for Airflow 3):
    airflow dags test swc2034_pipeline 2026-11-29
"""

from __future__ import annotations

import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

from airflow.sdk import dag, task

ROOT = Path(__file__).resolve().parents[2]
RETRIES = 1
RETRY_DELAY = timedelta(minutes=2)


def _run_module(module: str, *args: str) -> str:
    command = [sys.executable, "-m", module, *args]
    completed = subprocess.run(
        command,
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    return completed.stdout.strip()


@dag(
    dag_id="swc2034_pipeline",
    description="Synthetic generation outputs -> Bronze -> Silver -> DQ validation -> AI analysis",
    schedule=None,
    start_date=datetime(2026, 1, 1),
    catchup=False,
    tags=["swc2034", "data-quality", "batch"],
    default_args={"retries": RETRIES, "retry_delay": RETRY_DELAY},
)
def swc2034_pipeline():
    @task
    def ingest() -> str:
        return _run_module("ingestion.ingest")

    @task
    def silver() -> str:
        return _run_module("databricks.silver.run_silver")

    @task
    def validate() -> str:
        return _run_module("data_quality.validation.run_validation")

    @task
    def assistant() -> str:
        return _run_module(
            "ai_assistant.assistant",
            "--ask",
            "What are the critical data quality issues?",
        )

    ingest_task = ingest()
    silver_task = silver()
    validate_task = validate()
    assistant_task = assistant()

    ingest_task >> silver_task >> validate_task >> assistant_task


dag = swc2034_pipeline()
