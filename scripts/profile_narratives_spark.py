"""Profile the extracted CFPB narrative corpus with Spark."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from etl_structured_spark import build_spark  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--input",
        type=Path,
        default=ROOT / "data" / "interim" / "narratives",
    )
    parser.add_argument(
        "--metrics-dir",
        type=Path,
        default=ROOT / "artifacts" / "metrics",
    )
    args = parser.parse_args()
    started = time.time()
    spark = build_spark("cfpb-narratives-profile", "8g", 6)
    spark.sparkContext.setLogLevel("WARN")
    from pyspark.sql import functions as F
    from pyspark.sql.window import Window

    input_files = sorted(args.input.glob("*.parquet"))
    if not input_files:
        raise SystemExit(f"No parquet files under {args.input}")
    df = spark.read.parquet(*[str(path) for path in input_files])
    df = (
        df.withColumn("date_received", F.to_date("date_received", "yyyy-MM-dd"))
        .withColumn("year", F.year("date_received"))
        .withColumn("month", F.date_format("date_received", "yyyy-MM"))
        .withColumn("complaint_id", F.col("complaint_id").cast("string"))
        .withColumn("narrative_len", F.length("narrative"))
        .withColumn("word_count", F.size(F.split(F.trim("narrative"), r"\s+")))
        .withColumn("narrative_hash", F.sha2(F.lower(F.regexp_replace("narrative", r"\s+", " ")), 256))
    )
    df.cache()
    total = df.count()
    date_row = df.agg(
        F.min("date_received").alias("min_date"),
        F.max("date_received").alias("max_date"),
    ).collect()[0]
    year_rows = df.groupBy("year").count().orderBy("year").collect()
    year_counts = {str(r["year"]): int(r["count"]) for r in year_rows}

    top_products = [
        {"product": r["product"], "count": int(r["count"])}
        for r in df.groupBy("product")
        .count()
        .orderBy(F.desc("count"))
        .limit(30)
        .collect()
    ]
    top_issues = [
        {"issue": r["issue"], "count": int(r["count"])}
        for r in df.groupBy("issue")
        .count()
        .orderBy(F.desc("count"))
        .limit(40)
        .collect()
    ]
    # Exact duplicate rows/all distinct values only among narrative text.
    unique_hash_count = df.select("narrative_hash").distinct().count()
    duplicate_hash_rows = total - unique_hash_count
    quantiles = df.approxQuantile(
        "word_count", [0.1, 0.25, 0.5, 0.75, 0.9, 0.99], 0.01
    )
    null_exprs = [
        F.sum(
            (F.col(c).isNull() | (F.trim(F.col(c)) == "")).cast("int")
        ).alias(c)
        for c in ["product", "sub_product", "issue", "sub_issue", "date_received", "narrative"]
    ]
    null_counts = {
        k: int(v or 0) for k, v in df.select(null_exprs).collect()[0].asDict().items()
    }

    args.metrics_dir.mkdir(parents=True, exist_ok=True)
    df.groupBy("year", "product").count().orderBy("year", F.desc("count")).write.mode(
        "overwrite"
    ).option("header", True).csv(str(args.metrics_dir / "narrative_product_year.csv"))
    df.groupBy("year", "issue").count().orderBy("year", F.desc("count")).write.mode(
        "overwrite"
    ).option("header", True).csv(str(args.metrics_dir / "narrative_issue_year.csv"))
    df.groupBy("month").count().orderBy("month").write.mode("overwrite").option(
        "header", True
    ).csv(str(args.metrics_dir / "narrative_month_counts.csv"))

    summary = {
        "stage": "narratives_profile",
        "input": str(args.input.relative_to(ROOT)),
        "total_rows": int(total),
        "distinct_narrative_hashes": int(unique_hash_count),
        "duplicate_hash_rows": int(duplicate_hash_rows),
        "min_date": str(date_row["min_date"]),
        "max_date": str(date_row["max_date"]),
        "year_counts": year_counts,
        "top_products": top_products,
        "top_issues": top_issues,
        "word_count_quantiles": {
            "p10": float(quantiles[0]),
            "p25": float(quantiles[1]),
            "p50": float(quantiles[2]),
            "p75": float(quantiles[3]),
            "p90": float(quantiles[4]),
            "p99": float(quantiles[5]),
        },
        "empty_or_null_counts": null_counts,
        "elapsed_seconds": round(time.time() - started, 1),
    }
    out = args.metrics_dir / "narratives_profile.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2)[:8000])
    spark.stop()


if __name__ == "__main__":
    main()
