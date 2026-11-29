"""Spark session and Delta I/O helpers.

This is the only module that knows how Spark is configured. Processing jobs call
read_delta / write_delta so they remain portable to a Databricks workspace.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from delta import configure_spark_with_delta_pip
from delta.tables import DeltaTable as SparkDeltaTable
from pyspark.sql import DataFrame, SparkSession


def _ensure_java_home() -> None:
    """Repair a stale JAVA_HOME before Spark tries to launch the JVM.

    Spark fails with a silent Windows error when JAVA_HOME points at a missing
    JDK. Prefer an explicit SPARK_JAVA_HOME, then a valid JAVA_HOME, then common
    local JDK installations.
    """
    candidates: list[Path] = []
    override = os.getenv("SPARK_JAVA_HOME")
    if override:
        candidates.append(Path(override))
    current = os.getenv("JAVA_HOME")
    if current:
        candidates.append(Path(current))
    candidates.extend(sorted(Path("C:/Program Files/Java").glob("jdk-*"), reverse=True))
    for candidate in candidates:
        if (candidate / "bin" / "java.exe").exists() or (candidate / "bin" / "java").exists():
            os.environ["JAVA_HOME"] = str(candidate)
            return


def _ensure_hadoop_home() -> str | None:
    """Point Hadoop at a local winutils.exe/hadoop.dll and return the bin path."""
    def valid(path: Path) -> bool:
        return (path / "bin" / "winutils.exe").exists()

    current = os.getenv("HADOOP_HOME")
    home = Path(current) if current and valid(Path(current)) else None
    if home is None:
        candidates = [
            Path(tempfile.gettempdir()) / "opencode" / "hadoop",
            Path("C:/hadoop"),
            Path.home() / ".cli_anything" / "hadoop",
            Path.home() / "hadoop",
        ]
        home = next((candidate for candidate in candidates if valid(candidate)), None)
    if home is None:
        return None

    os.environ["HADOOP_HOME"] = str(home)
    bin_dir = home / "bin"
    os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")
    return str(bin_dir)


def build_spark(app_name: str = "swc2034-silver") -> SparkSession:
    """Create a local SparkSession with Delta Lake extensions enabled."""
    _ensure_java_home()
    hadoop_bin = _ensure_hadoop_home()
    java_options = [
        "-Djava.security.manager=allow",
        # Force Hadoop's pure-Java IO path; the bundled Windows native DLL does
        # not match the Hadoop 3.4 client used by Spark 4.x.
        "-Dhadoop.native.lib=false",
    ]
    if hadoop_bin:
        # Java option parsing eats Windows backslashes; forward slashes are safe.
        java_options.append(f"-Djava.library.path={hadoop_bin.replace(os.sep, '/')}")
    joined_options = " ".join(java_options)
    builder = (
        SparkSession.builder.master(os.getenv("SPARK_MASTER", "local[2]"))
        .appName(app_name)
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config(
            "spark.sql.catalog.spark_catalog",
            "org.apache.spark.sql.delta.catalog.DeltaCatalog",
        )
        .config("spark.sql.shuffle.partitions", "4")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.ui.enabled", "false")
        # Hadoop still calls Subject.getSubject (Java 23 opt-in) and needs hadoop.dll.
        .config("spark.driver.extraJavaOptions", joined_options)
        .config("spark.executor.extraJavaOptions", joined_options)
    )
    return configure_spark_with_delta_pip(builder).getOrCreate()


def read_delta(spark: SparkSession, path: str | Path) -> DataFrame:
    return spark.read.format("delta").load(str(path))


def write_delta(df: DataFrame, path: str | Path, *, mode: str = "overwrite") -> None:
    df.write.format("delta").mode(mode).save(str(path))


def merge_delta(
    spark: SparkSession,
    df: DataFrame,
    path: str | Path,
    *,
    key_columns: list[str],
) -> None:
    """Idempotent upsert into a Delta table.

    The first run creates the table; later runs update matching keys and insert
    new ones. A deterministic `merge_key` keeps duplicate scan events distinct.
    """
    target_path = str(path)
    if not SparkDeltaTable.isDeltaTable(spark, target_path):
        df.write.format("delta").mode("overwrite").save(target_path)
        return
    target = SparkDeltaTable.forPath(spark, target_path)
    target_columns = {field.name for field in target.toDF().schema.fields}
    missing = [field for field in df.schema.fields if field.name not in target_columns]
    if missing:
        escaped_path = Path(target_path).resolve().as_posix()
        additions = ", ".join(
            f"`{field.name}` {field.dataType.simpleString()}" for field in missing
        )
        spark.sql(f"ALTER TABLE delta.`{escaped_path}` ADD COLUMNS ({additions})")
        target = SparkDeltaTable.forPath(spark, target_path)
    condition = " AND ".join(f"target.{column} = source.{column}" for column in key_columns)
    (
        target.alias("target")
        .merge(df.alias("source"), condition)
        .whenMatchedUpdateAll()
        .whenNotMatchedInsertAll()
        .execute()
    )
