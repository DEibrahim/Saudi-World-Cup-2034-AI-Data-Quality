# Databricks notebook source
# MAGIC %md
# MAGIC # Saudi World Cup 2034 - Data Quality Dashboard
# MAGIC Independent educational portfolio project. All operational data is SYNTHETIC.
# MAGIC
# MAGIC This notebook uses the registered Unity Catalog tables under
# MAGIC `workspace.swc2034_dq`, so it runs on a SQL warehouse without a cluster.

# COMMAND ----------

# MAGIC %sql
# MAGIC USE CATALOG workspace;
# MAGIC USE SCHEMA swc2034_dq;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Overall data quality status (latest run)

# MAGIC %sql
# MAGIC SELECT dataset_name,
# MAGIC        health_status,
# MAGIC        published_score,
# MAGIC        open_issue_count,
# MAGIC        critical_issue_count
# MAGIC FROM gold_dataset_health
# MAGIC WHERE run_id = (SELECT MAX(run_id) FROM gold_dataset_health)
# MAGIC ORDER BY published_score ASC

# COMMAND ----------

# MAGIC %md
# MAGIC ## Issues by severity

# MAGIC %sql
# MAGIC SELECT severity,
# MAGIC        COUNT(*) AS total_issues,
# MAGIC        SUM(CASE WHEN status <> 'Resolved' THEN 1 ELSE 0 END) AS open_issues
# MAGIC FROM gold_dq_issue
# MAGIC GROUP BY severity
# MAGIC ORDER BY total_issues DESC

# COMMAND ----------

# MAGIC %md
# MAGIC ## Issues by dataset and dimension (latest run)

# MAGIC %sql
# MAGIC SELECT severity, dataset_name, dimension, open_count, total_count
# MAGIC FROM gold_dq_issue_summary
# MAGIC WHERE run_id = (SELECT MAX(run_id) FROM gold_dq_issue_summary)
# MAGIC ORDER BY open_count DESC

# COMMAND ----------

# MAGIC %md
# MAGIC ## Quality trend (line chart: computed_at vs published_score)

# MAGIC %sql
# MAGIC SELECT computed_at, dataset_name, published_score, health_status
# MAGIC FROM gold_dq_trend
# MAGIC ORDER BY computed_at, dataset_name

# COMMAND ----------

# MAGIC %md
# MAGIC ## Most recent rule failures with evidence

# MAGIC %sql
# MAGIC SELECT rule_id, dimension, dataset, severity, checked_count, failed_count, evidence
# MAGIC FROM gold_dq_finding
# MAGIC WHERE run_id = (SELECT MAX(run_id) FROM gold_dq_finding)
# MAGIC   AND status = 'FAIL'
# MAGIC ORDER BY failed_count DESC
