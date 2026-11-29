"""Structural tests for the Airflow orchestration DAG (no tasks executed)."""

from __future__ import annotations

import os
import tempfile

import pytest

pytest.importorskip("airflow.sdk")


def test_dag_defines_expected_chain() -> None:
    os.environ.setdefault("AIRFLOW_HOME", tempfile.gettempdir())
    from orchestration.dags.swc2034_pipeline import dag

    assert dag.dag_id == "swc2034_pipeline"
    assert set(dag.task_ids) == {"ingest", "silver", "validate", "assistant"}
    assert dag.get_task("silver").upstream_task_ids == {"ingest"}
    assert dag.get_task("validate").upstream_task_ids == {"silver"}
    assert dag.get_task("assistant").upstream_task_ids == {"validate"}
    assert dag.get_task("ingest").retries == 1
