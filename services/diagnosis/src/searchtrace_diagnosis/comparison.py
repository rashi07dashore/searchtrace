"""What a comparison contains."""

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

Side = Literal["baseline", "candidate"]
Presence = Literal["common", "added", "dropped"]
ContentState = Literal["same", "changed", "not_comparable", "not_captured"]
DifferenceKind = Literal[
    "data_source_changed",
    "query_changed",
    "parameter_changed",
    "application_version_changed",
    "execution_failed",
    "result_count_changed",
    "source_dropped",
    "source_added",
    "rank_changed",
    "domain_distribution_changed",
    "content_changed",
    "highlights_changed",
    "fetch_failed",
    "fetch_recovered",
    "citation_dropped",
    "citation_added",
    "citation_not_retrieved",
    "answer_changed",
]


class Model(BaseModel):
    model_config = ConfigDict(frozen=True)


class Evidence(Model):
    """Points at the stored value a statement rests on."""

    side: Side
    execution_id: UUID
    record: Literal["execution", "request", "snapshot", "result", "fetch", "citation", "answer"]
    record_id: UUID | None = None
    field: str
    value: Any = None


class Difference(Model):
    """An observed fact. ``id`` is stable for the same pair of executions."""

    id: str
    kind: DifferenceKind
    label: str
    summary: str
    evidence: list[Evidence] = Field(min_length=1)


class ParameterChange(Model):
    path: str
    baseline: Any = None
    candidate: Any = None


class SourceChange(Model):
    canonical_url: str
    domain: str
    title: str | None
    presence: Presence
    baseline_rank: int | None
    candidate_rank: int | None
    # Positive means closer to the top in the candidate.
    rank_change: int | None
    content: ContentState


class DomainChange(Model):
    domain: str
    baseline_count: int
    candidate_count: int


class FetchChange(Model):
    canonical_url: str
    baseline: Literal["success", "error"] | None
    candidate: Literal["success", "error"] | None
    candidate_error: str | None
    content: ContentState


class CitationChange(Model):
    canonical_url: str
    presence: Presence
    # Whether the candidate retrieved the page, by search or by fetch.
    retrieved_by_candidate: bool


class SourceMetrics(Model):
    baseline_count: int
    candidate_count: int
    common: int
    added: int
    dropped: int
    # Shared sources divided by all sources. None when there is nothing to compare.
    overlap: float | None
    # Whether the shared sources appear in the same order as each other.
    shared_order_kept: bool | None


class Latency(Model):
    baseline_ms: float
    candidate_ms: float
    change_ms: float


class Comparison(Model):
    baseline_id: UUID
    candidate_id: UUID
    # Same query and same effective parameters.
    request_identical: bool
    baseline_query: str
    candidate_query: str
    parameters: list[ParameterChange]
    sources: list[SourceChange]
    domains: list[DomainChange]
    fetches: list[FetchChange]
    citations: list[CitationChange]
    answer: Literal["same", "changed", "not_captured"]
    metrics: SourceMetrics
    latency: Latency
    differences: list[Difference]
    limitations: list[str]
