from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from complaint_triage.rag_core import run_rag_case  # noqa: E402


class FakeEmbedder:
    def encode_query(self, text: str):
        return [0.1, 0.2]


class FakeRetriever:
    def search(self, vector, k: int):
        return [
            {
                "id": "u1",
                "score": 0.88,
                "payload": {
                    "complaint_id": "123",
                    "product": "Checking or savings account",
                    "issue": "Managing an account",
                    "snippet": "A short historical excerpt.",
                },
            }
        ]


class FakeLLM:
    def chat_json(self, messages, **kwargs):
        return (
            {
                "suggested_issue": "Managing an account",
                "alternative_issues": ["Problems caused by my funds being low"],
                "confidence": "medium",
                "rationale": "Based on the provided case and complaint.",
                "evidence_case_ids": ["123", "not-provided"],
                "needs_human_review": False,
            },
            {"elapsed_seconds": 0.1, "model": "fake"},
        )


def test_invalid_evidence_is_flagged_and_human_review_forced() -> None:
    record = run_rag_case(
        narrative="A complaint about account access.",
        product="Checking or savings account",
        candidate_labels=["Managing an account", "Problems caused by my funds being low"],
        retriever=FakeRetriever(),
        embedder=FakeEmbedder(),
        llm=FakeLLM(),
        use_retrieval=True,
        k=1,
    )
    assert record["valid_json"] is True
    assert record["parsed"]["needs_human_review"] is True
    assert record["citation_ids_valid"] is False
    assert record["invalid_evidence_ids"] == ["not-provided"]


def test_no_retrieval_does_not_call_embedder() -> None:
    record = run_rag_case(
        narrative="A complaint about account access.",
        product="Checking or savings account",
        candidate_labels=["Managing an account"],
        retriever=None,
        embedder=None,
        llm=FakeLLM(),
        use_retrieval=False,
        k=5,
    )
    assert record["retrieved"] == []
    assert record["citation_ids_valid"] is False
