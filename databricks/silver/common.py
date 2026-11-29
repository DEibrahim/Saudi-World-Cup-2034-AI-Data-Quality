"""Shared expressions and flagging logic for Silver transformations."""

from __future__ import annotations

from pyspark.sql import DataFrame, functions as F
from pyspark.sql.column import Column
from pyspark.sql.window import Window

MERGE_KEY = "merge_key"

ISO_FORMAT = "yyyy-MM-dd'T'HH:mm:ss'Z'"


def clean_id(column: str) -> Column:
    """Trim, upper-case, and turn empty identifiers into null."""
    trimmed = F.trim(F.col(column))
    return F.upper(F.when(trimmed == "", None).otherwise(trimmed))


def iso_timestamp(column: str) -> Column:
    return F.to_timestamp(F.col(column), ISO_FORMAT)


def apply_quality_flags(
    df: DataFrame,
    *,
    invalid_condition: Column,
    duplicate_keys: list[str],
) -> DataFrame:
    """Classify rows without dropping any, so the DQ Engine can see the evidence.

    quality_flag values:
      INVALID_VALUE      - required field null or unparseable
      DUPLICATE_ISOLATED - repeated business key (first row kept by record_hash)
      OK                 - structurally sound; may still fail a DQ validity rule
      REJECTED           - reserved for file-level rejection (not used in V1)
    """
    window = Window.partitionBy(*duplicate_keys).orderBy(
        F.col("record_hash").asc(), F.col("source_file").asc()
    )
    flagged = df.withColumn("_dup_rank", F.row_number().over(window))
    first_key = F.col(duplicate_keys[0]).isNotNull()
    is_duplicate = (F.col("_dup_rank") > 1) & first_key

    flagged = flagged.withColumn(
        "quality_flag",
        F.when(invalid_condition, F.lit("INVALID_VALUE"))
        .when(is_duplicate, F.lit("DUPLICATE_ISOLATED"))
        .otherwise(F.lit("OK")),
    )
    flagged = flagged.withColumn(
        "reject_reason",
        F.when(invalid_condition, F.lit("INVALID_REQUIRED_VALUE"))
        .when(is_duplicate, F.lit("DUPLICATE"))
        .otherwise(F.lit(None).cast("string")),
    )
    return flagged.drop("_dup_rank")


def add_merge_key(df: DataFrame) -> DataFrame:
    """Build a stable key that distinguishes identical duplicate source rows."""
    window = Window.partitionBy("record_hash").orderBy("source_file", "record_hash")
    return df.withColumn(
        MERGE_KEY,
        F.concat(F.col("record_hash"), F.lit("-"), F.row_number().over(window).cast("string")),
    )


def flag_summary(df: DataFrame) -> dict[str, int]:
    rows = df.groupBy("quality_flag").count().collect()
    return {row["quality_flag"]: int(row["count"]) for row in rows}
