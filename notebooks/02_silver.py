# Databricks notebook source
# MAGIC %run "./00_setup"

# COMMAND ----------

# MAGIC %md
# MAGIC # 02 — Bronze to Silver with PySpark
# MAGIC Uses the workspace Spark session; transforms are the same functions as locally.

# COMMAND ----------

from databricks.silver.run_silver import TRANSFORMS

for name, transform in TRANSFORMS.items():
    summary = transform(spark, f"{DATA_BASE}/bronze", f"{DATA_BASE}/silver")
    print(name, summary)
