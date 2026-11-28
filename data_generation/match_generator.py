"""Generate synthetic stadium and match records with controlled defects."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any, Mapping

from data_generation.common import claim_indices, stream_rng, write_csv

TEAM_IDS = [f"T-{i:02d}" for i in range(1, 25)]
MATCH_STATUSES = ("SCHEDULED", "LIVE", "COMPLETED", "COMPLETED", "POSTPONED", "CANCELLED")
KICKOFF_TIMES = ("12:00", "15:00", "18:00", "21:00")
DURATIONS = (90, 90, 95, 100, 105, 120)

MATCH_COLUMNS = (
    "match_id",
    "home_team_id",
    "away_team_id",
    "match_date",
    "match_time",
    "stadium_id",
    "home_team_score",
    "away_team_score",
    "match_status",
    "match_duration_min",
)
STADIUM_COLUMNS = ("stadium_id", "stadium_name", "city", "capacity")


def generate_stadiums(config: Mapping[str, Any], output_dir: Path) -> list[dict[str, str]]:
    rows = [{key: str(value) for key, value in stadium.items()} for stadium in config["stadiums"]]
    write_csv(output_dir / "stadium.csv", rows, STADIUM_COLUMNS)
    return rows


def generate_matches(
    config: Mapping[str, Any], output_dir: Path
) -> tuple[list[dict[str, str]], dict[str, int]]:
    seed = int(config["seed"])
    rng = stream_rng(seed, "match:base")
    start = date.fromisoformat(config["event_window"]["start"])
    span = (date.fromisoformat(config["event_window"]["end"]) - start).days
    stadium_ids = [stadium["stadium_id"] for stadium in config["stadiums"]]
    total = int(config["row_counts"]["match"])

    rows: list[dict[str, str]] = []
    for index in range(1, total + 1):
        home, away = rng.sample(TEAM_IDS, 2)
        match_day = start + timedelta(days=rng.randint(0, span))
        rows.append(
            {
                "match_id": f"M-{index:04d}",
                "home_team_id": home,
                "away_team_id": away,
                "match_date": match_day.isoformat(),
                "match_time": rng.choice(KICKOFF_TIMES),
                "stadium_id": rng.choice(stadium_ids),
                "home_team_score": str(rng.randint(0, 5)),
                "away_team_score": str(rng.randint(0, 5)),
                "match_status": rng.choice(MATCH_STATUSES),
                "match_duration_min": str(rng.choice(DURATIONS)),
            }
        )

    injected = _inject_defects(rows, config.get("defects", {}), seed)
    write_csv(output_dir / "match.csv", rows, MATCH_COLUMNS)
    return rows, injected


def _inject_defects(
    rows: list[dict[str, str]], defects: Mapping[str, Any], seed: int
) -> dict[str, int]:
    # Row 0 is reserved as the duplicate target; it must never itself be changed.
    claimed: set[int] = {0}
    injected: dict[str, int] = {}

    def take(name: str) -> list[int]:
        selected = claim_indices(
            stream_rng(seed, f"match:defect:{name}"), int(defects.get(name, 0)), len(rows), claimed
        )
        injected[name] = len(selected)
        return selected

    anchor_id = rows[0]["match_id"]
    for index in take("duplicate_match_ids"):
        rows[index]["match_id"] = anchor_id

    for index in take("invalid_match_dates"):
        rows[index]["match_date"] = "2034-13-45"

    for index in take("missing_team_ids"):
        rows[index]["home_team_id"] = ""

    for index in take("negative_scores"):
        rows[index]["home_team_score"] = "-1"

    for index in take("orphan_stadium_refs"):
        rows[index]["stadium_id"] = "ST-UNKNOWN"

    return injected
