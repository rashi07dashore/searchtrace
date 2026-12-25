"""The wire format: what the SDK records, stores and sends to the API."""

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, computed_field, model_validator

from searchtrace.urls import canonicalize_url, domain_of

SCHEMA_VERSION = 1

CaptureMode = Literal["metadata", "content"]
DataSource = Literal["live", "mock"]
ContentKind = Literal["text", "highlights"]
ExecutionStatus = Literal["success", "partial", "error"]


def utc_now() -> datetime:
    return datetime.now(UTC)


class Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def _recompute(cls, data: Any) -> Any:
        """Drop computed fields when loading a stored record, so they are derived again."""
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if k not in cls.model_computed_fields}
        return data


class ErrorInfo(Record):
    type: str
    message: str
    http_status: int | None = None


class Fingerprint(Record):
    """A hash of retrieved content.

    Two hashes are comparable only when ``kind`` and ``extraction`` match: highlights
    depend on the query, and text may have been cut at different lengths.
    """

    content_hash: str
    hash_algorithm: Literal["sha256"] = "sha256"
    content_length: int = Field(ge=0)
    kind: ContentKind
    extraction: str
    captured_at: AwareDatetime
    capture_mode: CaptureMode
    content: str | None = None


class _Page(Record):
    id: UUID = Field(default_factory=uuid4)
    original_url: str

    @computed_field
    @property
    def canonical_url(self) -> str:
        return canonicalize_url(self.original_url)

    @computed_field
    @property
    def domain(self) -> str:
        return domain_of(self.original_url)


class ResultRecord(_Page):
    title: str | None = None
    rank: int = Field(ge=1)
    published_at: str | None = None
    highlights: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    fingerprint: Fingerprint | None = None


class SnapshotRecord(Record):
    id: UUID = Field(default_factory=uuid4)
    captured_at: AwareDatetime
    request_fingerprint: str
    response_metadata: dict[str, Any] = Field(default_factory=dict)
    schema_version: int = SCHEMA_VERSION
    results: list[ResultRecord] = Field(default_factory=list)

    @computed_field
    @property
    def result_count(self) -> int:
        return len(self.results)


class FetchRecord(_Page):
    status: Literal["success", "error"]
    # Exa fetches URLs in batches, so every URL in a batch has the batch's duration.
    duration_ms: float = Field(ge=0)
    fingerprint: Fingerprint | None = None
    error: ErrorInfo | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class CitationRecord(_Page):
    metadata: dict[str, Any] = Field(default_factory=dict)


class AnswerRecord(Record):
    content_hash: str
    content_length: int = Field(ge=0)
    text: str | None = None


class SessionRecord(Record):
    id: UUID = Field(default_factory=uuid4)
    project: str = Field(min_length=1, max_length=200)
    task_name: str = Field(min_length=1, max_length=500)
    original_question: str | None = None
    created_at: AwareDatetime = Field(default_factory=utc_now)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ExecutionRecord(Record):
    """One search, with the fetches, citations and answer that followed it."""

    id: UUID = Field(default_factory=uuid4)
    session_id: UUID
    execution_name: str = Field(min_length=1, max_length=500)
    query: str
    provider: str = "exa"
    data_source: DataSource
    capture_mode: CaptureMode
    search_type: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    application_version: str | None = None
    started_at: AwareDatetime
    completed_at: AwareDatetime
    status: ExecutionStatus
    # Time taken by the search call alone.
    duration_ms: float = Field(ge=0)
    error: ErrorInfo | None = None
    snapshot: SnapshotRecord | None = None
    fetches: list[FetchRecord] = Field(default_factory=list)
    citations: list[CitationRecord] = Field(default_factory=list)
    answer: AnswerRecord | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
