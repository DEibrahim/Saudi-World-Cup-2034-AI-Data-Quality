"""CLI entry point: ingest generated files into the Bronze Delta layer.

Usage (from repository root):
    python -m ingestion.ingest [--datasets match,stadium] [--config config/datasets.yaml]

Ingestion records run metadata and quarantines rejected input; it never transforms values.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Mapping

import yaml

from ingestion.common import (
    build_bronze_rows,
    classification,
    expected_columns,
    load_rows,
    malformed_rows,
    new_run_id,
    utc_now,
    validate_columns,
    write_bronze_delta,
    write_jsonl,
    write_quarantine,
)


def ingest_dataset(
    dataset: str,
    spec: Mapping[str, Any],
    source_path: Path,
    manifest_info: Mapping[str, Any],
    *,
    bronze_dir: Path,
    metadata_path: Path,
    quarantine_dir: Path,
    platform_as_of: str,
) -> dict[str, Any]:
    run_id = new_run_id(dataset)
    started_at = utc_now()
    source_file = source_path.name
    record: dict[str, Any] = {
        "run_id": run_id,
        "dataset": dataset,
        "source_file": source_file,
        "source_system": "synthetic_generator",
        "classification": classification(dataset),
        "bronze_table": spec.get("bronze_table", f"bronze_{dataset}"),
        "platform_as_of": platform_as_of,
        "source_as_of": manifest_info["source_as_of"],
        "started_at": started_at,
        "status": "RUNNING",
        "row_count": 0,
        "rejected_count": 0,
        "error_detail": None,
    }

    rows: list[dict[str, Any]] = []
    try:
        rows = load_rows(source_path, spec["format"])
        if not rows:
            raise ValueError("source file contains no data rows")

        contract = expected_columns(dataset)
        missing, extra = validate_columns(list(rows[0].keys()), contract)
        malformed = malformed_rows(rows, contract)
        if missing or extra or malformed:
            reason = (
                f"schema mismatch: missing={missing}, extra={extra}, "
                f"malformed_row_indices={malformed[:10]}"
            )
            write_quarantine(
                quarantine_dir,
                run_id=run_id,
                dataset=dataset,
                source_file=source_file,
                reason=reason,
                rows=rows,
            )
            record.update(
                status="FAILED",
                rejected_count=len(rows),
                error_detail=reason,
            )
        else:
            enriched, schema = build_bronze_rows(
                rows,
                run_id=run_id,
                source_system="synthetic_generator",
                source_file=source_file,
                ingested_at=started_at,
                platform_as_of=platform_as_of,
                source_as_of=manifest_info["source_as_of"],
                source_columns=expected_columns(dataset),
            )
            write_bronze_delta(
                bronze_dir / spec.get("bronze_table", f"bronze_{dataset}"),
                enriched,
                schema,
                source_file=source_file,
            )
            record.update(status="SUCCESS", row_count=len(rows))
    except Exception as exc:  # noqa: BLE001 - failure must be recorded, not swallowed
        if rows:
            write_quarantine(
                quarantine_dir,
                run_id=run_id,
                dataset=dataset,
                source_file=source_file,
                reason=str(exc),
                rows=rows,
            )
        record.update(status="FAILED", rejected_count=len(rows), error_detail=str(exc))

    record["finished_at"] = utc_now()
    write_jsonl(metadata_path, record)
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest registered datasets into Bronze")
    parser.add_argument("--config", default="config/datasets.yaml")
    parser.add_argument("--bronze-dir", default="data/bronze")
    parser.add_argument("--metadata", default="data/metadata/ingestion_runs.jsonl")
    parser.add_argument("--quarantine-dir", default="data/quarantine")
    parser.add_argument("--datasets", default=None, help="comma-separated subset of datasets")
    args = parser.parse_args()

    registry = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))["datasets"]
    selected = args.datasets.split(",") if args.datasets else list(registry)

    for dataset in selected:
        spec = registry[dataset]
        manifest_path = Path(spec["manifest"])
        payload = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
        if dataset in payload.get("datasets", {}):
            info = payload["datasets"][dataset]
            platform_as_of = payload.get("platform_as_of", info.get("platform_as_of"))
        else:
            info = payload
            platform_as_of = info.get("platform_as_of")
        source = manifest_path.parent / info["file"]
        result = ingest_dataset(
            dataset,
            spec,
            source,
            info,
            bronze_dir=Path(args.bronze_dir),
            metadata_path=Path(args.metadata),
            quarantine_dir=Path(args.quarantine_dir),
            platform_as_of=platform_as_of,
        )
        print(
            f"[{result['status']}] {dataset}: {result['row_count']} rows, "
            f"run_id={result['run_id']}"
        )
        if result["error_detail"]:
            print(f"    reason: {result['error_detail']}")


if __name__ == "__main__":
    main()
