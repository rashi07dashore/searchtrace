"""Capture searches without changing how Exa behaves."""

import contextlib
import functools
import inspect
import logging
import os
import threading
import time
import warnings
from collections.abc import Callable, Iterable, Mapping
from datetime import datetime
from pathlib import Path
from types import TracebackType
from typing import Any, Literal, Self, cast
from uuid import UUID, uuid4

import httpx

from searchtrace import exa_adapter as adapter
from searchtrace.hashing import request_fingerprint, sha256_text
from searchtrace.models import (
    AnswerRecord,
    CaptureMode,
    CitationRecord,
    DataSource,
    ErrorInfo,
    ExecutionRecord,
    FetchRecord,
    ResultRecord,
    SessionRecord,
    SnapshotRecord,
    utc_now,
)
from searchtrace.redaction import redact, redact_text
from searchtrace.sinks import (
    DEFAULT_API_URL,
    DEFAULT_DIRECTORY,
    ApiClient,
    ApiSink,
    LocalStore,
    Sink,
)
from searchtrace.urls import canonicalize_url

logger = logging.getLogger("searchtrace")


class SearchTrace:
    """Entry point. Use ``local`` or ``connect``, or pass your own sink."""

    def __init__(
        self,
        project: str,
        sink: Sink,
        *,
        capture_mode: CaptureMode | None = None,
        application_version: str | None = None,
    ) -> None:
        mode = capture_mode or os.environ.get("SEARCHTRACE_CAPTURE_MODE") or "metadata"
        if mode not in ("metadata", "content"):
            raise ValueError("capture mode must be 'metadata' or 'content'")
        self.project = project
        self.sink = sink
        self.capture_mode = cast(CaptureMode, mode)
        self.application_version = application_version

    @classmethod
    def local(
        cls,
        project: str,
        *,
        directory: str | Path = DEFAULT_DIRECTORY,
        capture_mode: CaptureMode | None = None,
        application_version: str | None = None,
    ) -> Self:
        """Write one JSON file per execution under ``directory``. Needs no server."""
        return cls(
            project,
            LocalStore(directory),
            capture_mode=capture_mode,
            application_version=application_version,
        )

    @classmethod
    def connect(
        cls,
        project: str,
        *,
        url: str | None = None,
        directory: str | Path = DEFAULT_DIRECTORY,
        capture_mode: CaptureMode | None = None,
        application_version: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> Self:
        """Send executions to a running SearchTrace API, falling back to local files.

        ``url`` defaults to SEARCHTRACE_API_URL, or http://127.0.0.1:8000.
        """
        url = url or os.environ.get("SEARCHTRACE_API_URL") or DEFAULT_API_URL
        return cls(
            project,
            ApiSink(ApiClient(url, transport), LocalStore(directory)),
            capture_mode=capture_mode,
            application_version=application_version,
        )

    def session(
        self,
        task_name: str,
        *,
        question: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "Session":
        return Session(
            self,
            SessionRecord(
                project=self.project,
                task_name=redact_text(task_name),
                original_question=redact_text(question) if question else None,
                metadata=redact(metadata or {}),
            ),
        )

    def flush(self, timeout: float | None = None) -> bool:
        """Wait until records are stored. False if any could not be stored or sent."""
        return self.sink.flush(timeout)

    def shutdown(self) -> None:
        """Flush, then release files, connections and threads."""
        self.sink.flush(30)
        self.sink.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.shutdown()


class Session:
    """One task the agent is working on. Use it as a context manager."""

    def __init__(self, tracer: SearchTrace, record: SessionRecord) -> None:
        self._tracer = tracer
        self.record = record
        self.executions: list[Execution] = []
        self.closed = False
        self._lock = threading.Lock()
        with _never_break_the_agent():
            tracer.sink.write_session(record)

    @property
    def id(self) -> UUID:
        return self.record.id

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close(session_error=exc_type.__name__ if exc_type else None)

    def close(self, *, session_error: str | None = None) -> None:
        """Store every execution that has not been finished yet."""
        self.closed = True
        for execution in list(self.executions):
            if not execution.finished:
                if session_error:
                    execution.metadata["session_error"] = session_error
                execution.finish()

    def search(
        self,
        client: Any,
        query: str,
        *,
        execution_name: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        **options: Any,
    ) -> "Execution":
        """Run ``client.search(query, **options)`` and capture it.

        ``Execution.response`` is exactly what Exa returned. If Exa raises, the failure
        is stored and the same exception is raised.
        """
        call = self._begin(client, query, options, execution_name, metadata)
        try:
            response = client.search(query, **options)
        except BaseException as error:
            call.fail(error)
            raise
        return call.succeed(response)

    async def asearch(
        self,
        client: Any,
        query: str,
        *,
        execution_name: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        **options: Any,
    ) -> "Execution":
        """``search`` for ``AsyncExa``."""
        call = self._begin(client, query, options, execution_name, metadata)
        try:
            response = await client.search(query, **options)
        except BaseException as error:
            call.fail(error)
            raise
        return call.succeed(response)

    def _begin(
        self,
        client: Any,
        query: str,
        options: Mapping[str, Any],
        name: str | None,
        metadata: Mapping[str, Any] | None,
    ) -> "_SearchCall":
        if self.closed:
            raise RuntimeError("this SearchTrace session is closed")
        if options.get("stream"):
            raise ValueError("SearchTrace cannot capture streamed searches")
        return _SearchCall(self, client, query, options, name, metadata)

    def record_search(
        self,
        query: str,
        results: Iterable[Mapping[str, Any] | str],
        *,
        parameters: Mapping[str, Any] | None = None,
        provider: str = "exa",
        data_source: DataSource = "live",
        duration_ms: float = 0.0,
        started_at: datetime | None = None,
        execution_name: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "Execution":
        """Record a search you ran yourself.

        ``results`` are URLs, or mappings with ``url`` and optionally ``title``,
        ``published_date`` and ``text``, in ranked order.
        """
        if self.closed:
            raise RuntimeError("this SearchTrace session is closed")
        now = utc_now()
        mode = self._tracer.capture_mode
        cleaned: dict[str, Any] = redact(parameters or {})
        rows = []
        for rank, item in enumerate(results, start=1):
            page: Mapping[str, Any] = {"url": item} if isinstance(item, str) else item
            text = page.get("text")
            rows.append(
                ResultRecord(
                    original_url=page["url"],
                    title=page.get("title"),
                    rank=rank,
                    published_at=page.get("published_date"),
                    fingerprint=adapter.fingerprint(text, "text", "manual", mode, now)
                    if text
                    else None,
                )
            )
        query = redact_text(query)
        execution = Execution(
            self,
            name=execution_name,
            query=query,
            provider=provider,
            data_source=data_source,
            parameters=cleaned,
            started_at=started_at or now,
            duration_ms=duration_ms,
            metadata=metadata,
        )
        execution.snapshot = SnapshotRecord(
            captured_at=now,
            request_fingerprint=request_fingerprint(query, cleaned),
            results=rows,
        )
        return self._add(execution)

    def wrap(self, client: Any) -> Any:
        """Return a stand-in for ``client`` whose searches and fetches are captured.

        Calls return exactly what Exa returns, so existing agent code needs no change.
        """
        return _TracedClient(self, client)

    def _add(self, execution: "Execution") -> "Execution":
        with self._lock:
            self.executions.append(execution)
        return execution

    def _execution_for(self, urls: list[str]) -> "Execution | None":
        """The latest search that returned one of ``urls``, else the latest search."""
        wanted = {canonicalize_url(url) for url in urls}
        candidates = [item for item in reversed(self.executions) if not item.finished]
        for execution in candidates:
            if execution.snapshot and wanted & {
                item.canonical_url for item in execution.snapshot.results
            }:
                return execution
        return candidates[0] if candidates else None


class _SearchCall:
    """Timing and bookkeeping around one search."""

    def __init__(
        self,
        session: Session,
        client: Any,
        query: str,
        options: Mapping[str, Any],
        name: str | None,
        metadata: Mapping[str, Any] | None,
    ) -> None:
        self._session = session
        self._secrets = adapter.secrets_of(client)
        self._mode = session._tracer.capture_mode
        self._execution = Execution(
            session,
            name=name,
            query=redact_text(query, self._secrets),
            provider="exa",
            data_source=adapter.data_source_of(client),
            parameters=adapter.search_parameters(options, self._secrets),
            started_at=utc_now(),
            metadata=metadata,
        )
        self._start = time.perf_counter()

    def _stop(self) -> None:
        self._execution.duration_ms = (time.perf_counter() - self._start) * 1000

    def fail(self, error: BaseException) -> None:
        self._stop()
        with _never_break_the_agent():
            self._execution.error = adapter.error_info(error, self._secrets)
            self._session._add(self._execution)
            self._execution.finish()

    def succeed(self, response: Any) -> "Execution":
        self._stop()
        execution = self._execution
        execution.response = response
        self._session._add(execution)
        with _never_break_the_agent():
            execution.snapshot = adapter.snapshot(
                execution.query,
                execution.parameters,
                response,
                self._mode,
                utc_now(),
                self._secrets,
            )
        return execution


class Execution:
    """A captured search. Add fetches, citations and an answer before it is finished."""

    def __init__(
        self,
        session: Session,
        *,
        name: str | None,
        query: str,
        provider: str,
        data_source: DataSource,
        parameters: dict[str, Any],
        started_at: datetime,
        duration_ms: float = 0.0,
        metadata: Mapping[str, Any] | None = None,
    ) -> None:
        self.id = uuid4()
        self.response: Any = None
        self.record: ExecutionRecord | None = None
        self.query = query
        self.parameters = parameters
        self.duration_ms = duration_ms
        self.metadata: dict[str, Any] = redact(metadata or {})
        self.error: ErrorInfo | None = None
        self.snapshot: SnapshotRecord | None = None
        self._session = session
        self._name = name or f"search {len(session.executions) + 1}"
        self._provider = provider
        self._data_source = data_source
        self._started_at = started_at
        self._fetches: list[FetchRecord] = []
        self._citations: list[CitationRecord] = []
        self._answer: AnswerRecord | None = None
        self._lock = threading.Lock()

    @property
    def finished(self) -> bool:
        return self.record is not None

    def _check_open(self) -> None:
        if self.finished:
            raise RuntimeError("this execution is already stored and cannot change")

    def fetch(self, client: Any, urls: Any, **options: Any) -> Any:
        """Run ``client.get_contents(urls, **options)``, capture it, return its response."""
        self._check_open()
        call = _FetchCall(self, client, urls, options)
        try:
            response = client.get_contents(urls, **options)
        except BaseException as error:
            call.fail(error)
            raise
        return call.succeed(response)

    async def afetch(self, client: Any, urls: Any, **options: Any) -> Any:
        """``fetch`` for ``AsyncExa``."""
        self._check_open()
        call = _FetchCall(self, client, urls, options)
        try:
            response = await client.get_contents(urls, **options)
        except BaseException as error:
            call.fail(error)
            raise
        return call.succeed(response)

    def record_fetch(
        self,
        url: str,
        *,
        status: Literal["success", "error"] = "success",
        duration_ms: float = 0.0,
        text: str | None = None,
        error: str | None = None,
        http_status: int | None = None,
    ) -> None:
        """Record a page you fetched yourself."""
        mode = self._session._tracer.capture_mode
        self._add_fetches(
            [
                FetchRecord(
                    original_url=url,
                    status=status,
                    duration_ms=duration_ms,
                    fingerprint=adapter.fingerprint(text, "text", "manual", mode, utc_now())
                    if text
                    else None,
                    error=ErrorInfo(
                        type="FETCH_ERROR",
                        message=redact_text(error or "The fetch failed."),
                        http_status=http_status,
                    )
                    if status == "error"
                    else None,
                )
            ]
        )

    def _add_fetches(self, records: list[FetchRecord]) -> None:
        with self._lock:
            self._check_open()
            self._fetches.extend(records)

    def record_answer(self, text: str, citations: Iterable[str | Mapping[str, Any]] = ()) -> None:
        """Record the final answer. In metadata mode only its hash and length are kept."""
        cited = [
            CitationRecord(original_url=item)
            if isinstance(item, str)
            else CitationRecord(
                original_url=item["url"],
                metadata=redact({k: v for k, v in item.items() if k != "url"}),
            )
            for item in citations
        ]
        keep = self._session._tracer.capture_mode == "content"
        with self._lock:
            self._check_open()
            self._answer = AnswerRecord(
                content_hash=sha256_text(text),
                content_length=len(text),
                text=redact_text(text) if keep else None,
            )
            self._citations = cited

    def finish(self) -> ExecutionRecord | None:
        """Freeze and store the execution. Closing the session does this for you."""
        with self._lock:
            if self.record is None:
                with _never_break_the_agent():
                    self.record = self._build()
                    self._session._tracer.sink.write_execution(
                        self._session.record.project, self.record
                    )
            return self.record

    def _build(self) -> ExecutionRecord:
        failed_fetch = any(item.status == "error" for item in self._fetches)
        incomplete = failed_fetch or self.snapshot is None
        return ExecutionRecord(
            id=self.id,
            session_id=self._session.id,
            execution_name=self._name,
            query=self.query,
            provider=self._provider,
            data_source=self._data_source,
            capture_mode=self._session._tracer.capture_mode,
            search_type=str(self.parameters.get("type", "unknown")),
            parameters=self.parameters,
            application_version=self._session._tracer.application_version,
            started_at=self._started_at,
            completed_at=max(utc_now(), self._started_at),
            status="error" if self.error else "partial" if incomplete else "success",
            duration_ms=self.duration_ms,
            error=self.error,
            snapshot=self.snapshot,
            fetches=self._fetches,
            citations=self._citations,
            answer=self._answer,
            metadata=self.metadata,
        )


class _FetchCall:
    def __init__(
        self, execution: Execution, client: Any, urls: Any, options: Mapping[str, Any]
    ) -> None:
        self._execution = execution
        self._secrets = adapter.secrets_of(client)
        self._urls = adapter.requested_urls(urls)
        self._options = adapter.fetch_options(options, self._secrets)
        self._start = time.perf_counter()

    def fail(self, error: BaseException) -> None:
        elapsed = (time.perf_counter() - self._start) * 1000
        with _never_break_the_agent():
            info = adapter.error_info(error, self._secrets)
            self._execution._add_fetches(
                adapter.failed_fetches(self._urls, self._options, info, elapsed)
            )

    def succeed(self, response: Any) -> Any:
        elapsed = (time.perf_counter() - self._start) * 1000
        with _never_break_the_agent():
            mode = self._execution._session._tracer.capture_mode
            self._execution._add_fetches(
                adapter.fetch_records(self._urls, self._options, response, elapsed, mode, utc_now())
            )
        return response


class _TracedClient:
    """Captures ``search`` and ``get_contents``. Everything else goes to the client."""

    def __init__(self, session: Session, client: Any) -> None:
        self._searchtrace_session = session
        self._searchtrace_client = client

    def __getattr__(self, name: str) -> Any:
        target = getattr(self._searchtrace_client, name)
        if name in ("search", "get_contents"):
            handler = self._search if name == "search" else self._get_contents
            return functools.wraps(target)(functools.partial(handler, target))
        return target

    def _search(self, target: Callable[..., Any], query: str, **options: Any) -> Any:
        session, client = self._searchtrace_session, self._searchtrace_client
        if session.closed or options.get("stream"):
            _warn_not_captured("the session is closed" if session.closed else "it is streamed")
            return target(query, **options)
        if inspect.iscoroutinefunction(target):

            async def run() -> Any:
                return (await session.asearch(client, query, **options)).response

            return run()
        return session.search(client, query, **options).response

    def _get_contents(self, target: Callable[..., Any], urls: Any, **options: Any) -> Any:
        session, client = self._searchtrace_session, self._searchtrace_client
        execution = session._execution_for(adapter.requested_urls(urls))
        if session.closed or execution is None:
            _warn_not_captured("there is no open search to attach it to")
            return target(urls, **options)
        if inspect.iscoroutinefunction(target):
            return execution.afetch(client, urls, **options)
        return execution.fetch(client, urls, **options)


def _warn_not_captured(reason: str) -> None:
    warnings.warn(f"SearchTrace did not capture this call: {reason}.", stacklevel=4)


@contextlib.contextmanager
def _never_break_the_agent() -> Any:
    """Log a capture failure instead of raising it into the agent."""
    try:
        yield
    except Exception:
        logger.exception("SearchTrace failed to capture an execution")
