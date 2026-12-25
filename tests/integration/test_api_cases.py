import logging

import pytest

OLD, NEW = {"world": "2026-06-01"}, {"world": "2026-12-01"}
API = "/api/v1"
MIGRATION = "https://docs.lumen.example/migration/v2"
RELEASE = "https://code.example/lumen/releases/tag/v2.0.0"
FORUM = "https://forum.example/t/lumen-timeout-units?id=88"
SPAM = "aggregator.example"


@pytest.fixture
def investigation(api, capture):
    old, new = capture(OLD, NEW)
    body = {"baseline_execution_id": str(old.id), "failed_execution_id": str(new.id)}
    return api.post(f"{API}/investigations", json=body).json()


@pytest.fixture
def make_case(api, investigation):
    def make(**fields):
        body = {"name": "case", "failure_report_id": investigation["id"], **fields}
        response = api.post(f"{API}/reproduction-cases", json=body)
        assert response.status_code == 201, response.text
        return response.json()

    return make


def run(api, case, **overrides):
    url = f"{API}/reproduction-cases/{case['id']}/run"
    response = api.post(url, json={"overrides": overrides} if overrides else {})
    assert response.status_code == 201, response.text
    return response.json()


def error(response, status, code):
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code
    return response.json()["error"]["message"]


def test_a_case_fails_until_the_fix_is_applied(api, make_case):
    case = make_case(excluded_domains=[SPAM], expected_urls=[MIGRATION], thresholds={"top_k": 3})
    assert (case["data_source"], case["run_count"], case["last_status"]) == ("mock", 0, None)
    assert case["query"] == "Lumen v2 migration API changes"

    failed = run(api, case)
    assert failed["status"] == "failed"
    assert {c["name"]: c["status"] for c in failed["result"]["checks"]} == {
        "expected_sources": "passed",
        "excluded_domains": "failed",
    }
    fixed = run(api, case, parameters={"exclude_domains": [SPAM]})
    assert fixed["status"] == "passed"
    assert fixed["overrides"]["parameters"] == {"exclude_domains": [SPAM]}

    detail = api.get(f"{API}/reproduction-cases/{case['id']}").json()
    assert [item["status"] for item in detail["runs"]] == ["passed", "failed"]
    assert detail["search_parameters"] == case["search_parameters"]
    assert api.get(f"{API}/reproduction-runs/{fixed['id']}").json() == fixed
    execution = api.get(f"{API}/executions/{fixed['execution_id']}").json()
    assert execution["record"]["parameters"]["exclude_domains"] == [SPAM]

    listed = api.get(f"{API}/reproduction-cases").json()["items"][0]
    assert (listed["run_count"], listed["last_status"]) == (2, "failed")
    overview = api.get(f"{API}/overview").json()
    assert overview["case_count"] == 1
    assert [item["id"] for item in overview["recent_runs"]] == [fixed["id"], failed["id"]]


def test_a_cutoff_pins_content_and_reports_missing_versions(api, make_case):
    case = make_case(expected_urls=[MIGRATION, FORUM], snapshot_as_of="2026-06-01")
    result = run(api, case)
    pages = {page["url"]: page for page in result["result"]["snapshot"]["pages"]}
    assert pages[MIGRATION]["status"] == "available"
    assert "no version" in pages[FORUM]["reason"]
    assert "ranking is not" in result["result"]["snapshot"]["note"]

    record = api.get(f"{API}/executions/{result['execution_id']}").json()["record"]
    assert record["parameters"]["contents"]["snapshot_as_of"] == "2026-06-01"
    # The page is served as it was, so its text matches the old capture and not the new one.
    old, new = (
        api.get(f"{API}/executions/{item['id']}").json()["record"]
        for item in sorted(
            api.get(f"{API}/executions?q=migration").json()["items"], key=lambda i: i["started_at"]
        )[:2]
    )

    def content(item):
        rows = item["snapshot"]["results"]
        return next(r["fingerprint"] for r in rows if r["canonical_url"] == MIGRATION)

    assert content(record)["content_hash"] == content(old)["content_hash"]
    assert content(record)["content_hash"] != content(new)["content_hash"]


@pytest.mark.parametrize(
    ("fields", "words"),
    [
        ({"snapshot_as_of": "soon"}, "ISO 8601"),
        ({"snapshot_as_of": "2999-01-01"}, "past"),
        ({"snapshot_as_of": "2026-06-01", "search_parameters": {"type": "deep"}}, "auto and lite"),
        (
            {
                "snapshot_as_of": "2026-06-01",
                "search_parameters": {"contents": {"text": True, "livecrawl": "always"}},
            },
            "livecrawl",
        ),
    ],
)
def test_unsupported_cutoffs_are_refused(api, investigation, fields, words):
    body = {"name": "c", "failure_report_id": investigation["id"], "expected_urls": [MIGRATION]}
    response = api.post(f"{API}/reproduction-cases", json={**body, **fields})
    assert words in error(response, 422, "invalid_snapshot")


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"expected_urls": ["ftp://a.example"]},
        {"expected_domains": ["https://a.example/x"]},
        {"expected_urls": [MIGRATION], "thresholds": {"min_expected_sources": 2}},
        {"thresholds": {"min_results": 5, "max_results": 1}},
    ],
)
def test_invalid_expectations_are_refused(api, investigation, fields):
    body = {"name": "c", "failure_report_id": investigation["id"], **fields}
    assert api.post(f"{API}/reproduction-cases", json=body).status_code == 422


