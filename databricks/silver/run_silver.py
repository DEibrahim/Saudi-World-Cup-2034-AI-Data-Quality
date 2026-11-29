"""CLI entry point for the Silver layer.

Usage (from repository root):
    python -m databricks.silver.run_silver [--datasets match,attendance_ticket,...]
"""

from __future__ import annotations

import argparse

from databricks.common import build_spark
from databricks.silver.transform_attendance import transform_attendance
from databricks.silver.transform_history import transform_match_history
from databricks.silver.transform_match import transform_match
from databricks.silver.transform_stadium import transform_stadium
from databricks.silver.transform_transportation import transform_transportation

TRANSFORMS = {
    "stadium": transform_stadium,
    "match": transform_match,
    "attendance_ticket": transform_attendance,
    "transportation_trip": transform_transportation,
    "match_history": transform_match_history,
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Transform Bronze datasets into Silver")
    parser.add_argument("--bronze-dir", default="data/bronze")
    parser.add_argument("--silver-dir", default="data/silver")
    parser.add_argument("--datasets", default=None, help="comma-separated subset")
    args = parser.parse_args()

    selected = args.datasets.split(",") if args.datasets else list(TRANSFORMS)
    spark = build_spark("swc2034-silver")
    try:
        for dataset in selected:
            summary = TRANSFORMS[dataset](spark, args.bronze_dir, args.silver_dir)
            parts = ", ".join(f"{key}={value}" for key, value in sorted(summary.items()))
            print(f"[SILVER] {dataset}: {parts}")
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
