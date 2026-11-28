"""Delta writer for the small DQ output tables.

Spark executes the rules; deltalake writes the resulting finding/issue/metric
rows. This avoids Python-worker instability when creating DataFrames from local
row lists while keeping compatibility with Spark reading the same Delta tables.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Sequence

import pyarrow as pa
from deltalake import DeltaTable, write_deltalake
from pyspark.sql import SparkSession

_STRING = pa.string()
_INT = pa.int64()
_DOUBLE = pa.float64()
_TS = pa.timestamp("us")

SCHEMAS: dict[str, pa.Schema] = {
    "gold_dq_finding": pa.schema(
        [
            ("finding_id", _STRING),
            ("run_id", _STRING),
            ("rule_id", _STRING),
            ("rule_version", _STRING),
            ("dimension", _STRING),
            ("dataset", _STRING),
            ("table_name", _STRING),
            ("column_name", _STRING),
            ("status", _STRING),
            ("checked_count", _INT),
            ("failed_count", _INT),
            ("severity", _STRING),
            ("evidence", _STRING),
            ("description", _STRING),
            ("detected_at", _TS),
        ]
    ),
    "gold_dq_issue": pa.schema(
        [
            ("issue_id", _STRING),
            ("finding_id", _STRING),
            ("rule_id", _STRING),
            ("dataset_name", _STRING),
            ("table_name", _STRING),
            ("column_name", _STRING),
            ("issue_type", _STRING),
            ("severity", _STRING),
            ("description", _STRING),
            ("detection_timestamp", _TS),
            ("status", _STRING),
            ("recommended_action", _STRING),
            ("resolution_notes", _STRING),
            ("verification_run_id", _STRING),
        ]
    ),
    "gold_dq_metric": pa.schema(
        [
            ("metric_id", _STRING),
            ("run_id", _STRING),
            ("dataset_name", _STRING),
            ("completeness_rate", _DOUBLE),
            ("uniqueness_rate", _DOUBLE),
            ("validity_rate", _DOUBLE),
            ("consistency_rate", _DOUBLE),
            ("timeliness_rate", _DOUBLE),
            ("integrity_violations", _INT),
            ("duplicate_count", _INT),
            ("base_score", _DOUBLE),
            ("published_score", _DOUBLE),
            ("computed_at", _TS),
        ]
    ),
    "gold_dataset_health": pa.schema(
        [
            ("health_id", _STRING),
            ("run_id", _STRING),
            ("dataset_name", _STRING),
            ("health_status", _STRING),
            ("open_issue_count", _INT),
            ("critical_issue_count", _INT),
            ("published_score", _DOUBLE),
            ("computed_at", _TS),
        ]
    ),
    "gold_audit_log": pa.schema(
        [
            ("audit_id", _STRING),
            ("entity_type", _STRING),
            ("entity_id", _STRING),
            ("action", _STRING),
            ("from_status", _STRING),
            ("to_status", _STRING),
            ("actor", _STRING),
            ("timestamp", _TS),
            ("rationale", _STRING),
            ("run_id_ref", _STRING),
        ]
    ),
    "gold_dq_trend": pa.schema(
        [
            ("trend_id", _STRING),
            ("run_id", _STRING),
            ("dataset_name", _STRING),
            ("computed_at", _TS),
            ("base_score", _DOUBLE),
            ("published_score", _DOUBLE),
            ("health_status", _STRING),
        ]
    ),
    "gold_dq_issue_summary": pa.schema(
        [
            ("summary_id", _STRING),
            ("run_id", _STRING),
            ("snapshot_date", _STRING),
            ("severity", _STRING),
            ("dataset_name", _STRING),
            ("dimension", _STRING),
            ("open_count", _INT),
            ("total_count", _INT),
            ("computed_at", _TS),
        ]
    ),
}


def append_rows(
    spark: SparkSession,
    rows: Sequence[Mapping[str, Any]],
    path: str | Path,
    *,
    schema: pa.Schema | None = None,
) -> None:
    """Append rows to a Delta table, creating it on first use."""
    if not rows:
        return
    target = str(path)
    active_schema = schema or SCHEMAS[Path(path).name]
    table = pa.Table.from_pylist([dict(row) for row in rows], schema=active_schema)
    if DeltaTable.is_deltatable(target):
        write_deltalake(target, table, mode="append")
    else:
        write_deltalake(target, table, mode="overwrite")
