from builders import A, B, C, fetched, page, run
from searchtrace_diagnosis import diagnose


def statements(report):
    return " ".join(item.statement for item in report.hypotheses)


def test_no_differences_gives_no_explanations():
    report = diagnose(run(A), run(A))
    assert "No differences" in report.summary
    assert report.hypotheses == []
    assert report.recommendations == []


def test_identical_request_points_to_the_search_side():
    report = diagnose(run(A, B), run(A, C))
    assert "request was identical" in statements(report)
    assert "normal variation" in statements(report)


def test_changed_request_is_only_a_possible_factor():
    one = diagnose(run(A, B), run(A, C, query="other"))
    assert "may have contributed" in statements(one)
    assert "Several settings" not in statements(one)
    two = diagnose(run(A, B), run(A, C, query="other", parameters={"type": "lite"}))
    assert "cannot be told apart" in statements(two)


def test_changed_request_without_changed_results_explains_nothing():
    assert diagnose(run(A), run(A, query="other")).hypotheses == []


def test_downstream_difference_needs_unchanged_evidence():
    same = diagnose(run(page(A, "x"), answer="1"), run(page(A, "x"), answer="2"))
    assert "Possible downstream generation difference" in statements(same)
    assert "not fully compared" not in statements(same)
    unknown = diagnose(run(A, answer="1"), run(A, answer="2"))
    assert "not fully compared" in statements(unknown)
    changed = diagnose(run(page(A, "x"), answer="1"), run(page(A, "y"), answer="2"))
    assert "downstream" not in statements(changed)


def test_mock_and_live_runs_are_not_explained_further():
    report = diagnose(run(A), run(B, data_source="live"))
    assert len(report.hypotheses) == 1
    assert "mock data" in statements(report)


def test_failed_search():
    report = diagnose(run(A), run(error="ValueError"))
    assert "One of the two searches failed" in report.summary
    assert report.hypotheses == []
    assert "API key" in report.recommendations[0].text


def test_every_statement_rests_on_an_observed_difference():
    report = diagnose(
        run(page(A, "1"), B, cited=[A], fetches=[fetched(A, "1")], application_version="1"),
        run(page(A, "2"), C, query="z", cited=["https://made.example/up"], answer="other",
            fetches=[fetched(A, error="TIMEOUT")], application_version="2"),
    )  # fmt: skip
    observed = {item.id for item in report.comparison.differences}
    assert len(report.hypotheses) == 5
    for item in [*report.hypotheses, *report.recommendations]:
        assert item.based_on
        assert set(item.based_on) <= observed
    assert "caused" not in statements(report)
