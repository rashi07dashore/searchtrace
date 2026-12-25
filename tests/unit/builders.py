"""Build execution records by hand."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from searchtrace.exa_adapter import fingerprint
from searchtrace.hashing import request_fingerprint, sha256_text
from searchtrace.models import (
    AnswerRecord,
    CitationRecord,
    ErrorInfo,
    ExecutionRecord,
    FetchRecord,
    ResultRecord,
    SnapshotRecord,
)

NOW = datetime(2026, 6, 1, tzinfo=UTC)
SESSION = UUID(int=1)
A, B, C, D = (f"https://{name}.example/page" for name in "abcd")


def text(content, extraction="{}", kind="text"):
    return fingerprint(content, kind, extraction, "metadata", NOW)


def page(url, content=None):
    return url, text(content) if isinstance(content, str) else content


def fetched(url, content=None, error=None):
    return FetchRecord(
        original_url=url,
        status="error" if error else "success",
        duration_ms=1,
        fingerprint=text(content) if content else None,
        error=ErrorInfo(type=error, message="m") if error else None,
    )


def run(*pages, query="q", error=None, cited=None, answer=None, fetches=(), **fields):
    """``pages`` are URLs or ``page(url, content)``, in ranked order."""
    parameters = fields.pop("parameters", {"type": "auto", "num_results": 10})
    rows = [page(item) if isinstance(item, str) else item for item in pages]
    snapshot = SnapshotRecord(
        captured_at=NOW,
        request_fingerprint=request_fingerprint(query, parameters),
        results=[
            ResultRecord(original_url=url, rank=rank, fingerprint=content)
            for rank, (url, content) in enumerate(rows, start=1)
        ],
    )
    if cited is not None and answer is None:
        answer = "answer"
    return ExecutionRecord(
        **{
            "id": uuid4(),
            "session_id": SESSION,
            "execution_name": "search 1",
            "query": query,
            "data_source": "mock",
            "capture_mode": "metadata",
            "search_type": parameters.get("type", "unknown"),
            "parameters": parameters,
            "started_at": NOW,
            "completed_at": NOW,
            "status": "error" if error else "success",
            "duration_ms": 100,
            "error": ErrorInfo(type=error, message="m", http_status=429) if error else None,
            "snapshot": None if error else snapshot,
            "fetches": list(fetches),
            "citations": [CitationRecord(original_url=url) for url in cited or ()],
            "answer": AnswerRecord(content_hash=sha256_text(answer), content_length=len(answer))
            if answer
            else None,
            **fields,
        }
    )
