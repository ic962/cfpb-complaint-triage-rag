"""Build a fixed, label-stratified test sample for LLM/RAG evaluation."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from complaint_triage.io_utils import read_json  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--test-path",
        type=Path,
        default=ROOT / "data" / "processed" / "narratives" / "test.parquet",
    )
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts" / "eval" / "rag_sample.parquet")
    parser.add_argument("--per-label", type=int, default=8)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()
    label_map = read_json(ROOT / "artifacts" / "metrics" / "label_mapping.json")
    labels = label_map["labels"]
    files = sorted(args.test_path.glob("*.parquet"))
    frame = pd.concat(
        [pd.read_parquet(f, columns=["complaint_id", "narrative", "product", "issue", "label", "date_received"]) for f in files],
        ignore_index=True,
    )
    frame = frame.loc[frame["label"].isin(labels)].copy()
    parts = []
    for label in labels:
        part = frame.loc[frame["label"] == label]
        n = min(args.per_label, len(part))
        if n == 0:
            continue
        parts.append(part.sample(n=n, random_state=args.seed + labels.index(label)))
    sample = pd.concat(parts, ignore_index=True).sample(frac=1, random_state=args.seed).reset_index(drop=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    sample.to_parquet(args.output, index=False)
    # The sample contains narratives; only a de-identified manifest is committed.
    manifest = {
        "rows": int(len(sample)),
        "per_label": args.per_label,
        "seed": args.seed,
        "label_counts": sample["label"].value_counts().to_dict(),
        "output": str(args.output.relative_to(ROOT)),
        "note": "Narrative text stays in ignored artifacts/eval; do not commit.",
    }
    (args.output.parent / "rag_sample_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
