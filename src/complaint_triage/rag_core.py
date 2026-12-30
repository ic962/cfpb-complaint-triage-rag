from __future__ import annotations

from typing import Any

from .ollama_client import OllamaError
from .prompts import build_messages

CONFIDENCE_VALUES = {"high", "medium", "low"}


def run_rag_case(
    narrative: str,
    product: str,
    candidate_labels: list[str],
    retriever: Any,
    embedder: Any,
    llm: Any,
    use_retrieval: bool = True,
    k: int = 5,
) -> dict[str, Any]:
    cases: list[dict] = []
    query_vector = None
    if use_retrieval:
        query_vector = embedder.encode_query(narrative)
        cases = retriever.search(query_vector, k=k)
    messages = build_messages(
        narrative=narrative,
        product=product,
        candidate_labels=candidate_labels,
        cases=cases,
    )
    retrieval_ids = {
        str(case.get("payload", case).get("complaint_id")) for case in cases
    }
    record: dict[str, Any] = {
        "mode": "rag" if use_retrieval else "no_rag",
        "retrieved": [
            {
                "complaint_id": str(case.get("payload", case).get("complaint_id")),
                "issue": case.get("payload", case).get("issue"),
                "product": case.get("payload", case).get("product"),
                "date_received": case.get("payload", case).get("date_received"),
                "score": float(case.get("score", 0.0)),
                "snippet": case.get("payload", case).get("snippet"),
            }
            for case in cases
        ],
        "retrieval_same_issue_at_k": None,
        "valid_json": False,
        "raw_content": None,
        "error": None,
        "meta": None,
    }
    try:
        parsed, meta = llm.chat_json(
            messages,
            temperature=0.1,
            num_ctx=4096,
            num_predict=320,
        )
    except (OllamaError, Exception) as exc:  # noqa: BLE001
        record["error"] = str(exc)
        record["meta"] = getattr(exc, "meta", None)
        return record
    record["valid_json"] = True
    record["meta"] = meta
    if not isinstance(parsed, dict):
        record["valid_json"] = False
        record["error"] = "Parsed JSON is not an object"
        return record
    suggested = str(parsed.get("suggested_issue", "UNKNOWN")).strip()
    if suggested not in candidate_labels and suggested != "UNKNOWN":
        parsed["_invalid_suggested_issue"] = suggested
        suggested = "UNKNOWN"
    alternatives = parsed.get("alternative_issues", [])
    if not isinstance(alternatives, list):
        alternatives = []
    alternatives = [str(x) for x in alternatives if str(x) in candidate_labels][:2]
    evidence = parsed.get("evidence_case_ids", [])
    if not isinstance(evidence, list):
        evidence = []
    evidence = [str(x) for x in evidence]
    invalid_evidence = sorted(set(evidence) - retrieval_ids)
    confidence = str(parsed.get("confidence", "low")).lower()
    if confidence not in CONFIDENCE_VALUES:
        confidence = "low"
    record["parsed"] = {
        "suggested_issue": suggested,
        "alternative_issues": alternatives,
        "confidence": confidence,
        "rationale": str(parsed.get("rationale", "")),
        "evidence_case_ids": evidence,
        "needs_human_review": True,
        "invalid_suggested_issue": parsed.get("_invalid_suggested_issue"),
    }
    record["citation_ids_valid"] = len(invalid_evidence) == 0
    record["invalid_evidence_ids"] = invalid_evidence
    return record
