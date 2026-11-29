"""Phase 4 tests: Silver typing, flag classification, and row reconciliation."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from databricks.common import build_spark, read_delta
from databricks.silver.run_silver import TRANSFORMS
from data_generation.generate_all import generate_all
from ingestion.ingest import ingest_dataset

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config" / "generation.yaml"
REGISTRY = yaml.safe_load((ROOT / "config" / "datasets.yaml").read_text(encoding="utf-8"))["datasets"]


@pytest.fixture(scope="module")
def spark():
    session = build_spark("swc2034-silver-tests")
    yield session
    session.stop()


@pytest.fixture(scope="module")
def pipeline(spark, tmp_path_factory):
    base = tmp_path_factory.mktemp("silver_pipeline")
    generated = base / "generated"
    manifest = generate_all(CONFIG, generated)
    for dataset, spec in REGISTRY.items():
        ingest_dataset(
            dataset,
            spec,
            generated / f"{dataset}.csv",
            manifest["datasets"][dataset],
            bronze_dir=base / "bronze",
            metadata_path=base / "metadata" / "ingestion_runs.jsonl",
            quarantine_dir=base / "quarantine",
            platform_as_of=manifest["platform_as_of"],
        )
    for dataset, transform in TRANSFORMS.items():
        transform(spark, base / "bronze", base / "silver")
    return base, manifest, spark


def flag_counts(spark, path: Path) -> dict[str, int]:
    rows = read_delta(spark, path).groupBy("quality_flag").count().collect()
    return {row["quality_flag"]: row["count"] for row in rows}


def test_row_reconciliation(pipeline) -> None:
    base, manifest, spark = pipeline
    for dataset, spec in REGISTRY.items():
        bronze_count = read_delta(spark, base / "bronze" / spec["bronze_table"]).count()
        silver = read_delta(spark, base / "silver" / f"silver_{dataset}")
        silver_count = silver.count()
        flags = flag_counts(spark, base / "silver" / f"silver_{dataset}")
        assert silver_count == bronze_count == sum(flags.values()), dataset


def test_injected_defects_are_classified(pipeline) -> None:
    base, _, spark = pipeline
    match_flags = flag_counts(spark, base / "silver" / "silver_match")
    assert match_flags["DUPLICATE_ISOLATED"] == 2
    assert match_flags["INVALID_VALUE"] == 3  # 1 bad date + 2 missing team IDs

    attendance_flags = flag_counts(spark, base / "silver" / "silver_attendance_ticket")
    assert attendance_flags["DUPLICATE_ISOLATED"] == 4

    trip_flags = flag_counts(spark, base / "silver" / "silver_transportation_trip")
    assert "DUPLICATE_ISOLATED" not in trip_flags
    assert "INVALID_VALUE" not in trip_flags


def test_silver_types_are_standardized(pipeline) -> None:
    base, _, spark = pipeline
    types = {
        field.name: field.dataType.typeName()
        for field in read_delta(spark, base / "silver" / "silver_match").schema.fields
    }
    assert types["match_date"] == "date"
    assert types["home_team_score"] == "integer"
    assert types["away_team_score"] == "integer"

    attendance = {
        field.name: field.dataType.typeName()
        for field in read_delta(spark, base / "silver" / "silver_attendance_ticket").schema.fields
    }
    assert attendance["entry_timestamp"] == "timestamp"


def test_silver_merge_is_idempotent(pipeline) -> None:
    base, _, spark = pipeline
    datasets = ("stadium", "match", "attendance_ticket", "transportation_trip")
    before = {
        name: read_delta(spark, base / "silver" / f"silver_{name}").count() for name in datasets
    }
    for transform in TRANSFORMS.values():
        transform(spark, base / "bronze", base / "silver")
    after = {
        name: read_delta(spark, base / "silver" / f"silver_{name}").count() for name in datasets
    }
    assert after == before


def test_logical_defects_stay_ok_for_dq_engine(pipeline) -> None:
    base, _, spark = pipeline
    trips = read_delta(spark, base / "silver" / "silver_transportation_trip")
    negative = trips.filter((trips.passenger_count < 0) & (trips.quality_flag == "OK")).count()
    reversed_trips = trips.filter(
        (trips.arrival_ts < trips.departure_ts) & (trips.quality_flag == "OK")
    ).count()
    assert negative == 3
    assert reversed_trips == 3
