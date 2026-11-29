"""Shared ingestion primitives: run context, validation, Bronze Delta writes, audit.

Ingestion is deliberately dumb: it does not clean, cast, or drop source values.
Every source column is stored as a string in Bronze so raw evidence is preserved.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import pyarrow as pa
from deltalake import DeltaTable, write_deltalake

from types import SimpleNamespace

from ingestion.attendance import schema as attendance_schema
from ingestion.history import schema as history_schema
from ingestion.match import schema as match_schema
from ingestion.transportation import schema as transportation_schema

# Stadium is a small dimension generated alongside match data, so it has an
# inline contract rather than its own package.
STADIUM_SCHEMA = SimpleNamespace(
    EXPECTED_COLUMNS=("stadium_id", "stadium_name", "city", "capacity"),
    PRIMARY_KEY="stadium_id",
    CLASSIFICATION="SYNTHETIC",
)

SCHEMAS = {
    "match": match_schema,
    "attendance_ticket": attendance_schema,
    "transportation_trip": transportation_schema,
    "stadium": STADIUM_SCHEMA,
    "match_history": history_schema,
}

METADATA_COLUMNS = (
    "run_id",
    "source_system",
    "source_file",
    "ingested_at",
    "ingest_date",
    "platform_as_of",
    "source_as_of",
    "record_hash",
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_datetime(value: str) -> datetime:
    """Parse an ISO-8601 timestamp (Z suffix accepted)."""
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def new_run_id(dataset: str) -> str:
    return f"{dataset}-{utc_now():%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:8]}"


def expected_columns(dataset: str) -> tuple[str, ...]:
    module = SCHEMAS.get(dataset)
    if module is None:
        raise ValueError(f"No column contract registered for dataset: {dataset}")
    return module.EXPECTED_COLUMNS


def classification(dataset: str) -> str:
    return SCHEMAS[dataset].CLASSIFICATION


def validate_columns(
    headers: Sequence[str], expected: Sequence[str]
) -> tuple[list[str], list[str]]:
    """Return (missing, extra) columns relative to the registered contract."""
    actual = set(headers)
    missing = [column for column in expected if column not in actual]
    extra = [column for column in headers if column not in expected]
    return missing, extra


def malformed_rows(
    rows: Sequence[Mapping[str, Any]], expected: Sequence[str]
) -> list[int]:
    """Return indices of rows with a missing value in a required column.

    csv.DictReader fills short rows with None while still reporting every header,
    so column-level validation alone cannot detect a truncated record.
    """
    return [
        index
        for index, row in enumerate(rows)
        if any(row.get(column) is None for column in expected)
    ]


def load_rows(path: Path, fmt: str) -> list[dict[str, Any]]:
    """Read CSV or JSON into a list of dictionaries without interpretation."""
    if fmt == "csv":
        import csv

        with path.open("r", newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            return [dict(row) for row in reader]
    if fmt == "json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, list):
            raise ValueError("JSON source must be a list of row objects")
        return payload
    raise ValueError(f"Unsupported source format: {fmt}")


def _hash_row(row: Mapping[str, Any]) -> str:
    import hashlib

    payload = json.dumps(row, sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def bronze_schema(source_columns: Sequence[str]) -> pa.Schema:
    """All source columns are strings; metadata columns are typed."""
    fields = [pa.field(column, pa.string()) for column in source_columns]
    fields.extend(
        [
            pa.field("run_id", pa.string()),
            pa.field("source_system", pa.string()),
            pa.field("source_file", pa.string()),
            pa.field("ingested_at", pa.timestamp("us")),
            pa.field("ingest_date", pa.string()),
            pa.field("platform_as_of", pa.timestamp("us")),
            pa.field("source_as_of", pa.timestamp("us")),
            pa.field("record_hash", pa.string()),
        ]
    )
    return pa.schema(fields)


def build_bronze_rows(
    rows: Sequence[Mapping[str, Any]],
    *,
    run_id: str,
    source_system: str,
    source_file: str,
    ingested_at: datetime,
    platform_as_of: str,
    source_as_of: str,
    source_columns: Sequence[str],
) -> tuple[list[dict[str, Any]], pa.Schema]:
    """Attach lineage metadata while leaving source values untouched."""
    enriched: list[dict[str, Any]] = []
    for row in rows:
        raw = {column: "" if row.get(column) is None else str(row.get(column)) for column in source_columns}
        enriched.append(
            {
                **raw,
                "run_id": run_id,
                "source_system": source_system,
                "source_file": source_file,
                "ingested_at": ingested_at,
                "ingest_date": ingested_at.date().isoformat(),
                "platform_as_of": iso_datetime(platform_as_of),
                "source_as_of": iso_datetime(source_as_of),
                "record_hash": _hash_row(raw),
            }
        )
    return enriched, bronze_schema(source_columns)


def write_bronze_delta(
    path: Path,
    rows: Sequence[Mapping[str, Any]],
    schema: pa.Schema,
    *,
    source_file: str,
) -> None:
    """Write to Bronze idempotently: replace rows from the same source file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.Table.from_pylist(list(rows), schema=schema)
    if DeltaTable.is_deltatable(str(path)):
        delta_table = DeltaTable(str(path))
        escaped = source_file.replace("'", "''")
        delta_table.delete(f"source_file = '{escaped}'")
    write_deltalake(str(path), table, mode="append")


def write_jsonl(path: Path, record: Mapping[str, Any]) -> None:
    """Append-only JSON lines record for ingestion run metadata."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True, default=str) + "\n")


def write_quarantine(
    path: Path,
    *,
    run_id: str,
    dataset: str,
    source_file: str,
    reason: str,
    rows: Sequence[Mapping[str, Any]] | None = None,
) -> Path:
    """Persist rejected input as evidence instead of silently dropping it."""
    target = path / dataset / f"{run_id}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(
            {
                "run_id": run_id,
                "dataset": dataset,
                "source_file": source_file,
                "reason": reason,
                "rows": list(rows or []),
            },
            indent=2,
            sort_keys=True,
            default=str,
        )
        + "\n",
        encoding="utf-8",
    )
    return target
