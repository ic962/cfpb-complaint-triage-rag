"""Run local Ollama RAG (or no-retrieval comparison) on a fixed test sample."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from complaint_triage.embeddings import Embedder  # noqa: E402
from complaint_triage.io_utils import read_json  # noqa: E402
from complaint_triage.ollama_client import OllamaClient  # noqa: E402
from complaint_triage.rag_core import run_rag_case  # noqa: E402
from complaint_triage.retrieval import QdrantRetriever  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", type=Path, default=ROOT / "artifacts" / "eval" / "rag_sample.parquet")
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--mode", choices=["rag", "no_rag"], default="rag")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--model", default="qwen2.5:7b")
    parser.add_argument("--embedding-model", default="BAAI/bge-small-en-v1.5")
    parser.add_argument("--qdrant-url", default="http://127.0.0.1:6333")
    parser.add_argument("--collection", default="cfpb_historical_narratives")
    args = parser.parse_args()
    if args.output is None:
        args.output = (
            ROOT / "artifacts" / "eval" / ("rag_results.jsonl" if args.mode == "rag" else "no_rag_results.jsonl")
        )
    label_map = read_json(ROOT / "artifacts" / "metrics" / "label_mapping.json")
    labels = label_map["labels"]
    sample = pd.read_parquet(args.sample)
    if args.limit:
        sample = sample.head(args.limit)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if args.output.exists():
        for line in args.output.read_text(encoding="utf-8").splitlines():
            try:
                done.add(str(json.loads(line)["complaint_id"]))
            except Exception:  # noqa: BLE001
                pass
    embedder = None
    retriever = None
    if args.mode == "rag":
        embedder = Embedder(
            model_name=args.embedding_model, cache_folder=ROOT / "models" / "hf"
        )
        retriever = QdrantRetriever(
            collection_name=args.collection, url=args.qdrant_url
        )
    llm = OllamaClient(model=args.model, timeout=600)
    llm.require_model()
    started = time.time()
    with args.output.open("a", encoding="utf-8") as handle:
        for i, row in sample.iterrows():
            complaint_id = str(row["complaint_id"])
            if complaint_id in done:
                continue
            record = run_rag_case(
                narrative=str(row["narrative"]),
                product=str(row["product"]),
                candidate_labels=labels,
                retriever=retriever,
                embedder=embedder,
                llm=llm,
                use_retrieval=args.mode == "rag",
                k=args.k,
            )
            record["complaint_id"] = complaint_id
            record["true_issue"] = str(row["label"])
            record["product"] = str(row["product"])
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            handle.flush()
            print(
                f"[{i + 1}/{len(sample)}] {complaint_id} "
                f"valid_json={record['valid_json']} "
                f"elapsed={time.time() - started:.1f}s",
                flush=True,
            )
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
