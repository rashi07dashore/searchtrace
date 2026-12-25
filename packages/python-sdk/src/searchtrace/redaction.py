"""Keep credentials out of everything that is stored, sent or logged."""

import re
from collections.abc import Mapping
from typing import Any

REDACTED = "[redacted]"
_SECRET_NAME = re.compile(
    r"(api[-_]?key|authorization|secret|password|passwd|credential|cookie"
    r"|(access|auth|bearer|refresh|session|id)[-_]?token|^token$)",
    re.IGNORECASE,
)
_SECRET_TEXT = [
    re.compile(r"\bexa_sk_[A-Za-z0-9_-]+"),
    re.compile(r"\b(?:sk|pk|ghp|gho|github_pat|xox[abp])[-_][A-Za-z0-9_-]{16,}"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}"),
    re.compile(r"(?i)(?<=x-api-key)[\"']?\s*[:=]\s*[\"']?[^\s\"',}]+"),
]


def redact_text(text: str, secrets: tuple[str, ...] = ()) -> str:
    for secret in secrets:
        if len(secret) >= 6:
            text = text.replace(secret, REDACTED)
    for pattern in _SECRET_TEXT:
        text = pattern.sub(REDACTED, text)
    return text


def redact(value: Any, secrets: tuple[str, ...] = ()) -> Any:
    """Return a JSON-safe copy of ``value`` with credentials removed."""
    if isinstance(value, str):
        return redact_text(value, secrets)
    if value is None or isinstance(value, bool | int | float):
        return value
    if isinstance(value, Mapping):
        return {
            str(key): REDACTED if _SECRET_NAME.search(str(key)) else redact(item, secrets)
            for key, item in value.items()
        }
    if isinstance(value, list | tuple | set | frozenset):
        return [redact(item, secrets) for item in value]
    return redact_text(str(value), secrets)
