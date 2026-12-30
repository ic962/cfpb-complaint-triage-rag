"""Extract only rows with published narratives from the CFPB FOIA archives.

Each official archive ZIP contains a full CSV for its period, including rows
whose narrative is empty.  Keeping all rows would duplicate the live structured
snapshot, so this loader writes one compressed Parquet file per archive with
only rows that actually contain a consumer narrative.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from complaint_triage.text import clean_text_for_model  # noqa: E402

RAW_COLUMNS = [
    "Date received",
    "Product",
    "Sub-product",
    "Issue",
    "Sub-issue",
    "Consumer complaint narrative",
    "Company",
    "State",
    "Tags",
    "Submitted via",
    "Date sent to company",
    "Company response to consumer",
    "Timely response?",
    "Complaint ID",
]
RENAMES = {
    "Date received": "date_received",
    "Product": "product",
    "Sub-product": "sub_product",
    "Issue": "issue",
    "Sub-issue": "sub_issue",
    "Consumer complaint narrative": "narrative",
    "Company": "company",
    "State": "state",
    "Tags": "tags",
    "Submitted via": "submitted_via",
    "Date sent to company": "date_sent",
    "Company response to consumer": "company_response",
    "Timely response?": "timely_response",
    "Complaint ID": "complaint_id",
}


def extract_one(zip_path: Path, output_dir: Path) -> dict:
    out_path = output_dir / (zip_path.stem + ".parquet")
    if out_path.exists() and out_path.stat().st_size > 0:
        return {
            "archive": zip_path.name,
            "parquet": str(out_path.relative_to(ROOT)),
            "status": "existing",
        }

    total_rows = 0
    kept_parts: list[pd.DataFrame] = []
    with zipfile.ZipFile(zip_path) as zf:
        members = [i for i in zf.infolist() if i.filename.lower().endswith(".csv")]
        if len(members) != 1:
            raise ValueError(f"Expected one CSV per archive: {zip_path.name}")
        member = members[0]
        with zf.open(member) as handle:
            reader = pd.read_csv(
                handle,
                dtype=str,
                keep_default_na=False,
                usecols=RAW_COLUMNS,
                chunksize=150_000,
                encoding="utf-8-sig",
            )
            for chunk in reader:
                total_rows += len(chunk)
                mask = chunk["Consumer complaint narrative"].str.strip().ne("")
                part = chunk.loc[mask].copy()
                if part.empty:
                    continue
                part["narrative"] = part["Consumer complaint narrative"].map(
                    clean_text_for_model
                )
                part = part.loc[part["narrative"].str.len().gt(0)].copy()
                if part.empty:
                    continue
                part = part.drop(columns=["Consumer complaint narrative"], errors="ignore")
                part = part.rename(columns=RENAMES)
                part["source_archive"] = zip_path.name
                kept_parts.append(part)

    if not kept_parts:
        raise ValueError(f"No narratives found in {zip_path.name}")
    frame = pd.concat(kept_parts, ignore_index=True)
    frame["word_count"] = frame["narrative"].str.split().str.len().astype("int32")
    output_dir.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(out_path, index=False, compression="zstd")
    result = {
        "archive": zip_path.name,
        "parquet": str(out_path.relative_to(ROOT)),
        "status": "created",
        "csv_rows_in_archive": int(total_rows),
        "narrative_rows": int(len(frame)),
        "parquet_bytes": int(out_path.stat().st_size),
    }
    print(
        f"[ok] {zip_path.name}: {total_rows:,} CSV rows, {len(frame):,} narratives",
        flush=True,
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--archives-dir", type=Path, default=ROOT / "data" / "raw" / "narratives"
    )
    parser.add_argument(
        "--output-dir", type=Path, default=ROOT / "data" / "interim" / "narratives"
    )
    parser.add_argument("--worker-index", type=int, default=0)
    parser.add_argument("--worker-count", type=int, default=1)
    args = parser.parse_args()
    if args.worker_count < 1 or not (0 <= args.worker_index < args.worker_count):
        raise SystemExit("worker-index must be in [0, worker-count)")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    zips = sorted(args.archives_dir.glob("CCDB_Export_*.zip"))
    zips = [path for i, path in enumerate(zips) if i % args.worker_count == args.worker_index]
    if not zips:
        raise SystemExit(f"No archives found under {args.archives_dir}")
    records = [extract_one(path, args.output_dir) for path in zips]
    manifest = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "archives_dir": str(args.archives_dir.relative_to(ROOT)),
        "output_dir": str(args.output_dir.relative_to(ROOT)),
        "archives": records,
    }
    suffix = "" if args.worker_count == 1 else f"_worker{args.worker_index}"
    manifest_dir = ROOT / "artifacts" / "metrics"
    manifest_dir.mkdir(parents=True, exist_ok=True)
    (manifest_dir / f"extraction_manifest{suffix}.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"wrote {len(records)} extracts to {args.output_dir}")


if __name__ == "__main__":
    main()