def test_unknown_parameters_are_refused(api, make_case):
    case = make_case(expected_urls=[MIGRATION])
    url = f"{API}/reproduction-cases/{case['id']}/run"
    body = {"overrides": {"parameters": {"api_key": "x"}}}
    assert "api_key" in error(api.post(url, json=body), 422, "invalid_parameters")
    # Only JSON is accepted, so another site cannot start paid searches with a form.
    assert api.post(url, content="{}", headers={"content-type": "text/plain"}).status_code == 422


def test_an_agent_run_can_be_checked_with_its_citations(api, capture, make_case):
    case = make_case(required_citations=[RELEASE])
    good, bad = capture({**OLD, "cite": [RELEASE]}, {**NEW, "cite": [MIGRATION]})
    url = f"{API}/reproduction-cases/{case['id']}/check"
    for record, status in ((good, "passed"), (bad, "failed")):
        response = api.post(url, json={"execution_id": str(record.id)})
        assert (response.status_code, response.json()["status"]) == (201, status)
    (other,) = capture(OLD, project="other")
    error(api.post(url, json={"execution_id": str(other.id)}), 422, "different_projects")


def live_case(api):
    project = api.post(f"{API}/projects", json={"name": "live"}).json()
    body = {
        "name": "live",
        "project_id": project["id"],
        "query": "q",
        "data_source": "live",
        "expected_urls": ["https://a.example/"],
    }
    response = api.post(f"{API}/reproduction-cases", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def test_live_runs_need_a_key(api):
    case = live_case(api)
    response = api.post(f"{API}/reproduction-cases/{case['id']}/run", json={})
    assert "EXA_API_KEY" in error(response, 409, "exa_key_missing")
    assert api.get(f"{API}/executions").json()["total"] == 0


def test_a_plan_without_snapshot_is_explained_without_a_fallback(
    make_api, stub_exa, fake_key, caplog
):
    from exa_py import Exa

    caplog.set_level(logging.DEBUG)
    api = make_api(exa_api_key=fake_key)
    api.app.state.make_exa = lambda _: Exa(api_key=fake_key, base_url=stub_exa.url)
    project = api.post(f"{API}/projects", json={"name": "live"}).json()
    body = {
        "name": "live",
        "project_id": project["id"],
        "query": "q",
        "data_source": "live",
        "expected_urls": ["https://a.example/"],
        "snapshot_as_of": "2026-06-01",
    }
    case = api.post(f"{API}/reproduction-cases", json=body).json()
    stub_exa.replies.append((403, {"tag": "SNAPSHOT_NOT_ON_PLAN", "error": "Upgrade"}))
    result = run(api, case)
    assert result["status"] == "error"
    assert "plan does not include Snapshot" in result["result"]["summary"]
    assert "Current content was not used" in result["result"]["summary"]
    ((path, sent),) = stub_exa.requests
    assert path == "/search"
    assert sent["contents"]["snapshotAsOf"] == "2026-06-01"
    assert fake_key not in caplog.text + api.get(f"{API}/executions").text


def test_experiment_compares_variants_with_the_control(api, capture):
    (source,) = capture(NEW)
    body = {
        "name": "Fix the spam",
        "execution_id": str(source.id),
        "relevant_urls": [MIGRATION, RELEASE],
        "variants": [
            {"name": "Repeat"},
            {"name": "No spam", "overrides": {"parameters": {"exclude_domains": [SPAM]}}},
            {
                "name": "Two changes",
                "overrides": {"query": "Lumen quickstart", "parameters": {"num_results": 2}},
            },
        ],
    }
    response = api.post(f"{API}/experiments", json=body)
    assert response.status_code == 201, response.text
    detail = response.json()
    assert detail == api.get(f"{API}/experiments/{detail['id']}").json()
    control, repeat, no_spam, two = detail["variants"]
    assert control["comparison"] is None
    assert repeat["changed_settings"] == []
    assert repeat["comparison"]["metrics"]["overlap"] == 1
    assert no_spam["changed_settings"] == ["exclude_domains"]
    assert no_spam["comparison"]["metrics"]["dropped"] == 1
    assert two["changed_settings"] == ["query", "num_results"]
    assert control["relevance"]["labelled"] == 2
    assert "more than one setting" in detail["notes"][0]
    listed = api.get(f"{API}/experiments").json()
    assert (listed["total"], listed["items"][0]["variant_count"]) == (1, 3)


def test_a_failed_variant_does_not_lose_the_others(api, capture, monkeypatch):
    (source,) = capture(NEW)
    bad = {"contents": {"text": True, "livecrawl": "always", "max_age_hours": 1}}
    from searchtrace import MockExa

    search = MockExa._search

    def failing(self, body):
        if "livecrawl" in body["contents"]:
            raise ValueError("Request failed with status code 400: {}")
        return search(self, body)

    monkeypatch.setattr(MockExa, "_search", failing)
    body = {
        "name": "e",
        "execution_id": str(source.id),
        "variants": [{"name": "bad", "overrides": {"parameters": bad}}, {"name": "good"}],
    }
    detail = api.post(f"{API}/experiments", json=body).json()
    assert [item["status"] for item in detail["variants"]] == ["success", "error", "success"]


@pytest.mark.parametrize("path", ["reproduction-cases", "reproduction-runs", "experiments"])
def test_missing_records(api, path):
    response = api.get(f"{API}/{path}/00000000-0000-0000-0000-000000000000")
    error(response, 404, "not_found")
