from __future__ import annotations

import html
import re
import unicodedata

_WHITESPACE_RE = re.compile(r"\s+")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?1[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)"
)
_SSN_RE = re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)")
_LONG_DIGITS_RE = re.compile(r"(?<!\d)\d{9,}(?!\d)")
_WORD_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?|\d+")


def normalize_whitespace(text: str | None) -> str:
    if text is None:
        return ""
    value = unicodedata.normalize("NFKC", str(text))
    value = value.replace("\ufeff", " ").replace("\x00", " ")
    return _WHITESPACE_RE.sub(" ", value).strip()


def clean_text_for_model(text: str | None) -> str:
    """Normalize without removing substantive complaint wording."""
    if text is None:
        return ""
    value = html.unescape(str(text))
    value = _HTML_TAG_RE.sub(" ", value)
    return normalize_whitespace(value)


def redact_for_display(text: str | None) -> str:
    """Defence-in-depth redaction for snippets shown in the UI/report.

    CFPB states that published narratives were scrubbed before release, but this
    extra pass makes accidental exposure of direct identifiers less likely.
    """
    value = clean_text_for_model(text)
    value = _EMAIL_RE.sub("[EMAIL]", value)
    value = _URL_RE.sub("[URL]", value)
    value = _SSN_RE.sub("[ID]", value)
    value = _PHONE_RE.sub("[PHONE]", value)
    value = _LONG_DIGITS_RE.sub("[NUMBER]", value)
    return value


def word_count(text: str | None) -> int:
    return len(_WORD_RE.findall(text or ""))


def truncate_words(text: str | None, max_words: int) -> str:
    words = (text or "").split()
    if len(words) <= max_words:
        return " ".join(words)
    return " ".join(words[:max_words]) + " …"


def truncate_chars(text: str | None, max_chars: int) -> str:
    value = text or ""
    if len(value) <= max_chars:
        return value
    return value[:max_chars].rstrip() + " …"
