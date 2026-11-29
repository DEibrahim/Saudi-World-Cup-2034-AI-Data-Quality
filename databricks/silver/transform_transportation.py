"""Silver transformation for the transportation domain."""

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
    "trip_id",
    "vehicle_id",
    "route_id",
    "origin",
    "destination",
    "departure_ts",
    "arrival_ts",
    "passenger_count",
    "match_id",
    "transport_status",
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


def transform_transportation(
    spark: SparkSession, bronze_dir: str | Path, silver_dir: str | Path
) -> dict[str, int]:
    df = read_delta(spark, Path(bronze_dir) / "bronze_transportation_trip")
    df = (
        df.withColumn("trip_id", clean_id("trip_id"))
        .withColumn("vehicle_id", clean_id("vehicle_id"))
        .withColumn("route_id", clean_id("route_id"))
        .withColumn("origin", F.trim(F.col("origin")))
        .withColumn("destination", F.trim(F.col("destination")))
        .withColumn("departure_ts", iso_timestamp("departure_ts"))
        .withColumn("arrival_ts", iso_timestamp("arrival_ts"))
        .withColumn("passenger_count", F.col("passenger_count").cast("int"))
        .withColumn("match_id", clean_id("match_id"))
        .withColumn("transport_status", F.upper(F.trim(F.col("transport_status"))))
        .withColumn("silver_version", F.lit(1))
    )

    # Logical defects (negative passengers, reversed times, orphan FKs) stay OK
    # so the deterministic DQ Engine can detect them in the next phase.
    invalid = (
        F.col("trip_id").isNull()
        | F.col("vehicle_id").isNull()
        | F.col("route_id").isNull()
        | F.col("departure_ts").isNull()
        | F.col("arrival_ts").isNull()
        | F.col("passenger_count").isNull()
    )
    df = apply_quality_flags(df, invalid_condition=invalid, duplicate_keys=["trip_id"])
    df = add_merge_key(df).select(*FINAL_COLUMNS)
    merge_delta(
        spark,
        df,
        Path(silver_dir) / "silver_transportation_trip",
        key_columns=["merge_key"],
    )
    return flag_summary(df)
