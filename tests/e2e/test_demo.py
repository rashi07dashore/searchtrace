"""Runs the demo as a user would: a real server process and a real client process."""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).parents[2]


@pytest.fixture
def server(tmp_path):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    env = {**os.environ, "SEARCHTRACE_DATABASE_URL": f"sqlite:///{(tmp_path / 'e.db').as_posix()}"}
    log = (tmp_path / "server.log").open("w+", encoding="utf-8")
    start = [sys.executable, "-m", "searchtrace_api", "serve", "--port", str(port)]
    process = subprocess.Popen(start, cwd=tmp_path, env=env, stdout=log, stderr=log)
    try:
        for _ in range(100):
            try:
                httpx.get(f"{url}/health", timeout=1).raise_for_status()
                break
            except httpx.HTTPError:
                assert process.poll() is None, (tmp_path / "server.log").read_text()
                time.sleep(0.1)
        yield url
    finally:
        process.terminate()
        process.wait(10)
        log.close()


def test_demo(server, tmp_path):
    result = subprocess.run(
        [sys.executable, str(ROOT / "examples/research-agent/demo.py")],
        cwd=tmp_path,
        env={**os.environ, "SEARCHTRACE_API_URL": server, "PYTHONIOENCODING": "utf-8"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "FAILED: 1 of 2 checks failed." in result.stdout
    assert "PASSED: 2 checks passed." in result.stdout
    assert "MOCK DATA" in result.stdout
    overview = httpx.get(f"{server}/api/v1/overview").json()
    assert (overview["investigation_count"], overview["case_count"]) == (1, 1)
    log = (tmp_path / "server.log").read_text(encoding="utf-8")
    assert "Traceback" not in log
    assert " 500" not in log
