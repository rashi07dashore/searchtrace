from uuid import uuid4

OLD, NEW = {"world": "2026-06-01"}, {"world": "2026-12-01"}
MIGRATION = "https://docs.lumen.example/migration/v2"
CLIENT = "https://docs.lumen.example/client"


def test_compare_finds_what_changed_in_the_mock_web(api, capture):
    old, new = capture({**OLD, "fetch": [CLIENT]}, {**NEW, "fetch": [CLIENT]})
    body = {"baseline_execution_id": str(old.id), "candidate_execution_id": str(new.id)}
    response = api.post("/api/v1/executions/compare", json=body)
    assert response.status_code == 200
    comparison = response.json()["comparison"]
    assert comparison["request_identical"] is True
    sources = {item["canonical_url"]: item for item in comparison["sources"]}
    assert sources["https://code.example/lumen/releases/tag/v2.0.0"]["presence"] == "dropped"
    assert sources["https://aggregator.example/best-http-libraries"]["presence"] == "added"
    assert sources["https://blog.example/lumen-v2-upgrade"]["rank_change"] > 0
    assert sources[MIGRATION]["content"] == "changed"
    assert comparison["fetches"][0]["candidate_error"] == "CRAWL_TIMEOUT"
    assert api.get("/api/v1/investigations").json()["total"] == 0


def test_investigation_is_stored_and_listed(api, capture):
    old, new = capture(OLD, NEW, project="one")
    capture(OLD, project="two")
    created = api.post(
        "/api/v1/investigations",
        json={
            "baseline_execution_id": str(old.id),
            "failed_execution_id": str(new.id),
            "failure_type": "missing_source",
            "description": " The release notes are gone. ",
        },
    )
    assert created.status_code == 201, created.text
    detail = created.json()
    assert detail == api.get(f"/api/v1/investigations/{detail['id']}").json()
    assert detail["description"] == "The release notes are gone."
    assert detail["failed"]["id"] == str(new.id)
    assert detail["difference_count"] == len(detail["report"]["comparison"]["differences"]) > 0
    assert detail["report"]["hypotheses"][0]["based_on"]

    projects = {p["name"]: p["id"] for p in api.get("/api/v1/projects").json()["items"]}
    for name, count in (("one", 1), ("two", 0)):
        params = {"project_id": projects[name]}
        assert api.get("/api/v1/investigations", params=params).json()["total"] == count
        overview = api.get("/api/v1/overview", params=params).json()
        assert overview["investigation_count"] == len(overview["recent_investigations"]) == count


def test_invalid_pairs(api, capture):
    (one,) = capture({}, project="one")
    (two,) = capture({}, project="two")
    for other, status, code in (
        (one.id, 422, "same_execution"),
        (two.id, 422, "different_projects"),
        (uuid4(), 404, "not_found"),
    ):
        for path, name in (
            ("/api/v1/executions/compare", "candidate_execution_id"),
            ("/api/v1/investigations", "failed_execution_id"),
        ):
            body = {"baseline_execution_id": str(one.id), name: str(other)}
            response = api.post(path, json=body)
            assert (response.status_code, response.json()["error"]["code"]) == (status, code)
    assert api.get(f"/api/v1/investigations/{uuid4()}").status_code == 404
