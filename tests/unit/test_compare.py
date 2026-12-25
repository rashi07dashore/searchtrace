import json

import pytest
from builders import A, B, C, D, fetched, page, run, text
from searchtrace_diagnosis import compare


def kinds(comparison):
    return [item.kind for item in comparison.differences]


def test_identical_runs():
    make = lambda: run(page(A, "x"), page(B, "y"), cited=[A], fetches=[fetched(A, "x")])  # noqa: E731
    result = compare(make(), make())
    assert result.differences == []
    assert result.limitations == []
    assert result.request_identical
    assert (result.metrics.overlap, result.metrics.shared_order_kept) == (1.0, True)
    assert result.answer == "same"


def test_added_and_dropped_sources():
    result = compare(run(A, B), run(A, C, D))
    states = {item.canonical_url: item.presence for item in result.sources}
    assert states == {A: "common", C: "added", D: "added", B: "dropped"}
    metrics = result.metrics
    assert (metrics.common, metrics.added, metrics.dropped) == (1, 2, 1)
    assert metrics.overlap == 0.25
    assert metrics.shared_order_kept is None
    assert kinds(result) == [
        "result_count_changed",
        "source_dropped",
        "source_added",
        "source_added",
        "domain_distribution_changed",
    ]


def test_rank_changes():
    result = compare(run(A, B, C), run(C, A, B))
    assert {item.canonical_url: item.rank_change for item in result.sources} == {A: -1, B: -1, C: 2}
    assert result.metrics.shared_order_kept is False
    assert kinds(result) == ["rank_changed"] * 3
    assert "moved up from rank 3 to 1" in result.differences[0].summary


def test_rank_shift_caused_only_by_a_dropped_source():
    result = compare(run(A, B, C), run(B, C))
    assert result.metrics.shared_order_kept is True


def test_query_and_nested_configuration():
    old = run(A, query="one", parameters={"type": "auto", "contents": {"text": {"max": 5}}})
    new = run(A, query="two", parameters={"type": "lite", "contents": {"text": True}})
    result = compare(old, new)
    assert not result.request_identical
    assert [(p.path, p.baseline, p.candidate) for p in result.parameters] == [
        ("contents.text", None, True),
        ("contents.text.max", 5, None),
        ("type", "auto", "lite"),
    ]
    assert kinds(result) == ["query_changed"] + ["parameter_changed"] * 3
    assert "from auto to lite" in result.differences[-1].summary


def test_true_and_one_are_different_values():
    result = compare(run(parameters={"x": True}), run(parameters={"x": 1}))
    assert [item.path for item in result.parameters] == ["x"]


def test_changed_content():
    result = compare(run(page(A, "old"), page(B, "b")), run(page(A, "newer"), page(B, "b")))
    assert {item.canonical_url: item.content for item in result.sources} == {
        A: "changed",
        B: "same",
    }
    (difference,) = result.differences
    assert difference.kind == "content_changed"
    assert [item.record for item in difference.evidence] == ["result", "result"]
    assert difference.evidence[0].value != difference.evidence[1].value


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (text("same page", '{"max":10}'), text("same page, longer", '{"max":20}')),
        (
            text("sentence", '{"query":"a"}', "highlights"),
            text("other", '{"query":"b"}', "highlights"),
        ),
        (text("page"), text("page", kind="highlights")),
    ],
)
def test_hashes_of_different_extractions_are_not_compared(before, after):
    result = compare(run(page(A, before)), run(page(A, after)))
    assert result.sources[0].content == "not_comparable"
    assert result.differences == []
    assert "different ways" in result.limitations[0]


def test_changed_highlights_are_not_called_changed_content():
    old, new = (page(A, text(value, kind="highlights")) for value in ("one", "two"))
    assert kinds(compare(run(old), run(new))) == ["highlights_changed"]


def test_missing_content_is_a_limitation_not_a_change():
    result = compare(run(page(A, "x")), run(A))
    assert result.sources[0].content == "not_captured"
    assert result.differences == []
    assert "cannot be ruled out" in result.limitations[0]


def test_empty_results():
    both = compare(run(), run())
    assert (both.differences, both.metrics.overlap) == ([], None)
    one = compare(run(A), run())
    assert (one.metrics.dropped, one.metrics.overlap) == (1, 0.0)


def test_duplicate_and_equivalent_urls_count_once():
    result = compare(run(A, B), run(A, f"{A}?utm_source=x#top", B))
    assert result.metrics.overlap == 1.0
    assert "source_added" not in kinds(result)
    assert "counted once" in " ".join(result.limitations)


def test_fetch_changes():
    result = compare(
        run(A, fetches=[fetched(A, "x"), fetched(B, error="TIMEOUT"), fetched(C, error="E")]),
        run(A, fetches=[fetched(A, error="TIMEOUT"), fetched(B, "y"), fetched(C, error="E")]),
    )
    assert kinds(result) == ["fetch_failed", "fetch_failed", "fetch_recovered"]
    first, second, _ = result.differences
    assert "succeeded in the baseline" in first.summary
    assert "failed in the baseline too" in second.summary
    assert len(first.evidence) == 2


def test_a_retried_fetch_counts_as_its_last_attempt():
    retried = run(A, fetches=[fetched(A, error="TIMEOUT"), fetched(A, "x")])
    assert compare(run(A, fetches=[fetched(A, "x")]), retried).differences == []


def test_failed_run_does_not_report_every_source_as_dropped():
    result = compare(run(A, B), run(error="ValueError"))
    assert kinds(result) == ["execution_failed"]
    assert "HTTP 429" in result.differences[0].summary
    assert result.sources == []
    assert result.metrics.overlap is None
    assert "were not compared" in result.limitations[0]


def test_citations():
    result = compare(run(A, B, cited=[A, B]), run(A, B, cited=[A, C]))
    assert kinds(result) == ["citation_dropped", "citation_added", "citation_not_retrieved"]
    fetched_only = compare(run(A, cited=[A]), run(A, cited=[A, C], fetches=[fetched(C, "x")]))
    assert "citation_not_retrieved" not in kinds(fetched_only)


def test_missing_answer_is_not_a_dropped_citation():
    result = compare(run(A, cited=[A]), run(A))
    assert result.differences == []
    assert result.answer == "not_captured"
    assert "answers and citations were not compared" in " ".join(result.limitations)


def test_versions_and_latency():
    result = compare(run(A, application_version="1"), run(A, duration_ms=350))
    assert kinds(result) == ["application_version_changed"]
    assert "from 1 to not recorded" in result.differences[0].summary
    assert result.latency.change_ms == 250


def test_output_is_deterministic_and_every_difference_has_real_evidence():
    old = run(page(A, "1"), B, query="x", cited=[A], fetches=[fetched(B, "z")])
    new = run(C, page(A, "2"), query="y", cited=[C], answer="z", fetches=[fetched(B, error="E")])
    result = compare(old, new)
    assert result.model_dump_json() == compare(old, new).model_dump_json()
    assert len({item.id for item in result.differences}) == len(result.differences)

    stored = {"baseline": old.model_dump_json(), "candidate": new.model_dump_json()}
    ids = {"baseline": old.id, "candidate": new.id}
    for difference in result.differences:
        for item in difference.evidence:
            assert item.execution_id == ids[item.side]
            assert str(item.record_id or item.execution_id) in stored[item.side]
            if isinstance(item.value, str):
                assert json.dumps(item.value) in stored[item.side]
