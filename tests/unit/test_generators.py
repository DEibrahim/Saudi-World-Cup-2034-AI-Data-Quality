"""Phase 3 tests for deterministic generation and defect injection."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import yaml

from data_generation.generate_all import generate_all
from ingestion.attendance import schema as attendance_schema
from ingestion.match import schema as match_schema
from ingestion.transportation import schema as transportation_schema

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config" / "generation.yaml"


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_generation_is_deterministic(tmp_path: Path) -> None:
    first = generate_all(CONFIG, tmp_path / "a")
    second = generate_all(CONFIG, tmp_path / "b")

    assert first == second
    for dataset in ("stadium", "match", "attendance_ticket", "transportation_trip"):
        left = (tmp_path / "a" / f"{dataset}.csv").read_bytes()
        right = (tmp_path / "b" / f"{dataset}.csv").read_bytes()
        assert left == right, f"{dataset} changed between identical runs"


def test_injected_defects_match_manifest(tmp_path: Path) -> None:
    manifest = generate_all(CONFIG, tmp_path)
    inventory = manifest["defect_inventory"]
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))

    assert inventory["match"]["duplicate_match_ids"] == config["defects"]["duplicate_match_ids"]
    assert inventory["attendance_ticket"]["over_capacity"] == config["defects"]["over_capacity"]
    assert inventory["transportation_trip"]["negative_passengers"] == config["defects"]["negative_passengers"]
    assert inventory["stale_records"] == ["transportation_trip"]

    matches = read_rows(tmp_path / "match.csv")
    ids = [row["match_id"] for row in matches]
    assert len(ids) - len(set(ids)) == config["defects"]["duplicate_match_ids"]

    trips = read_rows(tmp_path / "transportation_trip.csv")
    assert sum(1 for row in trips if int(row["passenger_count"]) < 0) == config["defects"]["negative_passengers"]
    assert sum(
        1
        for row in trips
        if row["arrival_ts"] < row["departure_ts"]
    ) == config["defects"]["reversed_trip_times"]

    attendance = read_rows(tmp_path / "attendance_ticket.csv")
    scan_keys = [(row["ticket_id"], row["entry_timestamp"]) for row in attendance]
    assert len(scan_keys) - len(set(scan_keys)) == config["defects"]["duplicate_scans"]


def test_over_capacity_defect_is_present(tmp_path: Path) -> None:
    manifest = generate_all(CONFIG, tmp_path)
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    capacity = {row["stadium_id"]: int(row["capacity"]) for row in config["stadiums"]}
    attendance = read_rows(tmp_path / "attendance_ticket.csv")
    over = sum(
        1
        for row in attendance
        if int(row["reported_attendance_count"]) > capacity.get(row["stadium_id"], 10**9)
    )
    assert over >= manifest["defect_inventory"]["attendance_ticket"]["over_capacity"]


def test_generated_headers_match_ingestion_contracts(tmp_path: Path) -> None:
    generate_all(CONFIG, tmp_path)
    contracts = {
        "match": match_schema.EXPECTED_COLUMNS,
        "attendance_ticket": attendance_schema.EXPECTED_COLUMNS,
        "transportation_trip": transportation_schema.EXPECTED_COLUMNS,
    }
    for dataset, expected in contracts.items():
        with (tmp_path / f"{dataset}.csv").open("r", newline="", encoding="utf-8") as handle:
            header = tuple(csv.DictReader(handle).fieldnames or ())
        assert header == expected

    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["datasets"]["transportation_trip"]["source_as_of"] != config_as_of()


def config_as_of() -> str:
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8"))["as_of"]["transportation_trip"]
