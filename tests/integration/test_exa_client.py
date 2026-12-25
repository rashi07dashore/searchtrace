"""The real exa-py clients over real HTTP, against a local server."""

import pytest
from exa_py import AsyncExa, Exa

SEARCH = {
    "requestId": "r1",
    "resolvedSearchType": "neural",
    "costDollars": {"total": 0.007},
    "warnings": [{"code": "IGNORED_FIELD", "path": "/x", "message": "ignored"}],
    "results": [
        {"id": "1", "url": "https://a.example/?utm_source=z", "title": "A", "text": "alpha"},
        {"id": "2", "url": "https://b.example/", "title": None},
    ],
}
CONTENTS = {
    "results": [{"id": "1", "url": "https://a.example/", "text": "alpha"}],
    "statuses": [
        {"id": "https://a.example/", "status": "success", "source": "cached"},
        {
            "id": "https://b.example/",
            "status": "error",
            "error": {"tag": "CONTENT_NOT_CACHED", "httpStatusCode": 404},
        },
    ],
}


def check(record, stub):
    assert [path for path, _ in stub.requests] == ["/search", "/contents"]
    assert stub.requests[0][1]["numResults"] == 2
    assert stub.requests[1][1]["snapshotAsOf"] == "2026-06-01"
    first, second = record.snapshot.results
    assert first.original_url == "https://a.example/?utm_source=z"
    assert first.canonical_url == "https://a.example/"
    assert second.fingerprint is None
    metadata = record.snapshot.response_metadata
    assert metadata["cost_dollars"] == 0.007
    assert metadata["warnings"][0]["code"] == "IGNORED_FIELD"
    assert record.data_source == "live"
    ok, missing = record.fetches
    assert ok.fingerprint.content_hash == first.fingerprint.content_hash
    assert ok.metadata["source"] == "cached"
    assert missing.error.type == "CONTENT_NOT_CACHED"
    assert missing.metadata["snapshot_as_of"] == "2026-06-01"


@pytest.mark.filterwarnings("ignore::exa_py.ExaWarning")
def test_sync_client(stub_exa, fake_key, make_tracer, sink):
    stub_exa.replies = [(200, SEARCH), (200, CONTENTS)]
    exa = Exa(api_key=fake_key, base_url=stub_exa.url)
    with make_tracer().session("t") as session:
        execution = session.search(exa, "q", num_results=2)
        execution.fetch(
            exa, ["https://a.example/", "https://b.example/"], snapshot_as_of="2026-06-01"
        )
    check(sink.executions[0], stub_exa)


@pytest.mark.filterwarnings("ignore::exa_py.ExaWarning")
@pytest.mark.parametrize("wrapped", [False, True])
async def test_async_client(stub_exa, fake_key, make_tracer, sink, wrapped):
    stub_exa.replies = [(200, SEARCH), (200, CONTENTS)]
    pages = ["https://a.example/", "https://b.example/"]
    async with AsyncExa(api_key=fake_key, base_url=stub_exa.url) as exa:
        with make_tracer().session("t") as session:
            if wrapped:
                traced = session.wrap(exa)
                response = await traced.search("q", num_results=2)
                assert response.request_id == "r1"
                await traced.get_contents(pages, snapshot_as_of="2026-06-01")
            else:
                execution = await session.asearch(exa, "q", num_results=2)
                await execution.afetch(exa, pages, snapshot_as_of="2026-06-01")
    check(sink.executions[0], stub_exa)


def test_http_error_never_stores_the_key(stub_exa, fake_key, make_tracer, sink):
    stub_exa.replies = [(401, {"error": f"invalid x-api-key: {fake_key}"})]
    exa = Exa(api_key=fake_key, base_url=stub_exa.url)
    with make_tracer().session("t") as session, pytest.raises(ValueError, match="401"):
        session.search(exa, "q")
    (record,) = sink.executions
    assert record.error.http_status == 401
    assert fake_key not in record.model_dump_json()
