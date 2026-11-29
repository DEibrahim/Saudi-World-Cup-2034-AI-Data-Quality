"""Silver transformation for the match domain."""

from __future__ import annotations

from pathlib import Path

from pyspark.sql import SparkSession, functions as F

from databricks.common import merge_delta, read_delta
from databricks.silver.common import add_merge_key, apply_quality_flags, clean_id, flag_summary

FINAL_COLUMNS = (
    "match_id",
    "home_team_id",
    "away_team_id",
    "match_date",
    "match_time",
    "stadium_id",
    "home_team_score",
    "away_team_score",
    "match_status",
    "match_duration_min",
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


def transform_match(spark: SparkSession, bronze_dir: str | Path, silver_dir: str | Path) -> dict[str, int]:
    df = read_delta(spark, Path(bronze_dir) / "bronze_match")
    df = (
        df.withColumn("match_id", clean_id("match_id"))
        .withColumn("home_team_id", clean_id("home_team_id"))
        .withColumn("away_team_id", clean_id("away_team_id"))
        .withColumn("stadium_id", clean_id("stadium_id"))
        .withColumn("match_date", F.to_date(F.col("match_date")))
        .withColumn("match_time", F.trim(F.col("match_time")))
        .withColumn("home_team_score", F.col("home_team_score").cast("int"))
        .withColumn("away_team_score", F.col("away_team_score").cast("int"))
        .withColumn("match_status", F.upper(F.trim(F.col("match_status"))))
        .withColumn("match_duration_min", F.col("match_duration_min").cast("int"))
        .withColumn("silver_version", F.lit(1))
    )

    invalid = (
        F.col("match_id").isNull()
        | F.col("home_team_id").isNull()
        | F.col("away_team_id").isNull()
        | F.col("match_date").isNull()
        | F.col("home_team_score").isNull()
        | F.col("away_team_score").isNull()
    )
    df = apply_quality_flags(df, invalid_condition=invalid, duplicate_keys=["match_id"])
    df = add_merge_key(df).select(*FINAL_COLUMNS)
    merge_delta(spark, df, Path(silver_dir) / "silver_match", key_columns=["merge_key"])
    return flag_summary(df)
