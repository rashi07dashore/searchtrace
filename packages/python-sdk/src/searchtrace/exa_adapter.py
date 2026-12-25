"""Translate Exa SDK calls and responses into records.

Checked against exa-py 2.31.0. Responses are read by attribute, so an extra or missing
optional field never breaks capture.
"""

import re
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from searchtrace.hashing import canonical_json, request_fingerprint, sha256_text
from searchtrace.models import (
    CaptureMode,
    ContentKind,
    DataSource,
    ErrorInfo,
    FetchRecord,
    Fingerprint,
    ResultRecord,
    SnapshotRecord,
)
from searchtrace.redaction import redact, redact_text
from searchtrace.urls import canonicalize_url

# Call options that do not change what is searched, or that can identify a person.
_NOT_RECORDED = frozenset(
    {"timeout", "extra_headers", "extra_query", "stream", "betas", "user_identifier"}
)
# What exa-py and Exa use when these are omitted.
_SEARCH_DEFAULTS: dict[str, Any] = {"type": "auto", "num_results": 10}
_DEFAULT_TEXT = {"max_characters": 10_000}
_STATUS = re.compile(r"^Request failed with status code (\d{3})\b")
_MAX_ERROR_LENGTH = 500


def secrets_of(client: Any) -> tuple[str, ...]:
    """The client's API key, so it can be removed from anything recorded."""
    headers = getattr(client, "headers", None)
    key = headers.get("x-api-key") if isinstance(headers, Mapping) else None
    return (key,) if isinstance(key, str) else ()


def data_source_of(client: Any) -> DataSource:
    return "mock" if getattr(client, "searchtrace_data_source", "live") == "mock" else "live"


def search_parameters(options: Mapping[str, Any], secrets: tuple[str, ...]) -> dict[str, Any]:
    """The effective parameters, so that omitting a default equals passing it."""
    given = {k: v for k, v in options.items() if v is not None and k not in _NOT_RECORDED}
    if "contents" not in given:
        given["contents"] = {"text": _DEFAULT_TEXT}
    cleaned = redact({**_SEARCH_DEFAULTS, **given}, secrets)
    for name in ("include_domains", "exclude_domains"):
        if isinstance(cleaned.get(name), list):
            cleaned[name] = sorted(set(cleaned[name]))
    result: dict[str, Any] = cleaned
    return result


def fetch_options(options: Mapping[str, Any], secrets: tuple[str, ...]) -> dict[str, Any]:
    given = {k: v for k, v in options.items() if v is not None and k not in _NOT_RECORDED}
    if not {"text", "summary", "extras"} & given.keys():
        given["text"] = _DEFAULT_TEXT
    cleaned: dict[str, Any] = redact(given, secrets)
    return cleaned


def error_info(error: BaseException, secrets: tuple[str, ...]) -> ErrorInfo:
    message = str(error)
    match = _STATUS.match(message)
    return ErrorInfo(
        type=type(error).__name__,
        message=redact_text(message, secrets)[:_MAX_ERROR_LENGTH],
        http_status=int(match.group(1)) if match else None,
    )


def fingerprint(
    content: str, kind: ContentKind, extraction: Any, mode: CaptureMode, now: datetime
) -> Fingerprint:
    return Fingerprint(
        content_hash=sha256_text(content),
        content_length=len(content),
        kind=kind,
        extraction=canonical_json(extraction),
        captured_at=now,
        capture_mode=mode,
        content=content if mode == "content" else None,
    )


def _page_fingerprint(
    page: Any, contents: Mapping[str, Any], query: str | None, mode: CaptureMode, now: datetime
) -> Fingerprint | None:
    text = getattr(page, "text", None)
    if text:
        options = contents.get("text")
        return fingerprint(text, "text", {} if options is True else options, mode, now)
    highlights = getattr(page, "highlights", None)
    if highlights:
        options = contents.get("highlights")
        extraction: dict[str, Any] = {"options": {} if options is True else options, "query": query}
        return fingerprint("\n".join(highlights), "highlights", extraction, mode, now)
    return None


