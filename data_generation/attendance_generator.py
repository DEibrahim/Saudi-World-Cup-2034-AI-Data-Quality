"""Generate synthetic ticket scan / attendance records with controlled defects."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Mapping

from data_generation.common import claim_indices, stream_rng, write_csv

TICKET_STATUSES = ("VALID", "USED", "USED", "USED", "VOID", "REJECTED")

ATTENDANCE_COLUMNS = (
    "ticket_id",
    "match_id",
    "stadium_id",
    "ticket_status",
    "entry_timestamp",
    "reported_attendance_count",
)


def generate_attendance(
    config: Mapping[str, Any],
    output_dir: Path,
    matches: list[dict[str, str]],
    stadiums: list[dict[str, str]],
) -> tuple[list[dict[str, str]], dict[str, int]]:
    seed = int(config["seed"])
    rng = stream_rng(seed, "attendance:base")
    capacity_by_stadium = {row["stadium_id"]: int(row["capacity"]) for row in stadiums}
    valid_matches = [
        row
        for row in matches
        if row["stadium_id"] in capacity_by_stadium and row["match_date"] != "2034-13-45"
    ]
    if not valid_matches:
        raise ValueError("No valid matches available to generate attendance records")

    total = int(config["row_counts"]["attendance_ticket"])
    rows: list[dict[str, str]] = []
    for index in range(1, total + 1):
        match = rng.choice(valid_matches)
        stadium_id = match["stadium_id"]
        capacity = capacity_by_stadium[stadium_id]
        kickoff = datetime.fromisoformat(f"{match['match_date']}T{match['match_time']}:00+00:00")
        entry = kickoff + timedelta(minutes=rng.randint(-120, 30))
        rows.append(
            {
                "ticket_id": f"TK-{index:05d}",
                "match_id": match["match_id"],
                "stadium_id": stadium_id,
                "ticket_status": rng.choice(TICKET_STATUSES),
                "entry_timestamp": entry.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "reported_attendance_count": str(rng.randint(1000, min(capacity, 40000))),
            }
        )

    injected = _inject_defects(rows, config.get("defects", {}), seed, capacity_by_stadium)
    write_csv(output_dir / "attendance_ticket.csv", rows, ATTENDANCE_COLUMNS)
    return rows, injected


def _inject_defects(
    rows: list[dict[str, str]],
    defects: Mapping[str, Any],
    seed: int,
    capacity_by_stadium: dict[str, int],
) -> dict[str, int]:
    claimed: set[int] = set()
    injected: dict[str, int] = {}

    def take(name: str) -> list[int]:
        selected = claim_indices(
            stream_rng(seed, f"attendance:defect:{name}"),
            int(defects.get(name, 0)),
            len(rows),
            claimed,
        )
        injected[name] = len(selected)
        return selected

    for index in take("over_capacity"):
        capacity = capacity_by_stadium[rows[index]["stadium_id"]]
        rows[index]["reported_attendance_count"] = str(capacity + 500)

    # Duplicate scans are appended copies: same ticket_id and same entry timestamp.
    duplicate_indices = take("duplicate_scans")
    copies = [dict(rows[index]) for index in duplicate_indices]
    rows.extend(copies)

    for index in take("orphan_match_refs_att"):
        rows[index]["match_id"] = "M-UNKNOWN"

    return injected
