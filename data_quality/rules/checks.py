"""Deterministic check implementations.

Every function returns (checked_count, failed_count, evidence_rows). No LLM is
involved; a rule is either PASS or FAIL based purely on the data.
"""

from __future__ import annotations

from functools import reduce
from typing import Any, Mapping, Sequence

from pyspark.sql import DataFrame, functions as F
from pyspark.sql.window import Window


def _evidence(df: DataFrame, columns: Sequence[str]) -> list[dict[str, Any]]:
    rows = df.limit(5).collect()
    return [
        {column: (str(row[column]) if row[column] is not None else None) for column in columns}
        for row in rows
    ]


def _finish(checked: int, failed_df: DataFrame, columns: Sequence[str]):
    return checked, failed_df.count(), _evidence(failed_df, columns)


def not_null(df: DataFrame, columns: Sequence[str]):
    condition = reduce(lambda left, right: left | right, [F.col(c).isNull() for c in columns])
    return _finish(df.count(), df.filter(condition), columns)


def unique(df: DataFrame, columns: Sequence[str]):
    window = Window.partitionBy(*columns).orderBy(
        *[F.col(column).asc_nulls_last() for column in columns]
    )
    duplicates = (
        df.withColumn("_dq_rank", F.row_number().over(window))
        .filter(F.col("_dq_rank") > 1)
        .drop("_dq_rank")
    )
    return _finish(df.count(), duplicates, columns)


def not_equal(df: DataFrame, columns: Sequence[str]):
    left, right = columns[0], columns[1]
    present = F.col(left).isNotNull() & F.col(right).isNotNull()
    return _finish(df.filter(present).count(), df.filter(present & (F.col(left) == F.col(right))), columns)


def date_window(df: DataFrame, columns: Sequence[str], params: Mapping[str, Any]):
    column = columns[0]
    start, end = F.lit(params["start"]).cast("date"), F.lit(params["end"]).cast("date")
    value = F.col(column).cast("date")
    bad = value.isNull() | (value < start) | (value > end)
    return _finish(df.count(), df.filter(bad), columns)


def fk_exists(df: DataFrame, parent: DataFrame, columns: Sequence[str]):
    key = columns[0]
    parent_keys = parent.select(F.col(key)).distinct().withColumnRenamed(key, "_dq_parent_key")
    scoped = df.filter(F.col(key).isNotNull())
    failed = scoped.join(
        F.broadcast(parent_keys),
        scoped[key] == parent_keys["_dq_parent_key"],
        "left_anti",
    )
    return _finish(scoped.count(), failed, columns)


def allowed_values(df: DataFrame, columns: Sequence[str], params: Mapping[str, Any]):
    column = columns[0]
    values = params["values"]
    bad = F.col(column).isNotNull() & ~F.col(column).isin(values)
    return _finish(df.filter(F.col(column).isNotNull()).count(), df.filter(bad), columns)


def non_negative(df: DataFrame, columns: Sequence[str]):
    present = reduce(lambda a, b: a & b, [F.col(c).isNotNull() for c in columns])
    bad = reduce(lambda a, b: a | b, [F.col(c) < 0 for c in columns])
    return _finish(df.filter(present).count(), df.filter(present & bad), columns)


def positive(df: DataFrame, columns: Sequence[str]):
    column = columns[0]
    return _finish(
        df.filter(F.col(column).isNotNull()).count(),
        df.filter(F.col(column).isNotNull() & (F.col(column) <= 0)),
        columns,
    )


def value_range(df: DataFrame, columns: Sequence[str], params: Mapping[str, Any]):
    column = columns[0]
    low, high = params["min"], params["max"]
    present = F.col(column).isNotNull()
    bad = present & ((F.col(column) < low) | (F.col(column) > high))
    return _finish(df.filter(present).count(), df.filter(bad), columns)


def valid_timestamp(df: DataFrame, columns: Sequence[str]):
    bad = reduce(lambda a, b: a | b, [F.col(c).isNull() for c in columns])
    return _finish(df.count(), df.filter(bad), columns)


def ordered_timestamps(df: DataFrame, columns: Sequence[str]):
    early, late = columns[0], columns[1]
    present = F.col(early).isNotNull() & F.col(late).isNotNull()
    return _finish(df.filter(present).count(), df.filter(present & (F.col(late) < F.col(early))), columns)


def less_or_equal(df: DataFrame, columns: Sequence[str]):
    left, right = columns[0], columns[1]
    present = F.col(left).isNotNull() & F.col(right).isNotNull()
    return _finish(df.filter(present).count(), df.filter(present & (F.col(left) > F.col(right))), columns)


def freshness(lag_hours: float, sla_hours: int) -> tuple[int, int, list[dict[str, Any]]]:
    failed = 1 if lag_hours > sla_hours else 0
    evidence = [{"lag_hours": round(lag_hours, 2), "sla_hours": sla_hours}]
    return 1, failed, evidence
