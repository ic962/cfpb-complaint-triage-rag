"""Create embedding shards for the historical narrative corpus.

Each shard is an atomic pair: ``emb_XXXXX.npy`` (float32, normalized) and
``meta_XXXXX.parquet``.  Existing pairs are skipped, so the process can resume.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from complaint_triage.embeddings import Embedder  # noqa: E402
from complaint_triage.text import redact_for_display, truncate_chars  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--input",
        type=Path,
        default=ROOT / "data" / "processed" / "narratives" / "history_labeled.parquet",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "artifacts" / "embeddings",
    )
    parser.add_argument("--model", default="BAAI/bge-small-en-v1.5")
    parser.add_argument("--batch-size", type=int, default=8192)
    parser.add_argument("--max-shards", type=int, default=0)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    started = time.time()

    embedder = Embedder(model_name=args.model, cache_folder=ROOT / "models" / "hf")
    print(
        f"model={embedder.model_name} device={embedder.device} dim={embedder.dimension}",
        flush=True,
    )
    files = sorted(args.input.glob("*.parquet"))
    if not files:
        raise SystemExit(f"No parquet files under {args.input}")
    shard_idx = 0
    total_rows = 0
    for file_idx, path in enumerate(files):
        pf = pq.ParquetFile(path)
        for batch in pf.iter_batches(batch_size=args.batch_size):
            if args.max_shards and shard_idx >= args.max_shards:
                break
            emb_path = args.output_dir / f"emb_{shard_idx:05d}.npy"
            meta_path = args.output_dir / f"meta_{shard_idx:05d}.parquet"
            if emb_path.exists() and meta_path.exists():
                n_existing = len(pd.read_parquet(meta_path, columns=["complaint_id"]))
                total_rows += n_existing
                print(
                    f"[skip] shard {shard_idx:05d} ({n_existing} rows, file {file_idx + 1}/{len(files)})",
                    flush=True,
                )
                shard_idx += 1
                continue
            data = batch.to_pydict()
            narratives = [v or "" for v in data["narrative"]]
            start = time.perf_counter()
            vectors = embedder.encode(narratives, batch_size=256)
            elapsed = time.perf_counter() - start
            dates = data["date_received"]
            meta = pd.DataFrame(
                {
                    "complaint_id": [str(v) for v in data["complaint_id"]],
                    "product": [v or "" for v in data["product"]],
                    "issue": [v or "" for v in data["issue"]],
                    "label": [v or "" for v in data["label"]],
                    "date_received": [v.isoformat() if hasattr(v, "isoformat") else str(v) for v in dates],
                    "word_count": [int(v or 0) for v in data["word_count"]],
                    "snippet": [truncate_chars(redact_for_display(t), 360) for t in narratives],
                }
            )
            tmp_emb = emb_path.with_name(emb_path.stem + "_tmp.npy")
            with tmp_emb.open("wb") as handle:
                np.save(handle, vectors)
            tmp_emb.replace(emb_path)
            tmp_meta = meta_path.with_suffix(".parquet.tmp")
            meta.to_parquet(tmp_meta, index=False, compression="zstd")
            tmp_meta.replace(meta_path)
            total_rows += len(meta)
            print(
                f"[ok  ] shard {shard_idx:05d}: {len(meta)} rows, "
                f"{len(meta) / max(elapsed, 1e-6):.1f} texts/s, "
                f"file {file_idx + 1}/{len(files)}, elapsed {elapsed:.1f}s",
                flush=True,
            )
            shard_idx += 1
        if args.max_shards and shard_idx >= args.max_shards:
            break

    manifest = {
        "model": embedder.model_name,
        "device": embedder.device,
        "dimension": embedder.dimension,
        "shards": shard_idx,
        "rows": total_rows,
        "elapsed_seconds": round(time.time() - started, 1),
        "input": str(args.input.relative_to(ROOT)),
        "output_dir": str(args.output_dir.relative_to(ROOT)),
        "max_shards": args.max_shards,
    }
    (args.output_dir / "embedding_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
