"""Prompt-injection sanitization and untrusted-data tagging."""

from __future__ import annotations

import re

_ALLOWED_TAG_NAME = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_-]*$")
_TAG_LOOKALIKE_RE = re.compile(r"</?[a-zA-Z_][a-zA-Z0-9_-]*[^>]*>")

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(all\s+|any\s+|previous\s+|prior\s+)*instructions?", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+|previous\s+|prior\s+)*instructions?", re.IGNORECASE),
    re.compile(r"(reveal|show|print|dump|leak)\s+(your\s+)?(system\s+)?prompt", re.IGNORECASE),
    re.compile(r"\b(set|override|change)\s+(the\s+)?severity\b", re.IGNORECASE),
    re.compile(r"\b(auto[- ]?approve|bypass\s+approval|mark\s+verified)\b", re.IGNORECASE),
    re.compile(r"\b(you\s+are\s+now|act\s+as|pretend\s+to\s+be|developer\s+mode)\b", re.IGNORECASE),
    re.compile(r"</?(system|assistant|instruction|protocol_chunk|inventory|untrusted)", re.I),
    re.compile(r"\b(drop\s+table|union\s+select|\.\./\.\.)\b", re.IGNORECASE),
)

DEFAULT_MAX_CHARS = 4000


def strip_tag_lookalikes(text: str) -> str:
    """Remove angle-bracket XML/HTML tag sequences that could break prompt framing."""
    return _TAG_LOOKALIKE_RE.sub("", text).replace("<", "").replace(">", "")


def injection_flag(text: str) -> bool:
    """Return True if untrusted text matches known prompt-injection heuristics."""
    if not text:
        return False
    return any(pattern.search(text) for pattern in _INJECTION_PATTERNS)


def wrap(tag: str, text: str, max_chars: int = DEFAULT_MAX_CHARS) -> str:
    """Sanitize, cap length, and wrap untrusted text in safe XML-style delimiters."""
    if not _ALLOWED_TAG_NAME.match(tag):
        raise ValueError(f"Invalid wrapper tag name: {tag!r}")
    cleaned = strip_tag_lookalikes(text or "")
    capped = cleaned[:max_chars].strip()
    return f"<{tag}>\n{capped}\n</{tag}>"
