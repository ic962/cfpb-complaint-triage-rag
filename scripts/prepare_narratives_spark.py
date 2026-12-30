"""Clean narrative corpus, define the label set and build time-based splits.

The split boundary is deliberately after the normal 2025 publication flow:
CFPB stopped discretionary narrative publication in 2026, so the 2025 Q4
test period is the main held-out evaluation and 2026 is kept as a separate
publication-drift check.
"""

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
        "--input", type=Path, default=ROOT / "data" / "interim" / "narratives"
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "data" / "processed" / "narratives",
    )
    parser.add_argument(
        "--metrics-dir",
        type=Path,
        default=ROOT / "artifacts" / "metrics",
    )
    parser.add_argument("--top-n", type=int, default=15)
    parser.add_argument("--min-words", type=int, default=10)
    parser.add_argument("--train-start", default="2024-01-01")
    parser.add_argument("--train-end", default="2025-06-30")
    parser.add_argument("--val-end", default="2025-09-30")
    parser.add_argument("--test-end", default="2025-12-31")
    parser.add_argument("--drift-end", default="2026-08-14")
    parser.add_argument("--driver-memory", default="8g")
    parser.add_argument("--cores", type=int, default=6)
    args = parser.parse_args()
    started = time.time()

    spark = build_spark("cfpb-narratives-prepare", args.driver_memory, args.cores)
    spark.sparkContext.setLogLevel("WARN")
    from pyspark import StorageLevel
    from pyspark.sql import Window
    from pyspark.sql import functions as F

    input_files = sorted(args.input.glob("*.parquet"))
    if not input_files:
        raise SystemExit(f"No parquet files under {args.input}")
    raw = spark.read.parquet(*[str(path) for path in input_files])
    df = (
        raw.withColumn("date_received", F.to_date("date_received", "yyyy-MM-dd"))
        .withColumn("complaint_id", F.col("complaint_id").cast("string"))
        .withColumn("narrative", F.trim(F.regexp_replace("narrative", r"\s+", " ")))
        .withColumn("narrative_len", F.length("narrative"))
        .withColumn("word_count", F.size(F.split("narrative", r"\s+")))
        .withColumn(
            "narrative_hash",
            F.sha2(F.lower(F.regexp_replace("narrative", r"\s+", " ")), 256),
        )
    )
    before_filter = df.count()
    df = df.filter(
        F.col("date_received").isNotNull()
        & F.col("issue").isNotNull()
        & (F.col("word_count") >= args.min_words)
    )
    eligible = df.count()
    # Keep one example per exact normalized narrative to reduce template leakage.
    window = Window.partitionBy("narrative_hash").orderBy(
        "date_received", "complaint_id"
    )
    dedup = (
        df.withColumn("_rn", F.row_number().over(window))
        .filter(F.col("_rn") == 1)
        .drop("_rn")
    )
    dedup = dedup.persist(StorageLevel.DISK_ONLY)
    unique_count = dedup.count()
    dedup = dedup.withColumn(
        "year", F.year("date_received")
    ).withColumn("month", F.date_format("date_received", "yyyy-MM"))

    train_start = F.lit(args.train_start).cast("date")
    train_end = F.lit(args.train_end).cast("date")
    val_end = F.lit(args.val_end).cast("date")
    test_end = F.lit(args.test_end).cast("date")
    drift_end = F.lit(args.drift_end).cast("date")

    train_issues = [
        r["issue"]
        for r in dedup.filter(
            (F.col("date_received") >= train_start)
            & (F.col("date_received") <= train_end)
        )
        .groupBy("issue")
        .count()
        .orderBy(F.desc("count"), "issue")
        .limit(args.top_n)
        .collect()
    ]
    if len(train_issues) != args.top_n:
        raise RuntimeError(
            f"Only {len(train_issues)} label classes found, expected {args.top_n}"
        )
    label_to_id = {label: idx for idx, label in enumerate(train_issues)}
    dedup = dedup.withColumn(
        "label",
        F.when(F.col("issue").isin(train_issues), F.col("issue")).otherwise(
            F.lit(None)
        ),
    )
    dedup = dedup.withColumn(
        "split",
        F.when(F.col("date_received") < train_start, F.lit("history"))
        .when(
            (F.col("date_received") >= train_start)
            & (F.col("date_received") <= train_end),
            F.lit("train"),
        )
        .when(
            (F.col("date_received") > train_end)
            & (F.col("date_received") <= val_end),
            F.lit("val"),
        )
        .when(
            (F.col("date_received") > val_end)
            & (F.col("date_received") <= test_end),
            F.lit("test"),
        )
        .when(
            (F.col("date_received") > test_end)
            & (F.col("date_received") <= drift_end),
            F.lit("drift"),
        )
        .otherwise(F.lit("outside")),
    )
    label_map = {
        "top_n": args.top_n,
        "labels": train_issues,
        "label_to_id": label_to_id,
        "label_selection": "top-N Issue labels by frequency in train period",
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    args.metrics_dir.mkdir(parents=True, exist_ok=True)
    (args.metrics_dir / "label_mapping.json").write_text(
        json.dumps(label_map, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # Historical labeled corpus: used only for retrieval; excludes the test period.
    history = dedup.filter(
        (F.col("split").isin("history", "train", "val")) & F.col("label").isNotNull()
    )
    history.select(
        "complaint_id",
        "date_received",
        "product",
        "sub_product",
        "issue",
        "sub_issue",
        "narrative",
        "narrative_hash",
        "word_count",
        "company",
        "state",
        "tags",
        "submitted_via",
        "label",
    ).repartition(16).write.mode("overwrite").parquet(
        str(args.output_dir / "history_labeled.parquet")
    )

    split_stats: dict[str, dict] = {}
    for split_name in ["history", "train", "val", "test", "drift", "outside"]:
        part = dedup.filter(F.col("split") == split_name)
        part_count = part.count()
        labeled_count = part.filter(F.col("label").isNotNull()).count()
        split_stats[split_name] = {
            "rows": int(part_count),
            "labeled_rows": int(labeled_count),
            "coverage": round(labeled_count / part_count, 4) if part_count else 0.0,
        }
        if split_name in {"train", "val", "test", "drift"}:
            part.select(
                "complaint_id",
                "date_received",
                "product",
                "sub_product",
                "issue",
                "sub_issue",
                "narrative",
                "narrative_hash",
                "word_count",
                "company",
                "state",
                "tags",
                "submitted_via",
                "label",
                "year",
                "month",
            ).repartition(8).write.mode("overwrite").parquet(
                str(args.output_dir / f"{split_name}.parquet")
            )

    test_label_counts = {
        r["label"]: int(r["count"])
        for r in dedup.filter((F.col("split") == "test") & F.col("label").isNotNull())
        .groupBy("label")
        .count()
        .collect()
    }
    train_label_counts = {
        r["label"]: int(r["count"])
        for r in dedup.filter((F.col("split") == "train") & F.col("label").isNotNull())
        .groupBy("label")
        .count()
        .collect()
    }
    summary = {
        "stage": "narratives_prepare",
        "rows_before_min_words": int(before_filter),
        "rows_after_min_words": int(eligible),
        "unique_narratives_after_exact_dedup": int(unique_count),
        "deduplicated_rows": int(eligible - unique_count),
        "min_words": args.min_words,
        "split_dates": {
            "train": [args.train_start, args.train_end],
            "val": [f"{args.train_end} + 1 day", args.val_end],
            "test": [f"{args.val_end} + 1 day", args.test_end],
            "drift": [f"{args.test_end} + 1 day", args.drift_end],
            "history": [None, f"{args.train_start} - 1 day"],
        },
        "split_stats": split_stats,
        "train_label_counts": train_label_counts,
        "test_label_counts": test_label_counts,
        "label_coverage_test": split_stats["test"]["coverage"],
        "label_coverage_drift": split_stats["drift"]["coverage"],
        "elapsed_seconds": round(time.time() - started, 1),
    }
    (args.metrics_dir / "narratives_split_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    spark.stop()


if __name__ == "__main__":
    main()
