"""ETL and profiling for the live CFPB structured complaint snapshot.

This stage intentionally uses PySpark to process all ~18 million structured
rows.  The live export no longer contains narratives; those are processed from
the separate official FOIA archive exports in ``prepare_narratives_spark.py``.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def ensure_java_home() -> None:
    candidates = [
        r"C:\Program Files\Microsoft\jdk-17.0.8.7-hotspot",
        r"C:\Program Files\Java\jdk-25.0.2",
        os.environ.get("JAVA_HOME"),
    ]
    for candidate in candidates:
        if candidate and Path(candidate, "bin", "java.exe").exists():
            os.environ["JAVA_HOME"] = candidate
            os.environ["PATH"] = str(Path(candidate, "bin")) + os.pathsep + os.environ.get("PATH", "")
            return
    raise RuntimeError("No usable JDK found")


def build_spark(app_name: str, driver_memory: str = "8g", cores: int = 6):
    ensure_java_home()
    # Spark's Hadoop Shell on Windows requires a valid HADOOP_HOME with
    # winutils.exe.  The project ships a small local tools/hadoop bundle so we
    # do not depend on a system Hadoop installation.
    hadoop_home = os.environ.get("HADOOP_HOME")
    bundled_hadoop = ROOT / "tools" / "hadoop"
    if (bundled_hadoop / "bin" / "winutils.exe").exists():
        os.environ["HADOOP_HOME"] = str(bundled_hadoop)
        os.environ["PATH"] = str(bundled_hadoop / "bin") + os.pathsep + os.environ.get("PATH", "")
    elif hadoop_home and not Path(hadoop_home).exists():
        os.environ.pop("HADOOP_HOME", None)
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    os.environ.setdefault("PYSPARK_DRIVER_PYTHON", sys.executable)
    from pyspark.sql import SparkSession

    artifacts = ROOT / "artifacts" / "spark_tmp"
    artifacts.mkdir(parents=True, exist_ok=True)
    return (
        SparkSession.builder.appName(app_name)
        .master(f"local[{cores}]")
        .config("spark.driver.memory", driver_memory)
        .config("spark.driver.host", "127.0.0.1")
        .config("spark.driver.bindAddress", "127.0.0.1")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", "24")
        .config("spark.driver.maxResultSize", "1g")
        .config("spark.sql.adaptive.enabled", "true")
        .config("spark.local.dir", str(artifacts))
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--input", type=Path, default=ROOT / "data" / "raw" / "complaints.csv"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "data" / "processed" / "structured_clean.parquet",
    )
    parser.add_argument(
        "--metrics",
        type=Path,
        default=ROOT / "artifacts" / "metrics" / "structured_profile.json",
    )
    parser.add_argument("--driver-memory", default="8g")
    parser.add_argument("--cores", type=int, default=6)
    parser.add_argument("--sample", action="store_true", help="Small smoke test")
    args = parser.parse_args()

    started = time.time()
    spark = build_spark("cfpb-structured-etl", args.driver_memory, args.cores)
    spark.sparkContext.setLogLevel("WARN")
    from pyspark.sql import functions as F
    from pyspark.sql.types import StringType, StructField, StructType

    raw_columns = [
        "Date received",
        "Product",
        "Sub-product",
        "Issue",
        "Sub-issue",
        "Company public response",
        "Company",
        "State",
        "ZIP code",
        "Tags",
        "Submitted via",
        "Date sent to company",
        "Company response to consumer",
        "Timely response?",
        "Complaint ID",
    ]
    schema = StructType([StructField(name, StringType(), True) for name in raw_columns])
    df = (
        spark.read.option("header", True)
        .option("mode", "PERMISSIVE")
        .option("multiLine", False)
        .option("escape", '"')
        .schema(schema)
        .csv(str(args.input))
    )
    if args.sample:
        df = df.limit(10_000)

    rename = {
        "Date received": "date_received",
        "Product": "product",
        "Sub-product": "sub_product",
        "Issue": "issue",
        "Sub-issue": "sub_issue",
        "Company public response": "company_public_response",
        "Company": "company",
        "State": "state",
        "ZIP code": "zip_code",
        "Tags": "tags",
        "Submitted via": "submitted_via",
        "Date sent to company": "date_sent",
        "Company response to consumer": "company_response",
        "Timely response?": "timely_response",
        "Complaint ID": "complaint_id",
    }
    for old, new in rename.items():
        df = df.withColumnRenamed(old, new)
    for column in [
        "product",
        "sub_product",
        "issue",
        "sub_issue",
        "company_public_response",
        "company",
        "state",
        "zip_code",
        "tags",
        "submitted_via",
        "company_response",
        "timely_response",
        "complaint_id",
    ]:
        df = df.withColumn(
            column,
            F.when(F.trim(F.col(column)) == "", F.lit(None)).otherwise(F.trim(F.col(column))),
        )
    df = (
        df.withColumn("date_received", F.to_date("date_received", "yyyy-MM-dd"))
        .withColumn("date_sent", F.to_date("date_sent", "yyyy-MM-dd"))
        .withColumn("year", F.year("date_received"))
        .withColumn("complaint_id", F.col("complaint_id").cast("string"))
    )
    clean = df.dropDuplicates(["complaint_id"])

    print("Writing cleaned structured Parquet ...", flush=True)
    clean.write.mode("overwrite").option("compression", "snappy").parquet(
        str(args.output)
    )

    prof = spark.read.parquet(str(args.output))
    total = prof.count()
    distinct_ids = prof.select("complaint_id").distinct().count()
    date_row = prof.agg(
        F.min("date_received").alias("min_date"),
        F.max("date_received").alias("max_date"),
    ).collect()[0]
    null_rows = prof.select(
        [
            F.sum(F.col(c).isNull().cast("int")).alias(c)
            for c in [
                "product",
                "sub_product",
                "issue",
                "sub_issue",
                "company",
                "state",
                "submitted_via",
                "company_response",
                "timely_response",
            ]
        ]
    ).collect()[0].asDict()
    year_counts = {
        str(r["year"]): int(r["count"])
        for r in prof.groupBy("year").count().orderBy("year").collect()
    }
    product_counts = [
        {"product": r["product"], "count": int(r["count"])}
        for r in prof.groupBy("product")
        .count()
        .orderBy(F.desc("count"))
        .limit(20)
        .collect()
    ]
    issue_counts = [
        {"issue": r["issue"], "count": int(r["count"])}
        for r in prof.groupBy("issue")
        .count()
        .orderBy(F.desc("count"))
        .limit(30)
        .collect()
    ]
    summary = {
        "stage": "structured_etl",
        "input": str(args.input.relative_to(ROOT)),
        "output": str(args.output.relative_to(ROOT)),
        "total_rows": int(total),
        "distinct_complaint_ids": int(distinct_ids),
        "min_date": str(date_row["min_date"]),
        "max_date": str(date_row["max_date"]),
        "year_counts": year_counts,
        "null_counts": {k: int(v or 0) for k, v in null_rows.items()},
        "top_products": product_counts,
        "top_issues": issue_counts,
        "elapsed_seconds": round(time.time() - started, 1),
    }
    args.metrics.parent.mkdir(parents=True, exist_ok=True)
    args.metrics.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2)[:4000])
    spark.stop()


if __name__ == "__main__":
    main()
