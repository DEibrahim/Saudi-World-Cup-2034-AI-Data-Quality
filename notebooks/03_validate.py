# Databricks notebook source
# MAGIC %run "./00_setup"

# COMMAND ----------

# MAGIC %md
# MAGIC # 03 — Deterministic data quality validation
# MAGIC Writes findings, issues, metrics, and health to Gold Delta tables.

# COMMAND ----------

from data_quality.validation.run_validation import run_validation

summary = run_validation(
    spark,
    silver_dir=f"{DATA_BASE}/silver",
    gold_dir=f"{DATA_BASE}/gold",
    rules_path=f"{REPO_PATH}/config/dq_rules.yaml",
    scoring_path=f"{REPO_PATH}/config/scoring.yaml",
)
print(summary)
