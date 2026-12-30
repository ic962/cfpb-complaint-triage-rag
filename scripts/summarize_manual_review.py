"""Summarize the student's manual citation-support review sheet."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--sheet",
        type=Path,
        default=ROOT / "artifacts" / "eval" / "manual_review_sheet.csv",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "artifacts" / "metrics" / "manual_review_summary.json",
    )
    args = parser.parse_args()
    frame = pd.read_csv(args.sheet, keep_default_na=False)
    column = "manual_supports_suggestion"
    if column not in frame.columns:
        raise SystemExit(f"Missing review column: {column}")
    reviewed = frame[frame[column].astype(str).str.strip() != ""].copy()
    values = reviewed[column].astype(str).str.strip().str.lower()
    counts = values.value_counts().to_dict()
    n = len(reviewed)
    summary = {
        "total_rows": int(len(frame)),
        "reviewed_rows": int(n),
        "counts": {str(k): int(v) for k, v in counts.items()},
        "support_rate_yes_over_reviewed": (
            float(counts.get("yes", 0) / n) if n else None
        ),
        "unclear_count": int(counts.get("unclear", 0)),
        "no_count": int(counts.get("no", 0)),
        "note": "This file only summarizes values entered by the student; do not fill it automatically.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
