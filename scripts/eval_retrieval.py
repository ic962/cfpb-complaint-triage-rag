"""Evaluate historical-case retrieval on the held-out test sample."""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from complaint_triage.embeddings import Embedder  # noqa: E402
from complaint_triage.retrieval import QdrantRetriever  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", type=Path, default=ROOT / "artifacts" / "eval" / "rag_sample.parquet")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts" / "metrics" / "retrieval_metrics.json")
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--model", default="BAAI/bge-small-en-v1.5")
    parser.add_argument("--collection", default="cfpb_historical_narratives")
    parser.add_argument("--qdrant-url", default="http://127.0.0.1:6333")
    args = parser.parse_args()
    sample = pd.read_parquet(args.sample)
    embedder = Embedder(model_name=args.model, cache_folder=ROOT / "models" / "hf")
    retriever = QdrantRetriever(collection_name=args.collection, url=args.qdrant_url)
    rows = []
    latencies = []
    for idx, row in sample.iterrows():
        started = time.perf_counter()
        vector = embedder.encode_query(str(row["narrative"]))
        retrieved = retriever.search(vector, k=args.top_k)
        latency = time.perf_counter() - started
        latencies.append(latency)
        issues = [item["payload"].get("issue") for item in retrieved]
        true = str(row["label"])
        first = next((i + 1 for i, issue in enumerate(issues) if issue == true), None)
        rows.append(
            {
                "complaint_id": str(row["complaint_id"]),
                "true_issue": true,
                **{f"same_issue_at_{k}": (true in issues[:k]) for k in (1, 3, 5, 10)},
                "first_same_issue_rank": first,
                "reciprocal_rank": (1.0 / first) if first else 0.0,
                "top_similarity": retrieved[0]["score"] if retrieved else None,
                "retrieved_issues": " | ".join(str(x) for x in issues),
                "latency_sec": latency,
            }
        )
        print(f"[{idx + 1}/{len(sample)}] {row['complaint_id']} first_rank={first}", flush=True)
    frame = pd.DataFrame(rows)
    metrics = {
        "stage": "retrieval_eval",
        "n": int(len(frame)),
        "top_k": args.top_k,
        "model": args.model,
        "collection": args.collection,
        "same_issue_rate_at": {
            k: float(frame[f"same_issue_at_{k}"].mean()) for k in (1, 3, 5, 10)
        },
        "mrr": float(frame["reciprocal_rank"].mean()),
        "mean_similarity": float(frame["top_similarity"].dropna().mean()),
        "mean_latency_sec": float(statistics.mean(latencies)),
        "median_latency_sec": float(statistics.median(latencies)),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    frame.to_csv(args.output.with_name("retrieval_per_query.csv"), index=False)
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