def snapshot(
    query: str,
    parameters: dict[str, Any],
    response: Any,
    mode: CaptureMode,
    now: datetime,
    secrets: tuple[str, ...],
) -> SnapshotRecord:
    contents = parameters.get("contents")
    contents = contents if isinstance(contents, Mapping) else {}
    results = []
    for rank, item in enumerate(getattr(response, "results", None) or [], start=1):
        results.append(
            ResultRecord(
                original_url=getattr(item, "url", None) or "",
                title=getattr(item, "title", None),
                rank=rank,
                published_at=getattr(item, "published_date", None),
                highlights=list(getattr(item, "highlights", None) or [])
                if mode == "content"
                else [],
                metadata=_present(item, "author", "score", "crawl_date", "snapshot_at"),
                fingerprint=_page_fingerprint(item, contents, query, mode, now),
            )
        )
    return SnapshotRecord(
        captured_at=now,
        request_fingerprint=request_fingerprint(query, parameters),
        response_metadata=redact(response_metadata(response), secrets),
        results=results,
    )


def response_metadata(response: Any) -> dict[str, Any]:
    metadata = _present(response, "request_id", "resolved_search_type", "search_time")
    cost = getattr(getattr(response, "cost_dollars", None), "total", None)
    if cost is not None:
        metadata["cost_dollars"] = cost
    warnings = getattr(response, "warnings", None)
    if warnings:
        metadata["warnings"] = [_present(item, "code", "path", "message") for item in warnings]
    return metadata


def _present(item: Any, *names: str) -> dict[str, Any]:
    found = {name: getattr(item, name, None) for name in names}
    return {name: value for name, value in found.items() if value is not None}


def requested_urls(urls: Any) -> list[str]:
    items: Sequence[Any] = [urls] if isinstance(urls, str) else list(urls)
    return [item if isinstance(item, str) else item.url for item in items]


def fetch_records(
    urls: list[str],
    options: dict[str, Any],
    response: Any,
    duration_ms: float,
    mode: CaptureMode,
    now: datetime,
) -> list[FetchRecord]:
    """One record per requested URL, including those Exa reported as failed."""
    pages = {canonicalize_url(p.url): p for p in getattr(response, "results", None) or []}
    statuses = {canonicalize_url(s.id): s for s in getattr(response, "statuses", None) or []}
    base = {"batch_size": len(urls)}
    if "snapshot_as_of" in options:
        base["snapshot_as_of"] = options["snapshot_as_of"]

    records = []
    for url in urls:
        key = canonicalize_url(url)
        page, status = pages.get(key), statuses.get(key)
        metadata = {**base, **(_present(status, "source") if status else {})}
        if page is not None:
            metadata |= _present(page, "snapshot_at", "published_date", "title")
        failed = page is None or getattr(status, "status", "success") == "error"
        records.append(
            FetchRecord(
                original_url=url,
                status="error" if failed else "success",
                duration_ms=duration_ms,
                fingerprint=None
                if failed
                else _page_fingerprint(page, options, options.get("query"), mode, now),
                error=_status_error(status) if failed else None,
                metadata=metadata,
            )
        )
    return records


def failed_fetches(
    urls: list[str], options: dict[str, Any], error: ErrorInfo, duration_ms: float
) -> list[FetchRecord]:
    metadata: dict[str, Any] = {"batch_size": len(urls)}
    if "snapshot_as_of" in options:
        metadata["snapshot_as_of"] = options["snapshot_as_of"]
    return [
        FetchRecord(
            original_url=url,
            status="error",
            duration_ms=duration_ms,
            error=error,
            metadata=metadata,
        )
        for url in urls
    ]


def _status_error(status: Any) -> ErrorInfo:
    detail = getattr(status, "error", None)
    tag = getattr(detail, "tag", None)
    if tag is None:
        return ErrorInfo(type="NOT_RETURNED", message="Exa returned no content for this URL.")
    return ErrorInfo(
        type=tag,
        message=f"Exa reported {tag} for this URL.",
        http_status=getattr(detail, "http_status_code", None),
    )
