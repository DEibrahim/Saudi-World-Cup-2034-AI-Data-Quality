"""Phase 3 tests for Bronze ingestion, idempotency, and quarantine behavior."""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from deltalake import DeltaTable

from data_generation.generate_all import generate_all
from ingestion.ingest import ingest_dataset

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config" / "generation.yaml"
REGISTRY = yaml.safe_load((ROOT / "config" / "datasets.yaml").read_text(encoding="utf-8"))["datasets"]


def setup_generated(tmp_path: Path) -> tuple[Path, dict]:
    output = tmp_path / "generated"
    manifest = generate_all(CONFIG, output)
    return output, manifest


def ingest_match(tmp_path: Path, output: Path, manifest: dict) -> dict:
    return ingest_dataset(
        "match",
        REGISTRY["match"],
        output / "match.csv",
        manifest["datasets"]["match"],
        bronze_dir=tmp_path / "bronze",
        metadata_path=tmp_path / "metadata" / "ingestion_runs.jsonl",
        quarantine_dir=tmp_path / "quarantine",
        platform_as_of=manifest["platform_as_of"],
    )


def test_ingest_writes_bronze_with_metadata(tmp_path: Path) -> None:
    output, manifest = setup_generated(tmp_path)
    result = ingest_match(tmp_path, output, manifest)

    assert result["status"] == "SUCCESS"
    assert result["row_count"] == manifest["row_counts"]["match"]

    table_path = tmp_path / "bronze" / "bronze_match"
    assert DeltaTable.is_deltatable(str(table_path))
    table = DeltaTable(str(table_path)).to_pyarrow_table(engine="datafusion")
    assert table.num_rows == manifest["row_counts"]["match"]
    for column in ("run_id", "source_file", "ingested_at", "record_hash", "source_as_of", "platform_as_of"):
        assert column in table.column_names

    runs = [json.loads(line) for line in (tmp_path / "metadata" / "ingestion_runs.jsonl").read_text().splitlines()]
    assert len(runs) == 1
    assert runs[0]["run_id"] == result["run_id"]


def test_ingest_is_idempotent_for_same_source_file(tmp_path: Path) -> None:
    output, manifest = setup_generated(tmp_path)
    ingest_match(tmp_path, output, manifest)
    ingest_match(tmp_path, output, manifest)

    table = DeltaTable(str(tmp_path / "bronze" / "bronze_match")).to_pyarrow_table(engine="datafusion")
    assert table.num_rows == manifest["row_counts"]["match"]


def test_schema_mismatch_is_quarantined(tmp_path: Path) -> None:
    output, manifest = setup_generated(tmp_path)
    broken = output / "match.csv"
    lines = broken.read_text(encoding="utf-8").splitlines()
    broken.write_text("\n".join([lines[0], ",".join(lines[1].split(",")[:-1])]) + "\n", encoding="utf-8")

    result = ingest_match(tmp_path, output, manifest)

    assert result["status"] == "FAILED"
    assert "schema mismatch" in result["error_detail"]
    assert not DeltaTable.is_deltatable(str(tmp_path / "bronze" / "bronze_match"))
    quarantined = list((tmp_path / "quarantine" / "match").glob("*.json"))
    assert len(quarantined) == 1
    payload = json.loads(quarantined[0].read_text(encoding="utf-8"))
    assert payload["reason"].startswith("schema mismatch")


def test_source_as_of_is_propagated_from_manifest(tmp_path: Path) -> None:
    output, manifest = setup_generated(tmp_path)
    ingest_match(tmp_path, output, manifest)
    table = DeltaTable(str(tmp_path / "bronze" / "bronze_match")).to_pyarrow_table(engine="datafusion")
    values = table.column("source_as_of").to_pylist()
    assert all(value is not None for value in values)
