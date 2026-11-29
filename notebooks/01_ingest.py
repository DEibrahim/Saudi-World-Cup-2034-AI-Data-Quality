# Databricks notebook source
# MAGIC %run "./00_setup"

# COMMAND ----------

# MAGIC %md
# MAGIC # 01 — Ingest registered datasets into Bronze
# MAGIC Calls the same `ingestion.ingest_dataset` used by the local CLI. Synthetic
# MAGIC and public historical sources are both supported through their manifests.

# COMMAND ----------

import json
from pathlib import Path

import yaml

from ingestion.ingest import ingest_dataset

registry = yaml.safe_load(Path(f"{REPO_PATH}/config/datasets.yaml").read_text())["datasets"]


def manifest_location(relative: str):
    if relative.startswith("data/raw/public_historical"):
        return f"{DATA_BASE}/public_historical/manifest.json"
    return f"{DATA_BASE}/synthetic/manifest.json"


for dataset, spec in registry.items():
    manifest_path = Path(manifest_location(spec["manifest"]))
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    if dataset in payload.get("datasets", {}):
        info = payload["datasets"][dataset]
        platform_as_of = payload.get("platform_as_of", info.get("platform_as_of"))
    else:
        info = payload
        platform_as_of = info.get("platform_as_of")

    source = manifest_path.parent / info["file"]
    result = ingest_dataset(
        dataset,
        spec,
        source,
        info,
        bronze_dir=f"{DATA_BASE}/bronze",
        metadata_path=f"{DATA_BASE}/metadata/ingestion_runs.jsonl",
        quarantine_dir=f"{DATA_BASE}/quarantine",
        platform_as_of=platform_as_of,
    )
    print(result["status"], dataset, result["row_count"])
