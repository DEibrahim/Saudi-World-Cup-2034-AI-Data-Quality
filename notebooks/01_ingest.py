# Databricks notebook source
# MAGIC %run "./00_setup"

# COMMAND ----------

# MAGIC %md
# MAGIC # 01 — Ingest synthetic data into Bronze
# MAGIC Calls the same `ingestion.ingest_dataset` used by the local CLI.

# COMMAND ----------

import json
from pathlib import Path

import yaml

from ingestion.ingest import ingest_dataset

registry = yaml.safe_load(Path(f"{REPO_PATH}/config/datasets.yaml").read_text())["datasets"]
manifest = json.loads(Path(f"{DATA_BASE}/synthetic/manifest.json").read_text(encoding="utf-8"))

for dataset, spec in registry.items():
    result = ingest_dataset(
        dataset,
        spec,
        Path(f"{DATA_BASE}/synthetic/{manifest['datasets'][dataset]['file']}"),
        manifest["datasets"][dataset],
        bronze_dir=f"{DATA_BASE}/bronze",
        metadata_path=f"{DATA_BASE}/metadata/ingestion_runs.jsonl",
        quarantine_dir=f"{DATA_BASE}/quarantine",
        platform_as_of=manifest["platform_as_of"],
    )
    print(result["status"], dataset, result["row_count"])
