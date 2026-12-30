"""Upsert embedding shards into a Qdrant collection."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from complaint_triage.io_utils import read_json, write_json  # noqa: E402

POINT_NAMESPACE = uuid.UUID("c2e4f2f2-70a5-4e4a-8f10-68b6c0b2a001")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--embeddings-dir", type=Path, default=ROOT / "artifacts" / "embeddings"
    )
    parser.add_argument(
        "--collection", default="cfpb_historical_narratives"
    )
    parser.add_argument("--url", default="http://127.0.0.1:6333")
    parser.add_argument("--recreate", action="store_true")
    parser.add_argument("--limit-shards", type=int, default=0)
    args = parser.parse_args()

    for key in ("NO_PROXY", "no_proxy"):
        current = os.environ.get(key, "")
        values = [v for v in current.split(",") if v]
        for host in ("127.0.0.1", "localhost"):
            if host not in values:
                values.append(host)
        os.environ[key] = ",".join(values)

    from qdrant_client import QdrantClient
    from qdrant_client.models import Distance, PointStruct, VectorParams

    manifest_path = args.embeddings_dir / "embedding_manifest.json"
    if manifest_path.exists():
        manifest = read_json(manifest_path)
        dim = int(manifest["dimension"])
    else:
        emb0 = args.embeddings_dir / "emb_00000.npy"
        if not emb0.exists():
            raise FileNotFoundError(
                f"Need {manifest_path} or at least {emb0} to determine dimension"
            )
        dim = int(np.load(emb0, mmap_mode="r").shape[1])
    client = QdrantClient(url=args.url, timeout=120)
    progress_path = args.embeddings_dir / "qdrant_progress.json"
    exists = False
    try:
        client.get_collection(args.collection)
        exists = True
    except Exception:  # noqa: BLE001
        exists = False
    if args.recreate and exists:
        client.delete_collection(args.collection)
        exists = False
    if not exists:
        client.create_collection(
            collection_name=args.collection,
            vectors_config=VectorParams(size=dim, distance=Distance.COSINE, on_disk=True),
        )
        completed: list[int] = []
        write_json(progress_path, {"collection": args.collection, "completed_shards": completed})
        print(f"created collection {args.collection} dim={dim}", flush=True)
    else:
        progress = read_json(progress_path) if progress_path.exists() else {}
        completed = progress.get("completed_shards", []) if progress.get("collection") == args.collection else []
        print(f"resuming collection {args.collection}, completed={len(completed)}", flush=True)

    emb_files = sorted(args.embeddings_dir.glob("emb_*.npy"))
    completed_set = set(int(x) for x in completed)
    started = time.time()
    processed = 0
    for emb_path in emb_files:
        idx = int(emb_path.stem.split("_")[-1])
        if args.limit_shards and idx >= args.limit_shards:
            break
        if idx in completed_set:
            continue
        meta_path = args.embeddings_dir / f"meta_{idx:05d}.parquet"
        if not meta_path.exists():
            raise FileNotFoundError(meta_path)
        vectors = np.load(emb_path)
        meta = pd.read_parquet(meta_path)
        if len(meta) != len(vectors):
            raise ValueError(f"Row mismatch in shard {idx}")
        points = []
        for row, vector in zip(meta.itertuples(index=False), vectors):
            complaint_id = str(row.complaint_id)
            points.append(
                PointStruct(
                    id=str(uuid.uuid5(POINT_NAMESPACE, complaint_id)),
                    vector=vector.astype("float32").tolist(),
                    payload={
                        "complaint_id": complaint_id,
                        "product": str(row.product),
                        "issue": str(row.issue),
                        "date_received": str(row.date_received),
                        "snippet": str(row.snippet),
                    },
                )
            )
        # Qdrant's REST payload limit is 32 MiB.  With 384-d vectors, 2,048
        # points per request stays comfortably below that limit on Windows.
        for start in range(0, len(points), 2048):
            client.upsert(
                collection_name=args.collection,
                points=points[start : start + 2048],
                wait=True,
            )
        completed.append(idx)
        completed_set.add(idx)
        processed += len(points)
        write_json(
            progress_path,
            {
                "collection": args.collection,
                "completed_shards": sorted(completed),
                "points_upserted": int(client.count(args.collection, exact=True).count),
            },
        )
        print(
            f"[ok] shard {idx:05d}: {len(points)} points, processed={processed}, "
            f"elapsed={time.time() - started:.1f}s",
            flush=True,
        )
    info = client.get_collection(args.collection)
    count = client.count(args.collection, exact=True).count
    print(
        json.dumps(
            {
                "collection": args.collection,
                "points": int(count),
                "status": str(info.status),
                "completed_shards": len(completed),
            },
            ensure_ascii=False,
            indent=2,
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
