import httpx
import pytest
from searchtrace import MockExa, SearchTrace
from searchtrace.cli import main
from searchtrace.sinks import LocalStore

QUERY = "Lumen v2 migration"


def capture(tracer, count=1):
    with tracer.session("task") as session:
        for _ in range(count):
            session.search(MockExa(), QUERY)
    return session


def test_local_files_are_created_once(tmp_path):
    with SearchTrace.local("My project!", directory=tmp_path) as tracer:
        session = capture(tracer, 2)
        assert tracer.flush()
        with pytest.raises(FileExistsError):
            tracer.sink.write_execution("My project!", session.executions[0].record)
    ((stored, executions),) = LocalStore(tmp_path).read()
    assert stored == session.record
    assert executions == [item.record for item in session.executions]


def test_similar_project_names_do_not_mix(tmp_path):
    for name in ("a b", "a-b"):
        capture(SearchTrace.local(name, directory=tmp_path))
    assert len(list(LocalStore(tmp_path).root.iterdir())) == 2


def api(status_by_path, seen):
    def handle(request):
        seen.append(request.url.path)
        return httpx.Response(status_by_path.get(request.url.path, 201), json={})

    return httpx.MockTransport(handle)


def test_api_sink_sends_in_order(tmp_path):
    seen = []
    with SearchTrace.connect("p", directory=tmp_path, transport=api({}, seen)) as tracer:
        capture(tracer, 2)
        assert tracer.flush(5)
    assert seen == ["/api/v1/sessions", "/api/v1/executions", "/api/v1/executions"]
    assert list(LocalStore(tmp_path).read()) == []


@pytest.mark.parametrize("failing", ["/api/v1/sessions", "/api/v1/executions"])
def test_api_failure_falls_back_to_files(tmp_path, failing):
    with SearchTrace.connect("p", directory=tmp_path, transport=api({failing: 503}, [])) as tracer:
        capture(tracer, 2)
        assert tracer.flush(5) is False
    ((_, executions),) = LocalStore(tmp_path).read()
    assert len(executions) == 2


def test_cli_list_and_unreachable_push(tmp_path, capsys):
    capture(SearchTrace.local("p", directory=tmp_path))
    assert main(["list", "--directory", str(tmp_path)]) == 0
    assert "mock" in capsys.readouterr().out
    # Port 9 (discard) has no listener.
    assert main(["push", "--directory", str(tmp_path), "--url", "http://127.0.0.1:9"]) == 1
    assert "Could not send" in capsys.readouterr().err
