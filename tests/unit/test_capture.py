import logging
import warnings

import pytest
from searchtrace import MockExa
from searchtrace.models import ExecutionRecord
from searchtrace.sinks import load_execution

QUERY = "Lumen v2 migration API changes"
MIGRATION = "https://docs.lumen.example/migration/v2"
FLAKY = "https://docs.lumen.example/client"


class Boom(Exception):
    pass


class FailingExa:
    headers = {"x-api-key": "top-secret-key"}  # noqa: RUF012

    def search(self, query, **_):
        raise Boom("rejected key top-secret-key")

    get_contents = search


def test_search_returns_exas_response_and_captures_it(make_tracer, sink):
    exa = MockExa()
    with make_tracer(application_version="1.2").session("task", question="Why?") as session:
        execution = session.search(exa, QUERY, num_results=3, contents={"text": True})
        assert execution.response == exa.search(QUERY, num_results=3, contents={"text": True})
        assert sink.executions == []

    (record,) = sink.executions
    assert sink.sessions[0].original_question == "Why?"
    assert (record.status, record.data_source, record.search_type) == ("success", "mock", "auto")
    assert record.application_version == "1.2"
    assert record.query == QUERY
    assert record.parameters["num_results"] == 3
    assert record.completed_at >= record.started_at
    assert record.duration_ms > 0
    results = record.snapshot.results
    assert [item.rank for item in results] == [1, 2, 3]
    assert record.snapshot.result_count == 3
    assert results[0].title
    assert results[0].published_at
    assert record.snapshot.response_metadata["request_id"].startswith("mock-")


def test_metadata_mode_stores_no_content(make_tracer, sink):
    with make_tracer().session("t") as session:
        for contents in ({"text": True}, {"highlights": True}):
            execution = session.search(MockExa(), QUERY, contents=contents)
            execution.fetch(MockExa(), [MIGRATION], text=True)
            execution.record_answer("The timeout is in milliseconds.", [MIGRATION])
    for record in sink.executions:
        stored = record.model_dump_json()
        assert "milliseconds" not in stored
        assert "connect()" not in stored
        assert all(item.fingerprint for item in record.snapshot.results)
        assert record.answer.content_length == 31


def test_content_mode_stores_content(make_tracer, sink):
    with make_tracer(capture_mode="content").session("t") as session:
        execution = session.search(MockExa(), QUERY, contents={"text": True, "highlights": True})
        execution.record_answer("Yes.")
    (record,) = sink.executions
    assert "client API" in record.snapshot.results[2].fingerprint.content
    assert record.snapshot.results[0].highlights
    assert record.answer.text == "Yes."


def test_capture_mode_from_environment(make_tracer, monkeypatch):
    monkeypatch.setenv("SEARCHTRACE_CAPTURE_MODE", "content")
    assert make_tracer().capture_mode == "content"
    assert make_tracer(capture_mode="metadata").capture_mode == "metadata"
    monkeypatch.setenv("SEARCHTRACE_CAPTURE_MODE", "all")
    with pytest.raises(ValueError, match="capture mode"):
        make_tracer()


def test_defaults_and_domain_order_do_not_change_the_fingerprint(make_tracer, sink):
    with make_tracer().session("t") as session:
        session.search(MockExa(), QUERY, include_domains=["b.example", "a.example"])
        session.search(
            MockExa(),
            QUERY,
            type="auto",
            num_results=10,
            contents={"text": {"max_characters": 10_000}},
            include_domains=["a.example", "b.example"],
        )
        session.search(MockExa(), QUERY, num_results=9)
    first, second, third = (item.snapshot.request_fingerprint for item in sink.executions)
    assert first == second != third


def test_errors_are_captured_and_raised_unchanged(make_tracer, sink):
    with make_tracer().session("t") as session, pytest.raises(Boom) as caught:
        session.search(FailingExa(), "about top-secret-key", extra_headers={"x": "y"})
    assert str(caught.value) == "rejected key top-secret-key"
    (record,) = sink.executions
    assert (record.status, record.snapshot, record.error.type) == ("error", None, "Boom")
    assert "top-secret-key" not in record.model_dump_json()
    assert "extra_headers" not in record.parameters


