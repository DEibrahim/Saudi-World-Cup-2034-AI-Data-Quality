"""Shared deterministic helpers for synthetic data generators.

All randomness is derived from a named stream (seed + stream name), so defects in
one domain do not shift the random sequence of another domain when config changes.
"""

from __future__ import annotations

import csv
import hashlib
import json
import random
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


def stream_rng(seed: int, stream: str) -> random.Random:
    """Return a reproducible Random instance for a named stream."""
    digest = hashlib.sha256(f"{seed}:{stream}".encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def claim_indices(
    rng: random.Random,
    count: int,
    total: int,
    claimed: set[int],
) -> list[int]:
    """Sample indices not already used by another defect injection."""
    available = [i for i in range(total) if i not in claimed]
    chosen = rng.sample(available, min(count, len(available)))
    claimed.update(chosen)
    return chosen


def record_hash(row: Mapping[str, Any]) -> str:
    """Stable hash used for lineage; key order must not matter."""
    payload = json.dumps(row, sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def write_csv(path: Path, rows: Sequence[Mapping[str, Any]], fieldnames: Sequence[str]) -> None:
    """Write a CSV with a fixed column order and explicit UTF-8 encoding."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def iso_datetime(value: str):
    """Parse an ISO-8601 timestamp (Z suffix accepted)."""
    from datetime import datetime

    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def shift_iso(value: str, *, hours: int = 0) -> str:
    """Shift an ISO-8601 timestamp deterministically and return ISO format with Z."""
    from datetime import datetime, timezone

    shifted = iso_datetime(value).astimezone(timezone.utc).timestamp() + hours * 3600
    return (
        datetime.fromtimestamp(shifted, tz=timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )
