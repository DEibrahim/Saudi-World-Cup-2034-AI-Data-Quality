"""Silver transformation for the public historical World Cup match dataset.

Raw source: Kaggle `sarveshchhetri/fifa-world-cup-dataset-19902022` (CC BY-SA 4.0).
Only the available fields are used; unavailable fields stay null instead of being
invented (e.g. exact match date, kickoff time, duration).
"""

from __future__ import annotations

from pathlib import Path

from pyspark.sql import SparkSession, functions as F

from databricks.common import merge_delta, read_delta
from databricks.silver.common import add_merge_key, apply_quality_flags, flag_summary

FINAL_COLUMNS = (
    "match_id",
    "match_year",
    "stage",
    "home_team_id",
    "home_team_name",
    "away_team_id",
    "away_team_name",
    "stadium_id",
    "venue",
    "home_goals",
    "away_goals",
    "total_goals",
    "result",
    "match_status",
    "run_id",
    "source_system",
    "source_file",
    "ingested_at",
    "ingest_date",
    "platform_as_of",
    "source_as_of",
    "record_hash",
    "merge_key",
    "silver_version",
    "quality_flag",
    "reject_reason",
)


def _stable_id(column: str, prefix: str) -> F.Column:
    """Deterministic surrogate key from a name, e.g. `T-3F2A9C01`."""
    return F.concat(F.lit(prefix), F.substring(F.sha2(F.upper(F.trim(F.col(column))), 256), 0, 8))


def transform_match_history(
    spark: SparkSession, bronze_dir: str | Path, silver_dir: str | Path
) -> dict[str, int]:
    df = read_delta(spark, Path(bronze_dir) / "bronze_match_history")
    df = (
        df.withColumn("match_id", F.concat(F.lit("H-"), F.col("match_id")))
        .withColumn("match_year", F.col("year").cast("int"))
        .withColumn("stage", F.trim(F.col("stage")))
        .withColumn("home_team_name", F.trim(F.col("home_team")))
        .withColumn("away_team_name", F.trim(F.col("away_team")))
        .withColumn("home_team_id", _stable_id("home_team", "T-"))
        .withColumn("away_team_id", _stable_id("away_team", "T-"))
        .withColumn("venue", F.trim(F.col("venue")))
        .withColumn("stadium_id", _stable_id("venue", "S-"))
        .withColumn("home_goals", F.col("home_goals").cast("int"))
        .withColumn("away_goals", F.col("away_goals").cast("int"))
        .withColumn("total_goals", F.col("total_goals").cast("int"))
        .withColumn("result", F.trim(F.col("result")))
        # Historical results are final; this is derived, not a raw source field.
        .withColumn("match_status", F.lit("COMPLETED"))
        .withColumn("silver_version", F.lit(1))
    )

    invalid = (
        F.col("match_id").isNull()
        | F.col("match_year").isNull()
        | F.col("home_team_name").isNull()
        | F.col("away_team_name").isNull()
        | F.col("home_goals").isNull()
        | F.col("away_goals").isNull()
    )
    df = apply_quality_flags(df, invalid_condition=invalid, duplicate_keys=["match_id"])
    df = add_merge_key(df).select(*FINAL_COLUMNS)
    merge_delta(
        spark,
        df,
        Path(silver_dir) / "silver_match_history",
        key_columns=["merge_key"],
    )
    return flag_summary(df)
