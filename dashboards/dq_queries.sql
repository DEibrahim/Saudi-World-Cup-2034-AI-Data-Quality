-- Data quality dashboard queries.
-- Tables/views expected: gold_dataset_health, gold_dq_metric, gold_dq_issue,
-- gold_dq_finding, gold_dq_trend, gold_dq_issue_summary.
-- In Databricks, register the Gold Delta folders as tables or use the notebook
-- in this directory, which creates temporary views from a configurable path.

-- 1) Overall data quality status (latest run)
SELECT dataset_name,
       health_status,
       published_score,
       open_issue_count,
       critical_issue_count
FROM gold_dataset_health
WHERE run_id = (SELECT MAX(run_id) FROM gold_dataset_health)
ORDER BY published_score ASC;

-- 2) Issues by severity (all open and resolved)
SELECT severity,
       COUNT(*) AS total_issues,
       SUM(CASE WHEN status <> 'Resolved' THEN 1 ELSE 0 END) AS open_issues
FROM gold_dq_issue
GROUP BY severity
ORDER BY total_issues DESC;

-- 3) Issues by dataset and dimension (latest run summary)
SELECT severity,
       dataset_name,
       dimension,
       open_count,
       total_count
FROM gold_dq_issue_summary
WHERE run_id = (SELECT MAX(run_id) FROM gold_dq_issue_summary)
ORDER BY open_count DESC;

-- 4) Quality trend over validation runs
SELECT computed_at,
       dataset_name,
       base_score,
       published_score,
       health_status
FROM gold_dq_trend
ORDER BY computed_at, dataset_name;

-- 5) Duplicate and integrity violations (latest run)
SELECT dataset_name,
       duplicate_count,
       integrity_violations,
       completeness_rate,
       uniqueness_rate,
       validity_rate,
       consistency_rate,
       timeliness_rate
FROM gold_dq_metric
WHERE run_id = (SELECT MAX(run_id) FROM gold_dq_metric)
ORDER BY published_score ASC;

-- 6) Rules that failed most recently, with evidence counts
SELECT rule_id,
       dimension,
       dataset,
       severity,
       checked_count,
       failed_count,
       evidence
FROM gold_dq_finding
WHERE run_id = (SELECT MAX(run_id) FROM gold_dq_finding)
  AND status = 'FAIL'
ORDER BY failed_count DESC;
