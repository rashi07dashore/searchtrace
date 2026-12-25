"""Calls the real Exa API. Costs a few cents at most. Run with: uv run pytest -m live"""

import os
from datetime import timedelta

import pytest
from dotenv import load_dotenv
from exa_py import Exa
from searchtrace.models import utc_now

pytestmark = pytest.mark.live


def test_live_search_and_fetch(make_tracer, sink):
    load_dotenv()
    key = os.environ.get("EXA_API_KEY")
    if not key:
        pytest.skip("EXA_API_KEY is not set")
    exa = Exa(api_key=key, timeout=60)
    with make_tracer(capture_mode="metadata").session("live test") as session:
        execution = session.search(
            exa,
            "SQLAlchemy 2.0 migration guide",
            num_results=3,
            include_domains=["sqlalchemy.org"],
            contents={"highlights": True},
        )
        execution.fetch(exa, [execution.response.results[0].url], text={"max_characters": 500})
    (record,) = sink.executions
    assert record.data_source == "live"
    assert record.status == "success"
    assert 1 <= record.snapshot.result_count <= 3
    assert all(item.domain.endswith("sqlalchemy.org") for item in record.snapshot.results)
    assert record.snapshot.response_metadata["request_id"]
    assert record.fetches[0].fingerprint.content_length > 0
    assert key not in record.model_dump_json()


def test_live_snapshot(make_tracer, sink):
    """Content pinned to a date, or a clear error when the plan does not include Snapshot."""
    load_dotenv()
    key = os.environ.get("EXA_API_KEY")
    if not key:
        pytest.skip("EXA_API_KEY is not set")
    exa = Exa(api_key=key, timeout=60)
    cutoff = (utc_now() - timedelta(days=60)).date().isoformat()
    try:
        with make_tracer(capture_mode="metadata").session("live snapshot") as session:
            session.search(
                exa,
                "SQLAlchemy 2.0 migration guide",
                num_results=2,
                contents={"highlights": True, "snapshot_as_of": cutoff},
            )
    except ValueError as error:
        if "SNAPSHOT_NOT_ON_PLAN" in str(error):
            assert sink.executions[0].error.http_status == 403
            pytest.skip("this Exa plan does not include Snapshot; the error was captured")
        raise
    (record,) = sink.executions
    assert record.status == "success"
    dates = [r.metadata.get("snapshot_at") for r in record.snapshot.results]
    assert all(value[:10] <= cutoff for value in dates if value)
