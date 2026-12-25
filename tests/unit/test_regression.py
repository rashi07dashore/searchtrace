import pytest
from builders import A, B, C, D, fetched, run
from searchtrace_diagnosis import Expectations, evaluate, relevance


def outcome(record, **expected):
    result = evaluate(Expectations(**expected), record)
    return result.status, {item.name: item.status for item in result.checks}


@pytest.mark.parametrize(
    ("expected", "status"),
    [
        ({"expected_urls": [A, B]}, "passed"),
        ({"expected_urls": [A, D]}, "failed"),
        ({"expected_urls": [A, D], "min_expected_sources": 1}, "passed"),
        ({"expected_urls": [C], "top_k": 2}, "failed"),
        ({"expected_urls": [C], "top_k": 3}, "passed"),
        ({"expected_domains": ["example"]}, "passed"),
        ({"expected_domains": ["b.example"], "top_k": 1}, "failed"),
        ({"excluded_domains": ["c.example"], "top_k": 1}, "failed"),
        ({"excluded_domains": ["other.example"]}, "passed"),
        ({"min_results": 3, "max_results": 3}, "passed"),
        ({"min_results": 4}, "failed"),
        ({"max_results": 2}, "failed"),
    ],
)
def test_checks(expected, status):
    assert outcome(run(A, B, C), **expected)[0] == status


def test_a_missed_source_says_where_it_is():
    result = evaluate(Expectations(expected_urls=[C, D], top_k=1), run(A, B, C))
    assert result.checks[0].details == [f"{C} is at rank 3", f"{D} was not returned"]


def test_citations_are_checked_only_when_there_is_an_answer():
    expected = {"required_citations": [A]}
    assert outcome(run(A, cited=[A]), **expected)[0] == "passed"
    assert outcome(run(A, cited=[B]), **expected)[0] == "failed"
    # Nothing could be checked, so it must not count as a pass.
    assert outcome(run(A), **expected) == ("error", {"required_citations": "skipped"})
    assert outcome(run(A), min_results=1, **expected)[0] == "passed"


def test_a_failed_search_is_an_error_not_a_pass():
    result = evaluate(Expectations(excluded_domains=["a.example"]), run(error="RATE_LIMIT"))
    assert result.status == "error"
    assert "RATE_LIMIT (HTTP 429)" in result.summary


def test_relevance_uses_labelled_sources_only():
    record = run(A, B, C, D)
    metrics = relevance([B, D], record, k=2)
    assert (metrics.found, metrics.recall_at_k, metrics.precision_at_k) == (1, 0.5, 0.5)
    assert metrics.reciprocal_rank == 0.5
    assert relevance([], record) is None
    assert relevance([A], run()).precision_at_k is None


def test_snapshot_report_explains_unavailable_pages():
    pages = [fetched(A, "text"), fetched(B, error="CONTENT_NOT_CACHED")]
    fetches = [f.model_copy(update={"metadata": {"snapshot_as_of": "2026-06-01"}}) for f in pages]
    result = evaluate(Expectations(expected_urls=[A]), run(A, fetches=fetches), "2026-06-01")
    assert [page.status for page in result.snapshot.pages] == ["available", "unavailable"]
    assert "no version" in result.snapshot.pages[1].reason
    assert "ranking is not" in result.snapshot.note
