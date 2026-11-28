"""Generate synthetic transportation trips with controlled defects."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Mapping

from data_generation.common import claim_indices, stream_rng, write_csv

TRANSPORT_STATUSES = ("SCHEDULED", "IN_TRANSIT", "COMPLETED", "COMPLETED", "DELAYED", "CANCELLED")
ROUTES = ("R-01", "R-02", "R-03", "R-04", "R-05")
LOCATIONS = ("Riyadh", "Jeddah", "Dammam", "Abha", "Makkah", "Medina")

TRIP_COLUMNS = (
    "trip_id",
    "vehicle_id",
    "route_id",
    "origin",
    "destination",
    "departure_ts",
    "arrival_ts",
    "passenger_count",
    "match_id",
    "transport_status",
)


def generate_transportation(
    config: Mapping[str, Any], output_dir: Path, matches: list[dict[str, str]]
) -> tuple[list[dict[str, str]], dict[str, int]]:
    seed = int(config["seed"])
    rng = stream_rng(seed, "transportation:base")
    valid_matches = [row for row in matches if row["match_date"] != "2034-13-45"]
    if not valid_matches:
        raise ValueError("No valid matches available to generate transportation records")

    total = int(config["row_counts"]["transportation_trip"])
    rows: list[dict[str, str]] = []
    for index in range(1, total + 1):
        match = rng.choice(valid_matches)
        kickoff = datetime.fromisoformat(f"{match['match_date']}T{match['match_time']}:00+00:00")
        departure = kickoff - timedelta(hours=rng.randint(2, 6))
        arrival = departure + timedelta(hours=rng.randint(1, 3))
        origin, destination = rng.sample(LOCATIONS, 2)
        rows.append(
            {
                "trip_id": f"TR-{index:05d}",
                "vehicle_id": f"V-{rng.randint(1, 40):03d}",
                "route_id": rng.choice(ROUTES),
                "origin": origin,
                "destination": destination,
                "departure_ts": departure.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "arrival_ts": arrival.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "passenger_count": str(rng.randint(0, 60)),
                "match_id": match["match_id"],
                "transport_status": rng.choice(TRANSPORT_STATUSES),
            }
        )

    injected = _inject_defects(rows, config.get("defects", {}), seed)
    write_csv(output_dir / "transportation_trip.csv", rows, TRIP_COLUMNS)
    return rows, injected


def _inject_defects(
    rows: list[dict[str, str]], defects: Mapping[str, Any], seed: int
) -> dict[str, int]:
    claimed: set[int] = set()
    injected: dict[str, int] = {}

    def take(name: str) -> list[int]:
        selected = claim_indices(
            stream_rng(seed, f"transportation:defect:{name}"),
            int(defects.get(name, 0)),
            len(rows),
            claimed,
        )
        injected[name] = len(selected)
        return selected

    for index in take("negative_passengers"):
        rows[index]["passenger_count"] = "-3"

    for index in take("reversed_trip_times"):
        departure = datetime.fromisoformat(rows[index]["departure_ts"].replace("Z", "+00:00"))
        rows[index]["arrival_ts"] = (departure - timedelta(hours=1)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )

    for index in take("orphan_match_refs_trip"):
        rows[index]["match_id"] = "M-UNKNOWN"

    return injected
