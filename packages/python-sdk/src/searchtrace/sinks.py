"""Where records go: local files, the API, or memory."""

import json
import logging
import queue
import re
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Protocol

import httpx

from searchtrace.hashing import sha256_text
from searchtrace.models import ExecutionRecord, SessionRecord

logger = logging.getLogger("searchtrace")

DEFAULT_DIRECTORY = ".searchtrace"
DEFAULT_API_URL = "http://127.0.0.1:8000"


class Sink(Protocol):
    def write_session(self, session: SessionRecord) -> None: ...

    def write_execution(self, project: str, execution: ExecutionRecord) -> None: ...

    def flush(self, timeout: float | None = None) -> bool: ...

    def close(self) -> None: ...


class MemorySink:
    """Keeps records in lists. Useful in tests."""

    def __init__(self) -> None:
        self.sessions: list[SessionRecord] = []
        self.executions: list[ExecutionRecord] = []

    def write_session(self, session: SessionRecord) -> None:
        self.sessions.append(session)

    def write_execution(self, project: str, execution: ExecutionRecord) -> None:
        self.executions.append(execution)

    def flush(self, timeout: float | None = None) -> bool:
        return True

    def close(self) -> None:
        pass


class LocalStore:
    """One JSON file per execution. Files are created once and never overwritten."""

    def __init__(self, directory: str | Path = DEFAULT_DIRECTORY) -> None:
        self.root = Path(directory).resolve() / "captures"

    def _session_dir(self, project: str, session_id: object) -> Path:
        slug = re.sub(r"[^a-z0-9]+", "-", project.lower()).strip("-")[:40]
        # The hash keeps projects apart when their names simplify to the same slug.
        return self.root / f"{slug or 'project'}-{sha256_text(project)[:8]}" / str(session_id)

    def write_session(self, session: SessionRecord) -> None:
        directory = self._session_dir(session.project, session.id)
        directory.mkdir(parents=True, exist_ok=True)
        _create(directory / "session.json", session.model_dump_json(indent=2))

    def write_execution(self, project: str, execution: ExecutionRecord) -> None:
        directory = self._session_dir(project, execution.session_id)
        _create(directory / f"{execution.id}.json", execution.model_dump_json(indent=2))

    def flush(self, timeout: float | None = None) -> bool:
        return True

    def close(self) -> None:
        pass

    def read(self) -> Iterator[tuple[SessionRecord, list[ExecutionRecord]]]:
        """All stored sessions with their executions, oldest first."""
        found = []
        for path in self.root.glob("*/*/session.json"):
            session = SessionRecord.model_validate_json(path.read_text(encoding="utf-8"))
            executions = [
                load_execution(item.read_text(encoding="utf-8"))
                for item in path.parent.glob("*.json")
                if item.name != "session.json"
            ]
            found.append((session, sorted(executions, key=lambda item: item.started_at)))
        yield from sorted(found, key=lambda item: item[0].created_at)


def load_execution(text: str) -> ExecutionRecord:
    return ExecutionRecord.model_validate(json.loads(text))


def _create(path: Path, text: str) -> None:
    # Mode "x" fails if the file exists, which is what makes captures immutable.
    with path.open("x", encoding="utf-8", newline="\n") as file:
        file.write(text + "\n")


class ApiClient:
    """The small part of the SearchTrace API that capture needs. Safe to repeat."""

    def __init__(
        self, url: str = DEFAULT_API_URL, transport: httpx.BaseTransport | None = None
    ) -> None:
        self._http = httpx.Client(base_url=url, timeout=10, transport=transport)

    def send_session(self, session: SessionRecord) -> None:
        self._post("/api/v1/sessions", session.model_dump(mode="json"))

    def send_execution(self, execution: ExecutionRecord) -> None:
        self._post("/api/v1/executions", execution.model_dump(mode="json"))

    def _post(self, path: str, body: dict[str, Any]) -> None:
        self._http.post(path, json=body).raise_for_status()

    def close(self) -> None:
        self._http.close()


class ApiSink:
    """Sends records from a background thread, so capture does not slow the agent.

    Anything the API does not accept is saved to ``fallback`` for ``searchtrace push``.
    """

    def __init__(self, client: ApiClient, fallback: LocalStore) -> None:
        self._client = client
        self._fallback = fallback
        self._queue: queue.Queue[SessionRecord | tuple[str, ExecutionRecord] | None]
        self._queue = queue.Queue()
        self._sessions: dict[object, SessionRecord] = {}
        self._saved: set[object] = set()
        self._failures = 0
        self._thread = threading.Thread(target=self._run, name="searchtrace", daemon=True)
        self._thread.start()

    def write_session(self, session: SessionRecord) -> None:
        self._queue.put(session)

    def write_execution(self, project: str, execution: ExecutionRecord) -> None:
        self._queue.put((project, execution))

    def _run(self) -> None:
        while (item := self._queue.get()) is not None:
            try:
                self._send(item)
            except Exception:
                self._failures += 1
                logger.exception("SearchTrace could not store a record")
            finally:
                self._queue.task_done()
        self._queue.task_done()

    def _send(self, item: SessionRecord | tuple[str, ExecutionRecord]) -> None:
        try:
            if isinstance(item, SessionRecord):
                self._sessions[item.id] = item
                self._client.send_session(item)
            elif item[1].session_id in self._saved:
                # Its session is only on disk, so the API would reject it.
                self._fallback.write_execution(*item)
                self._failures += 1
            else:
                self._client.send_execution(item[1])
        except httpx.HTTPError as error:
            self._failures += 1
            logger.warning(
                "SearchTrace API unavailable (%s). Saved to %s; run 'searchtrace push' to send it.",
                type(error).__name__,
                self._fallback.root,
            )
            session_id = item.id if isinstance(item, SessionRecord) else item[1].session_id
            if session_id not in self._saved:
                self._fallback.write_session(self._sessions[session_id])
                self._saved.add(session_id)
            if not isinstance(item, SessionRecord):
                self._fallback.write_execution(*item)

    def flush(self, timeout: float | None = None) -> bool:
        """Wait for pending records. True if the API accepted everything since the last flush."""
        with self._queue.all_tasks_done:
            done = self._queue.all_tasks_done.wait_for(
                lambda: self._queue.unfinished_tasks == 0, timeout
            )
        failures, self._failures = self._failures, 0
        return done and failures == 0

    def close(self) -> None:
        self._queue.put(None)
        self._thread.join(timeout=30)
        self._client.close()
