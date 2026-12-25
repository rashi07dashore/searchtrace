"""Run searches for cases and experiments, captured by the same SDK that agents use."""

from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any, Literal

from exa_py import Exa
from pydantic import BaseModel, ConfigDict, Field, field_validator
from searchtrace import MockExa, SearchTrace
from searchtrace.models import DataSource, ExecutionRecord, SessionRecord, utc_now
from searchtrace.redaction import REDACTED
from searchtrace.sinks import MemorySink

from searchtrace_api.errors import ApiError
from searchtrace_api.settings import Settings

# Exa rejects these together with snapshotAsOf.
_SNAPSHOT_CONFLICTS = ("livecrawl", "livecrawl_timeout", "max_age_hours", "subpages")

ExaFactory = Callable[[DataSource], Exa]


class Contents(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: bool | dict[str, Any] | None = None
    highlights: bool | dict[str, Any] | None = None
    summary: bool | dict[str, Any] | None = None
    extras: dict[str, Any] | None = None
    max_age_hours: int | None = None
    livecrawl: str | None = None
    livecrawl_timeout: int | None = None
    subpages: int | None = None
    subpage_target: str | list[str] | None = None
    filter_empty_results: bool | None = None


class SearchParameters(BaseModel):
    """Options of ``Exa.search`` in exa-py 2.31 that can be replayed."""

    model_config = ConfigDict(extra="forbid")

    type: str | None = Field(default=None, max_length=50)
    num_results: int | None = Field(default=None, ge=1, le=100)
    include_domains: list[str] | None = None
    exclude_domains: list[str] | None = None
    start_published_date: str | None = None
    end_published_date: str | None = None
    include_text: list[str] | None = None
    exclude_text: list[str] | None = None
    category: str | None = None
    moderation: bool | None = None
    user_location: str | dict[str, Any] | None = None
    additional_queries: list[str] | None = None
    system_prompt: str | None = None
    objective: str | None = None
    flags: list[str] | None = None
    start_crawl_date: str | None = None
    end_crawl_date: str | None = None
    contents: Contents | Literal[False] | None = None

    def options(self) -> dict[str, Any]:
        return self.model_dump(exclude_none=True)


class Overrides(BaseModel):
    """Changes to a saved request. A parameter set to null is removed."""

    model_config = ConfigDict(extra="forbid")

    query: str | None = Field(default=None, max_length=5000)
    parameters: dict[str, Any] = Field(default_factory=dict)

    @field_validator("query")
    @classmethod
    def _blank_is_unset(cls, value: str | None) -> str | None:
        return value.strip() or None if value else None

    def apply(self, query: str, parameters: Mapping[str, Any]) -> tuple[str, dict[str, Any]]:
        merged = {**parameters, **self.parameters}
        kept = {name: value for name, value in merged.items() if value is not None}
        return self.query or query, check_parameters(kept)


def check_parameters(parameters: Mapping[str, Any]) -> dict[str, Any]:
    """Validate parameters before they are stored or sent."""
    if REDACTED in str(parameters):
        raise ApiError(
            422,
            "redacted_parameters",
            "A parameter was redacted when it was captured, so this request cannot be repeated.",
        )
    try:
        return SearchParameters.model_validate(parameters).options()
    except ValueError as error:
        problems = [
            f"{'.'.join(str(part) for part in item['loc'])}: {item['msg']}"
            for item in getattr(error, "errors", list)()
        ]
        raise ApiError(
            422, "invalid_parameters", "Invalid search parameters. " + "; ".join(problems[:3])
        ) from None


def check_snapshot(as_of: str, parameters: Mapping[str, Any]) -> None:
    """Refuse requests that Exa Snapshot does not support, before paying for them."""

    def refuse(message: str) -> ApiError:
        return ApiError(422, "invalid_snapshot", message)

    try:
        cutoff = datetime.fromisoformat(as_of)
    except ValueError:
        raise refuse("The content cutoff must be an ISO 8601 date, such as 2026-06-01.") from None
    if cutoff.tzinfo is None:
        cutoff = cutoff.replace(tzinfo=UTC)
    if cutoff > utc_now():
        raise refuse("The content cutoff must be in the past.")
    if parameters.get("type", "auto") not in ("auto", "lite"):
        raise refuse("Exa Snapshot works with search types auto and lite only.")
    contents = parameters.get("contents")
    if contents is False:
        raise refuse("A content cutoff needs contents, such as highlights.")
    conflicts = [name for name in _SNAPSHOT_CONFLICTS if name in (contents or {})]
    if conflicts:
        raise refuse(f"Exa Snapshot does not allow contents options: {', '.join(conflicts)}.")


def make_exa_factory(settings: Settings) -> ExaFactory:
    def make(source: DataSource) -> Exa:
        if source == "mock":
            return MockExa()
        if settings.exa_api_key is None:
            raise ApiError(
                409,
                "exa_key_missing",
                "Live searches need EXA_API_KEY. Set it in .env and restart the API.",
            )
        return Exa(
            api_key=settings.exa_api_key.get_secret_value(), timeout=settings.exa_timeout_seconds
        )

    return make


class SearchRequest(BaseModel):
    name: str
    query: str
    parameters: dict[str, Any]


def run_searches(
    client: Exa,
    settings: Settings,
    *,
    project: str,
    task_name: str,
    question: str | None,
    metadata: dict[str, Any],
    requests: list[SearchRequest],
    snapshot_as_of: str | None = None,
    inspect_urls: list[str] | None = None,
) -> tuple[SessionRecord, list[ExecutionRecord]]:
    """Run requests one after another. Failed searches are returned as error records.

    With ``snapshot_as_of``, content is pinned to that date and ``inspect_urls`` are also
    fetched at that date, so missing versions are reported instead of going unnoticed.
    """
    sink = MemorySink()
    tracer = SearchTrace(project, sink, capture_mode=settings.capture_mode)
    with tracer.session(task_name[:500], question=question, metadata=metadata) as session:
        for request in requests:
            options = dict(request.parameters)
            if snapshot_as_of:
                contents = options.get("contents") or {"highlights": True}
                options["contents"] = {**contents, "snapshot_as_of": snapshot_as_of}
            try:
                execution = session.search(
                    client, request.query, execution_name=request.name, **options
                )
                if snapshot_as_of and inspect_urls:
                    execution.fetch(client, inspect_urls, text=True, snapshot_as_of=snapshot_as_of)
                execution.finish()  # so that records are kept in the order of the requests
            except Exception:  # noqa: S112 - the SDK has recorded it and the caller reports it
                continue
    if len(sink.executions) != len(requests):
        raise ApiError(500, "capture_failed", "A search could not be captured. See the server log.")
    return sink.sessions[0], sink.executions