def test_fetch_failures_are_recorded_per_url(make_tracer, sink):
    with make_tracer().session("t") as session:
        execution = session.search(MockExa(), QUERY)
        response = execution.fetch(MockExa(), [MIGRATION, FLAKY], text=True)
        assert len(response.results) == 1
        with pytest.raises(Boom):
            execution.fetch(FailingExa(), MIGRATION)
        execution.record_fetch("https://a.example/", status="error", error="403", http_status=403)
    (record,) = sink.executions
    assert record.status == "partial"
    assert [(item.status, item.error and item.error.type) for item in record.fetches] == [
        ("success", None),
        ("error", "CRAWL_TIMEOUT"),
        ("error", "Boom"),
        ("error", "FETCH_ERROR"),
    ]
    assert record.fetches[1].error.http_status == 504


def test_record_is_frozen_after_finish(make_tracer, sink):
    with make_tracer().session("t") as session:
        execution = session.search(MockExa(), QUERY)
        record = execution.finish()
        assert execution.finish() is record
        with pytest.raises(RuntimeError, match="cannot change"):
            execution.record_answer("late")
        with pytest.raises(RuntimeError, match="cannot change"):
            execution.fetch(MockExa(), [MIGRATION])
    assert len(sink.executions) == 1
    with pytest.raises(RuntimeError, match="closed"):
        session.search(MockExa(), QUERY)


def test_session_that_raises_still_stores_its_executions(make_tracer, sink):
    with pytest.raises(Boom), make_tracer().session("t") as session:  # noqa: PT012
        session.search(MockExa(), QUERY)
        raise Boom
    assert sink.executions[0].metadata == {"session_error": "Boom"}


def test_storage_failure_does_not_reach_the_agent(make_tracer, sink, monkeypatch, caplog):
    def fail(*_):
        raise OSError("disk full")

    monkeypatch.setattr(sink, "write_execution", fail)
    with caplog.at_level(logging.ERROR), make_tracer().session("t") as session:
        assert session.search(MockExa(), QUERY).response.results
    assert "disk full" in caplog.text


def test_wrapped_client_behaves_like_the_original(make_tracer, sink):
    exa = MockExa()
    session = make_tracer().session("t")
    with session:
        traced = session.wrap(exa)
        assert traced.search(QUERY, num_results=2) == exa.search(QUERY, num_results=2)
        assert traced.search("quickstart").results
        # Belongs to the first search, which returned this page, not the latest.
        traced.get_contents("https://blog.example/lumen-v2-upgrade", text=True)
        assert traced.world_date == exa.world_date
    assert [len(item.fetches) for item in sink.executions] == [1, 0]
    with pytest.warns(UserWarning, match="did not capture"):
        assert traced.search(QUERY).results
    assert len(sink.executions) == 2


def test_manual_recording(make_tracer, sink):
    with make_tracer().session("t") as session, warnings.catch_warnings():
        warnings.simplefilter("error")
        session.record_search(
            "q",
            ["https://a.example/", {"url": "https://b.example/", "title": "B", "text": "body"}],
            parameters={"type": "auto", "api_key": "nope"},
            duration_ms=12,
        )
    (record,) = sink.executions
    assert [item.domain for item in record.snapshot.results] == ["a.example", "b.example"]
    assert record.snapshot.results[1].fingerprint.content is None
    assert "nope" not in record.model_dump_json()


def test_record_round_trips_and_recomputes_derived_fields(make_tracer, sink):
    with make_tracer().session("t") as session:
        session.search(MockExa(), QUERY).fetch(MockExa(), [FLAKY])
    (record,) = sink.executions
    text = record.model_dump_json()
    assert load_execution(text) == record
    forged = record.model_dump(mode="json")
    forged["snapshot"]["results"][0]["canonical_url"] = "https://forged.example/"
    assert ExecutionRecord.model_validate(forged) == record
