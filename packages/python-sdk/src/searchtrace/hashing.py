"""Deterministic hashes."""

import hashlib
import json
from typing import Any


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def request_fingerprint(query: str, parameters: dict[str, Any]) -> str:
    """Equal for two requests exactly when the query and effective parameters are equal."""
    return sha256_text(canonical_json({"query": query, "parameters": parameters}))
