"""Summarize RAG and no-retrieval runs and build a small citation review sheet."""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def summarize(records: list[dict], mode: str) -> dict:
    n = len(records)
    if not n:
        return {"mode": mode, "n": 0}
    valid = [r for r in records if r.get("valid_json") and "parsed" in r]
    top1 = sum(
        1
        for r in valid
        if r["parsed"]["suggested_issue"] == r["true_issue"]
    )
    top3 = sum(
        1
        for r in valid
        if r["true_issue"]
        in [r["parsed"]["suggested_issue"], *r["parsed"]["alternative_issues"]]
    )
    answered = [r for r in valid if r["parsed"]["suggested_issue"] != "UNKNOWN"]
    answered_correct = sum(
        1 for r in answered if r["parsed"]["suggested_issue"] == r["true_issue"]
    )
    per_label = defaultdict(lambda: {"n": 0, "valid_answered": 0, "top1_correct": 0, "top3_correct": 0})
    for r in records:
        bucket = per_label[r["true_issue"]]
        bucket["n"] += 1
        if r in valid:
            suggested = r["parsed"]["suggested_issue"]
            if suggested != "UNKNOWN":
                bucket["valid_answered"] += 1
            if suggested == r["true_issue"]:
                bucket["top1_correct"] += 1; bucket["top3_correct"] += 1
            elif r["true_issue"] in r["parsed"]["alternative_issues"]:
                bucket["top3_correct"] += 1
    latencies = [
        r["meta"]["elapsed_seconds"]
        for r in records
        if r.get("meta") and r["meta"].get("elapsed_seconds") is not None
    ]
    result = {
        "mode": mode,
        "n": n,
        "json_valid_rate": sum(1 for r in records if r.get("valid_json")) / n,
        "answer_rate_non_unknown": len(answered) / n if n else 0.0,
        "top1_accuracy_overall": top1 / n if n else 0.0,
        "top1_accuracy_when_answered": answered_correct / len(answered) if answered else 0.0,
        "top3_hit_rate_overall": top3 / n if n else 0.0,
        "mean_latency_sec": statistics.mean(latencies) if latencies else None,
        "median_latency_sec": statistics.median(latencies) if latencies else None,
        "mean_eval_tokens": statistics.mean(
            [r["meta"].get("eval_count") or 0 for r in records if r.get("meta")]
        )
        if latencies
        else None,
        "invalid_suggested_issue_rate": sum(
            1
            for r in valid
            if r.get("parsed", {}).get("invalid_suggested_issue") is not None
        )
        / n
        if n
        else 0.0,
        "per_label": {},
    }
    for label, values in per_label.items():
        nn = values["n"]
        result["per_label"][label] = {
            **values,
            "top1_accuracy": values["top1_correct"] / nn if nn else 0.0,
            "top3_hit_rate": values["top3_correct"] / nn if nn else 0.0,
        }
    if mode == "rag":
        result["retrieval_nonempty_rate"] = sum(
            1 for r in records if r.get("retrieved")
        ) / n
        result["retrieval_same_issue_at_k"] = sum(
            1
            for r in records
            if any(x.get("issue") == r["true_issue"] for x in r.get("retrieved", []))
        ) / n
        cited_records = [r for r in records if r.get("parsed", {}).get("evidence_case_ids")]
        result["citation_present_rate"] = len(cited_records) / n if n else 0.0
        cited_total = sum(
            len(r.get("parsed", {}).get("evidence_case_ids", [])) for r in records
        )
        cited_same_label = 0
        for r in records:
            cited_ids = set(r.get("parsed", {}).get("evidence_case_ids", []))
            for item in r.get("retrieved", []):
                if str(item.get("complaint_id")) in cited_ids and item.get("issue") == r["true_issue"]:
                    cited_same_label += 1
        result["citation_valid_id_rate"] = sum(
            1 for r in records if r.get("citation_ids_valid", False)
        ) / n
        result["citation_same_label_share"] = (
            cited_same_label / cited_total if cited_total else 0.0
        )
        cited_same_suggestion = 0
        for r in records:
            cited_ids = set(r.get("parsed", {}).get("evidence_case_ids", []))
            suggestion = r.get("parsed", {}).get("suggested_issue")
            for item in r.get("retrieved", []):
                if str(item.get("complaint_id")) in cited_ids and item.get("issue") == suggestion:
                    cited_same_suggestion += 1
        result["citation_matches_suggestion_share"] = (
            cited_same_suggestion / cited_total if cited_total else 0.0
        )
        result["mean_cited_ids"] = cited_total / n if n else 0.0
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rag", type=Path, default=ROOT / "artifacts" / "eval" / "rag_results.jsonl")
    parser.add_argument("--no-rag", type=Path, default=ROOT / "artifacts" / "eval" / "no_rag_results.jsonl")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts" / "metrics" / "rag_metrics.json")
    parser.add_argument("--review-sheet", type=Path, default=ROOT / "artifacts" / "eval" / "manual_review_sheet.csv")
    parser.add_argument("--review-limit", type=int, default=40)
    args = parser.parse_args()
    rag = load_jsonl(args.rag)
    no_rag = load_jsonl(args.no_rag)
    out = {"rag": summarize(rag, "rag"), "no_rag": summarize(no_rag, "no_rag")}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2)[:6000])

    rows = []
    for r in rag[: args.review_limit]:
        parsed = r.get("parsed", {})
        cited_ids = set(parsed.get("evidence_case_ids", []))
        evidence = [x for x in r.get("retrieved", []) if str(x.get("complaint_id")) in cited_ids]
        rows.append(
            {
                "complaint_id": r.get("complaint_id"),
                "true_issue": r.get("true_issue"),
                "suggested_issue": parsed.get("suggested_issue"),
                "confidence": parsed.get("confidence"),
                "rationale": parsed.get("rationale"),
                "evidence_case_ids": ";".join(parsed.get("evidence_case_ids", [])),
                "evidence_issue_labels": ";".join(str(x.get("issue")) for x in evidence),
                "evidence_snippets": " || ".join(str(x.get("snippet")) for x in evidence),
                "cited_ids_all_from_retrieval": r.get("citation_ids_valid"),
                "manual_supports_suggestion": "",
                "manual_notes": "",
            }
        )
    pd.DataFrame(rows).to_csv(args.review_sheet, index=False)
    print(f"review sheet: {args.review_sheet} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
