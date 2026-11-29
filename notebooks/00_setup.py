# Databricks notebook source
# MAGIC %md
# MAGIC # 00 — Setup
# MAGIC Adds the uploaded repository to `sys.path`. All notebooks below import the
# MAGIC same Python modules that run locally; no logic is duplicated here.

# MAGIC %pip install deltalake==1.7.0 pyarrow==26.0.1 --quiet

# COMMAND ----------

import sys

REPO_PATH = "/Workspace/Shared/SWC2034-DQ/repo"
WORKSPACE_BASE = "/Workspace/Shared/SWC2034-DQ"
DATA_BASE = f"{WORKSPACE_BASE}/data"

if REPO_PATH not in sys.path:
    sys.path.insert(0, REPO_PATH)

print(f"repo: {REPO_PATH}")
print(f"data: {DATA_BASE}")
