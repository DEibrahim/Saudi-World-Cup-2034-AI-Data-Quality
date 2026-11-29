"""Download the public historical World Cup match dataset from Kaggle.

Requires ~/.kaggle/kaggle.json (never stored in the repo). Writes a manifest and
a small committed sample used by tests.

Usage (from repository root):
    python -m scripts.download_history
"""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path

import kaggle

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "data" / "raw" / "public_historical"
SAMPLE = ROOT / "data" / "sample" / "match_history_sample.csv"
DATASET_SLUG = "sarveshchhetri/fifa-world-cup-dataset-19902022"
URL = f"https://www.kaggle.com/datasets/{DATASET_SLUG}"


def main() -> None:
    TARGET.mkdir(parents=True, exist_ok=True)
    kaggle.api.authenticate()
    kaggle.api.dataset_download_files(DATASET_SLUG, path=str(TARGET), unzip=True, quiet=False)

    with (TARGET / "matches.csv").open("r", newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    years = sorted({int(row["year"]) for row in rows})

    downloaded_at = datetime.now(timezone.utc).isoformat()
    manifest = {
        "dataset": "match_history",
        "source_as_of": downloaded_at,
        "platform_as_of": downloaded_at,
        "source": f"Kaggle: {DATASET_SLUG}",
        "url": URL,
        "license": "CC BY-SA 4.0",
        "attribution": (
            "Sarvesh Chhetri, FIFA World Cup Dataset (1990-2022), CC BY-SA 4.0. "
            "Source: https://www.kaggle.com/datasets/sarveshchhetri/fifa-world-cup-dataset-19902022"
        ),
        "classification": "PUBLIC_HISTORICAL",
        "file": "matches.csv",
        "row_count": len(rows),
        "years": years,
        "collection_method": "Kaggle API dataset_download_files",
        "update_frequency": "annually at source; on demand here",
        "downloaded_at": downloaded_at,
    }
    manifest_text = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    (TARGET / "manifest.json").write_text(manifest_text, encoding="utf-8")

    SAMPLE.parent.mkdir(parents=True, exist_ok=True)
    # Committed copy so CI can verify provenance without Kaggle credentials.
    (SAMPLE.parent / "match_history_manifest.json").write_text(manifest_text, encoding="utf-8")
    with SAMPLE.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows[:20])

    print(f"downloaded {len(rows)} matches, years {years[0]}-{years[-1]}")
    print(f"manifest: {TARGET / 'manifest.json'}")
    print(f"sample: {SAMPLE}")


if __name__ == "__main__":
    main()
