"""CLI entry point: generate all synthetic datasets and a deterministic manifest.

Usage (from repository root):
    python -m data_generation.generate_all [--config config/generation.yaml] [--output-dir data/synthetic]
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import yaml

from data_generation.attendance_generator import generate_attendance
from data_generation.common import shift_iso, write_json
from data_generation.match_generator import generate_matches, generate_stadiums
from data_generation.transportation_generator import generate_transportation

# Fixed order makes stale-record injection deterministic.
STALE_ORDER = ("transportation_trip", "attendance_ticket", "match", "stadium")


def generate_all(config_path: str | Path, output_dir: str | Path | None = None) -> dict[str, Any]:
    config = yaml.safe_load(Path(config_path).read_text(encoding="utf-8"))
    output = Path(output_dir or config["output_dir"])
    output.mkdir(parents=True, exist_ok=True)

    stadiums = generate_stadiums(config, output)
    matches, match_defects = generate_matches(config, output)
    attendance, attendance_defects = generate_attendance(config, output, matches, stadiums)
    trips, trip_defects = generate_transportation(config, output, matches)

    as_of = dict(config["as_of"])
    stale_requested = int(config["defects"].get("stale_records", 0))
    stale_applied: list[str] = []
    for dataset in STALE_ORDER[:stale_requested]:
        as_of[dataset] = shift_iso(as_of[dataset], hours=-72)
        stale_applied.append(dataset)

    rows_by_dataset = {
        "stadium": stadiums,
        "match": matches,
        "attendance_ticket": attendance,
        "transportation_trip": trips,
    }
    manifests = {
        name: {
            "file": f"{name}.csv",
            "row_count": len(rows),
            "source_as_of": as_of[name],
            "classification": "SYNTHETIC",
        }
        for name, rows in rows_by_dataset.items()
    }
    manifests["match"]["injected_defects"] = match_defects
    manifests["attendance_ticket"]["injected_defects"] = attendance_defects
    manifests["transportation_trip"]["injected_defects"] = trip_defects
    manifests["stadium"]["injected_defects"] = {}

    manifest = {
        "seed": config["seed"],
        "generated_at": config["platform_as_of"],  # deterministic, not wall-clock
        "platform_as_of": config["platform_as_of"],
        "event_window": config["event_window"],
        "row_counts": {name: len(rows) for name, rows in rows_by_dataset.items()},
        "datasets": manifests,
        "defect_inventory": {
            "match": match_defects,
            "attendance_ticket": attendance_defects,
            "transportation_trip": trip_defects,
            "stale_records": stale_applied,
        },
    }
    write_json(output / "manifest.json", manifest)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic World Cup 2034 datasets")
    parser.add_argument("--config", default="config/generation.yaml")
    parser.add_argument("--output-dir", default=None)
    args = parser.parse_args()
    manifest = generate_all(args.config, args.output_dir)
    for name, details in manifest["datasets"].items():
        print(f"{name}: {details['row_count']} rows -> {details['file']}")
    print(f"manifest: {Path(args.output_dir or 'data/synthetic') / 'manifest.json'}")


if __name__ == "__main__":
    main()
