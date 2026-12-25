import logging
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from searchtrace import ExecutionRecord, MockExa, SearchTrace
from searchtrace.sinks import LocalStore
from searchtrace_api.app import create_app
from searchtrace_api.settings import Settings
from sqlalchemy import text

FLAKY = "https://docs.lumen.example/client"
MIGRATION = "https://docs.lumen.example/migration/v2"


@pytest.mark.parametrize("mode", ["metadata", "content"])
def test_execution_round_trips_exactly(api, capture, mode):
    (record,) = capture({"fetch": [MIGRATION, FLAKY], "cite": [MIGRATION]}, mode=mode)
    detail = api.get(f"/api/v1/executions/{record.id}").json()
    assert ExecutionRecord.model_validate(detail["record"]) == record
    assert detail["project_name"] == "demo"
    assert detail["original_question"] == "What changed?"


def test_resending_is_harmless_but_changes_are_refused(api, capture):
    (record,) = capture({})
    body = record.model_dump(mode="json")
    assert api.post("/api/v1/executions", json=body).status_code == 200
    changed = api.post("/api/v1/executions", json={**body, "query": "another"})
    assert changed.status_code == 409
    assert changed.json()["error"]["code"] == "immutable_record"
    assert api.get("/api/v1/executions").json()["total"] == 1

    session = api.get(f"/api/v1/sessions/{record.session_id}").json()
    wire = {
        "id": session["id"],
        "project": "demo",
        "task_name": "renamed",
        "created_at": session["created_at"],
    }
    assert api.post("/api/v1/sessions", json=wire).status_code == 409


def test_database_refuses_updates_to_captures(api, capture):
    capture({"fetch": [MIGRATION], "cite": [MIGRATION]})
    sessions = api.app.state.sessions
    for table, column in {
        "search_executions": "query",
        "search_snapshots": "request_fingerprint",
        "search_results": "title",
        "content_fingerprints": "content_hash",
        "fetch_records": "status",
        "citations": "original_url",
    }.items():
        with pytest.raises(Exception, match="cannot change"), sessions.write.begin() as db:
            db.execute(text(f"UPDATE {table} SET {column} = 'error'"))  # noqa: S608


def test_sources_are_shared_within_a_project_only(api, capture):
    capture({}, {}, project="one")
    capture({}, project="two")
    with api.app.state.sessions.read() as db:
        sources = db.execute(text("SELECT count(*) FROM sources")).scalar()
        distinct = db.execute(text("SELECT count(DISTINCT url_hash) FROM sources")).scalar()
        results = db.execute(text("SELECT count(*) FROM search_results")).scalar()
    assert sources == 2 * distinct
    assert results == 3 * distinct


def test_lists_filter_page_and_stay_within_a_project(api, capture):
    capture({}, {"fetch": [FLAKY]}, {"query": "quickstart 100%"}, project="one")
    capture({}, project="two")
    projects = {p["name"]: p["id"] for p in api.get("/api/v1/projects").json()["items"]}
    one = {"project_id": projects["one"]}

    def total(**params):
        return api.get("/api/v1/executions", params=params).json()["total"]

    assert total() == 4
    assert total(**one) == 3
    assert total(status="partial") == 1
    assert total(q="QUICKSTART") == 1
    assert total(q="100%") == 1
    assert total(q="%") == 1
    assert total(data_source="live") == 0

    page = api.get("/api/v1/executions", params={**one, "limit": 2, "offset": 2}).json()
    assert (len(page["items"]), page["total"]) == (1, 3)

    (session,) = api.get("/api/v1/sessions", params=one).json()["items"]
    assert (session["execution_count"], session["failure_count"]) == (3, 1)
    detail = api.get(f"/api/v1/sessions/{session['id']}").json()
    assert len(detail["executions"]) == 3
    assert api.get("/api/v1/sessions", params={"q": "nothing"}).json()["total"] == 0


def test_overview(api, capture):
    empty = api.get("/api/v1/overview").json()
    assert (empty["total_executions"], empty["average_duration_ms"]) == (0, None)
    capture({}, {"fetch": [FLAKY]}, project="one")
    capture({}, project="two")
    overview = api.get("/api/v1/overview").json()
    assert (overview["total_executions"], overview["partial_executions"]) == (3, 1)
    assert overview["average_duration_ms"] > 0
    assert len(overview["daily"]) == 14
    assert overview["daily"][-1]["success"] == 2


def test_projects(api):
    created = api.post("/api/v1/projects", json={"name": "  My project "})
    assert (created.status_code, created.json()["name"]) == (201, "My project")
    assert api.post("/api/v1/projects", json={"name": "My project"}).status_code == 409
    assert api.post("/api/v1/projects", json={"name": "  "}).status_code == 422


