# Databricks notebook source
# MAGIC %run "./00_setup"

# COMMAND ----------

# MAGIC %md
# MAGIC # 04 — AI Data Quality Assistant
# MAGIC Read-only. Uses the same allowlist and grounding validator as the local CLI.

# COMMAND ----------

import json

from ai_assistant.assistant import ask, analyze_issue
from ai_assistant.context.retrieval import get_issues

dbutils.widgets.text(
    "question",
    "What are the critical data quality issues?",
    "Question (Q1-Q8 topics)",
)
question = dbutils.widgets.get("question")

result = ask(question, gold_dir=f"{DATA_BASE}/gold")
print(json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True, default=str))

issues = get_issues(f"{DATA_BASE}/gold")
if issues:
    analysis = analyze_issue(issues[0]["issue_id"], gold_dir=f"{DATA_BASE}/gold")
    print(json.dumps(analysis, indent=2, ensure_ascii=False, sort_keys=True, default=str))
