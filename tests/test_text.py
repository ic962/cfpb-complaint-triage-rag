from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from complaint_triage.prompts import format_cases  # noqa: E402
from complaint_triage.text import clean_text_for_model, redact_for_display, truncate_chars, word_count  # noqa: E402


def test_clean_text_collapses_whitespace_and_html() -> None:
    text = "  Hello <b>world</b>\n\tthis  is  a test \ufeff "
    assert clean_text_for_model(text) == "Hello world this is a test"


def test_redaction_removes_contact_details() -> None:
    text = "Email me at a.person@example.com or call (555) 123-4567; account 1234567890."
    redacted = redact_for_display(text)
    assert "a.person@example.com" not in redacted
    assert "555" not in redacted
    assert "1234567890" not in redacted
    assert "[EMAIL]" in redacted
    assert "[PHONE]" in redacted


def test_truncation_and_word_count() -> None:
    assert word_count("one two three") == 3
    assert truncate_chars("abcdef", 4) == "abcd …"


def test_case_format_hides_raw_identifier_patterns() -> None:
    cases = [
        {
            "score": 0.9,
            "payload": {
                "complaint_id": "123",
                "product": "Checking or savings account",
                "issue": "Managing an account",
                "snippet": "Call me at test@example.com",
            },
        }
    ]
    text = format_cases(cases)
    assert "Complaint ID: 123" in text
    assert "test@example.com" not in text
    assert "[EMAIL]" in text
