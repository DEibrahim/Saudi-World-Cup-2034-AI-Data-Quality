"""Silver transformation for the stadium dimension."""

from __future__ import annotations

from pathlib import Path

from pyspark.sql import SparkSession, functions as F

from databricks.common import read_delta, write_delta
from databricks.silver.common import apply_quality_flags, clean_id, flag_summary

FINAL_COLUMNS = (
    "stadium_id",
    "stadium_name",
    "city",
    "capacity",
    "run_id",
    "source_system",
    "source_file",
    "ingested_at",
    "ingest_date",
    "platform_as_of",
    "source_as_of",
    "record_hash",
    "silver_version",
    "quality_flag",
    "reject_reason",
)


def transform_stadium(spark: SparkSession, bronze_dir: str | Path, silver_dir: str | Path) -> dict[str, int]:
    df = read_delta(spark, Path(bronze_dir) / "bronze_stadium")
    df = (
        df.withColumn("stadium_id", clean_id("stadium_id"))
        .withColumn("stadium_name", F.trim(F.col("stadium_name")))
        .withColumn("city", F.trim(F.col("city")))
        .withColumn("capacity", F.col("capacity").cast("int"))
        .withColumn("silver_version", F.lit(1))
    )
    invalid = (
        F.col("stadium_id").isNull()
        | F.col("stadium_name").isNull()
        | F.col("city").isNull()
        | F.col("capacity").isNull()
        | (F.col("capacity") <= 0)
    )
    df = apply_quality_flags(df, invalid_condition=invalid, duplicate_keys=["stadium_id"])
    df = df.select(*FINAL_COLUMNS)
    write_delta(df, Path(silver_dir) / "silver_stadium")
    return flag_summary(df)
