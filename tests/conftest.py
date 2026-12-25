"""Shared fixtures. Tests never read the developer's key or reach the internet."""

import json
import os
import socket
import threading
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from searchtrace.sinks import MemorySink
from searchtrace.tracer import SearchTrace

FAKE_KEY = "fake-key-for-tests-1234"


@pytest.fixture(autouse=True)
def _isolated(request, monkeypatch, tmp_path) -> None:
    if request.node.get_closest_marker("live"):
        return
    for name in list(os.environ):
        if name.startswith(("EXA_", "SEARCHTRACE_")) and not name.startswith("SEARCHTRACE_TEST_"):
            monkeypatch.delenv(name)
    monkeypatch.chdir(tmp_path)

    connect = socket.socket.connect

    def local_only(self: socket.socket, address: Any) -> None:
        if isinstance(address, tuple) and address[0] not in ("127.0.0.1", "::1", "localhost"):
            raise AssertionError(f"a test tried to reach {address[0]}")
        connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", local_only)


@pytest.fixture
def sink() -> MemorySink:
    return MemorySink()


@pytest.fixture
def make_tracer(sink) -> Callable[..., SearchTrace]:
    return lambda **options: SearchTrace("demo", sink, **options)


class StubExa:
    """A local HTTP server that answers like api.exa.ai with scripted replies."""

    def __init__(self) -> None:
        self.replies: list[tuple[int, Any]] = []
        self.requests: list[tuple[str, dict[str, Any]]] = []
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                stub.requests.append((self.path, body))
                status, reply = stub.replies.pop(0)
                data = json.dumps(reply).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_: Any) -> None:
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_port}"
        threading.Thread(target=self._server.serve_forever, args=(0.01,), daemon=True).start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


@pytest.fixture
def stub_exa() -> Iterator[StubExa]:
    stub = StubExa()
    yield stub
    stub.close()


@pytest.fixture
def fake_key() -> str:
    return FAKE_KEY
