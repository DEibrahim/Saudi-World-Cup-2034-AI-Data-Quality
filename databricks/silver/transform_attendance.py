"""Silver transformation for the stadium attendance / ticket domain."""

from __future__ import annotations

from pathlib import Path

from pyspark.sql import SparkSession, functions as F

from databricks.common import merge_delta, read_delta
from databricks.silver.common import (
    add_merge_key,
    apply_quality_flags,
    clean_id,
    flag_summary,
    iso_timestamp,
)

FINAL_COLUMNS = (
    "ticket_id",
    "match_id",
    "stadium_id",
    "ticket_status",
    "entry_timestamp",
    "reported_attendance_count",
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


def transform_attendance(
    spark: SparkSession, bronze_dir: str | Path, silver_dir: str | Path
) -> dict[str, int]:
    df = read_delta(spark, Path(bronze_dir) / "bronze_attendance_ticket")
    df = (
        df.withColumn("ticket_id", clean_id("ticket_id"))
        .withColumn("match_id", clean_id("match_id"))
        .withColumn("stadium_id", clean_id("stadium_id"))
        .withColumn("ticket_status", F.upper(F.trim(F.col("ticket_status"))))
        .withColumn("entry_timestamp", iso_timestamp("entry_timestamp"))
        .withColumn("reported_attendance_count", F.col("reported_attendance_count").cast("int"))
        .withColumn("silver_version", F.lit(1))
    )

    invalid = (
        F.col("ticket_id").isNull()
        | F.col("match_id").isNull()
        | F.col("stadium_id").isNull()
        | F.col("entry_timestamp").isNull()
        | F.col("reported_attendance_count").isNull()
    )
    df = apply_quality_flags(
        df,
        invalid_condition=invalid,
        duplicate_keys=["ticket_id", "entry_timestamp"],
    )
    df = add_merge_key(df).select(*FINAL_COLUMNS)
    merge_delta(
        spark,
        df,
        Path(silver_dir) / "silver_attendance_ticket",
        key_columns=["merge_key"],
    )
    return flag_summary(df)
