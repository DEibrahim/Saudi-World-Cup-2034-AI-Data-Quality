"""Shared test fixtures for source preparation and Bronze ingestion."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from data_generation.generate_all import generate_all  # noqa: E402
from ingestion.ingest import ingest_dataset  # noqa: E402

CONFIG = ROOT / "config" / "generation.yaml"
REGISTRY = yaml.safe_load((ROOT / "config" / "datasets.yaml").read_text(encoding="utf-8"))["datasets"]


def prepare_sources(base: Path):
    """Generate synthetic inputs and stage the committed history sample."""
    generated = base / "generated"
    manifest = generate_all(CONFIG, generated)

    history_dir = base / "history"
    history_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "data" / "sample" / "match_history_sample.csv", history_dir / "matches.csv")
    history_manifest = {
        "source_as_of": manifest["platform_as_of"],
        "platform_as_of": manifest["platform_as_of"],
        "file": "matches.csv",
        "classification": "PUBLIC_HISTORICAL",
        "row_count": 20,
    }
    (history_dir / "manifest.json").write_text(
        json.dumps(history_manifest, sort_keys=True), encoding="utf-8"
    )
    return generated, manifest


def ingest_all(
    base: Path, bronze_dir: str = "bronze", generated_dir: str = "generated"
) -> None:
    generated = base / generated_dir
    manifest = json.loads((generated / "manifest.json").read_text(encoding="utf-8"))
    for dataset, spec in REGISTRY.items():
        if dataset == "match_history":
            source = base / "history" / "matches.csv"
            info = json.loads((base / "history" / "manifest.json").read_text(encoding="utf-8"))
        else:
            source = generated / f"{dataset}.csv"
            info = manifest["datasets"][dataset]
        ingest_dataset(
            dataset,
            spec,
            source,
            info,
            bronze_dir=base / bronze_dir,
            metadata_path=base / f"{bronze_dir}_runs.jsonl",
            quarantine_dir=base / f"{bronze_dir}_quarantine",
            platform_as_of=manifest["platform_as_of"],
        )