def test_errors_have_one_shape_and_do_not_echo_input(api, capture):
    (record,) = capture({})
    missing = uuid4()
    body = record.model_dump(mode="json")
    cases = [
        (api.get(f"/api/v1/executions/{missing}"), 404, "not_found"),
        (api.get(f"/api/v1/sessions/{missing}"), 404, "not_found"),
        (api.get("/api/v1/executions?limit=0"), 422, "invalid_request"),
        (api.get("/api/v1/nope"), 404, "http_error"),
        (
            api.post("/api/v1/executions", json={**body, "status": "private words"}),
            422,
            "invalid_request",
        ),
        (
            api.post(
                "/api/v1/executions",
                json={**body, "id": str(missing), "session_id": str(uuid4())},
            ),
            404,
            "not_found",
        ),
        # A new execution must not reuse another one's snapshot ID.
        (api.post("/api/v1/executions", json={**body, "id": str(missing)}), 409, "conflict"),
    ]
    for response, status, code in cases:
        assert (response.status_code, response.json()["error"]["code"]) == (status, code)
        assert "private words" not in response.text
    assert api.get("/api/v1/executions").json()["total"] == 1


def test_requests_from_other_sites_are_refused(api):
    evil = api.post(
        "/api/v1/projects", json={"name": "x"}, headers={"Origin": "https://evil.example"}
    )
    assert (evil.status_code, evil.json()["error"]["code"]) == (403, "forbidden_origin")
    assert api.get("/health", headers={"Host": "evil.example"}).status_code == 400
    local = {"Origin": "http://localhost:3000"}
    assert api.post("/api/v1/projects", json={"name": "x"}, headers=local).status_code == 201


def test_large_bodies_are_refused(make_api):
    api = make_api(max_body_bytes=1000)
    response = api.post("/api/v1/projects", json={"name": "x" * 2000})
    assert (response.status_code, response.json()["error"]["code"]) == (413, "too_large")


def test_server_information_never_contains_the_key(make_api, fake_key):
    response = make_api(exa_api_key=fake_key).get("/api/v1/server")
    assert response.json()["exa_key_configured"] is True
    assert fake_key not in response.text
    assert "url" not in response.text


def test_unexpected_errors_are_hidden_from_clients(api, monkeypatch, caplog):
    def fail(*_):
        raise RuntimeError("internal detail")

    monkeypatch.setattr("searchtrace_api.routes.captures.paginate", fail)
    with caplog.at_level(logging.ERROR):
        response = api.get("/api/v1/projects")
    assert (response.status_code, response.json()["error"]["code"]) == (500, "internal_error")
    assert "internal detail" not in response.text


def test_concurrent_writes_all_succeed(api, make_tracer, sink):
    with make_tracer().session("t") as session:
        for _ in range(12):
            session.search(MockExa(), "Lumen v2 migration")
    api.post("/api/v1/sessions", json=session.record.model_dump(mode="json"))
    bodies = [record.model_dump(mode="json") for record in sink.executions]
    with ThreadPoolExecutor(6) as pool:
        codes = list(pool.map(lambda b: api.post("/api/v1/executions", json=b).status_code, bodies))
    assert codes == [201] * 12


def test_sdk_sends_to_the_api_and_push_is_repeatable(api, tmp_path, monkeypatch):
    def forward(request: httpx.Request) -> httpx.Response:
        sent = api.request(
            request.method,
            request.url.path,
            content=request.content,
            headers={"content-type": "application/json"},
        )
        return httpx.Response(sent.status_code, content=sent.content)

    transport = httpx.MockTransport(forward)
    with (
        SearchTrace.connect("sdk", directory=tmp_path, transport=transport) as tracer,
        tracer.session("t") as session,
    ):
        session.search(MockExa(), "Lumen v2")
        session.close()
        assert tracer.flush(10)
    assert api.get("/api/v1/executions").json()["total"] == 1

    with SearchTrace.local("offline", directory=tmp_path) as tracer, tracer.session("t") as session:
        session.search(MockExa(), "Lumen v2")
    from searchtrace import cli
    from searchtrace.sinks import ApiClient

    monkeypatch.setattr(cli, "ApiClient", lambda url: ApiClient(url, transport))
    for _ in range(2):
        assert cli.main(["push", "--directory", str(tmp_path)]) == 0
    assert api.get("/api/v1/executions").json()["total"] == 2
    assert len(list(LocalStore(tmp_path).read())) == 1


def test_openapi_document_lists_the_routes(database_url):
    app = create_app(Settings(database_url=database_url))
    paths = TestClient(app, base_url="http://localhost").get("/openapi.json").json()["paths"]
    assert {"/api/v1/executions", "/api/v1/sessions/{session_id}"} <= paths.keys()
