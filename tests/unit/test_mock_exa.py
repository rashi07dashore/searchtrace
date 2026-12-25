import pytest
from searchtrace import MockExa

OLD, NEW = "2026-06-01", "2026-12-01"
QUERY = "Lumen v2 migration API changes"
MIGRATION = "https://docs.lumen.example/migration/v2"
RELEASE = "https://code.example/lumen/releases/tag/v2.0.0"


def urls(response):
    return [item.url for item in response.results]


def test_is_deterministic_and_changes_with_the_world_date():
    old = urls(MockExa(OLD).search(QUERY))
    assert old == urls(MockExa(OLD).search(QUERY))
    assert old != urls(MockExa(NEW).search(QUERY))
    assert RELEASE in old
    assert RELEASE not in urls(MockExa(NEW).search(QUERY))


def test_filters_and_limits():
    exa = MockExa(NEW)
    assert len(exa.search(QUERY, num_results=2).results) == 2
    only = urls(exa.search(QUERY, include_domains=["lumen.example"]))
    assert only
    assert all("docs.lumen.example" in url for url in only)
    assert not any("blog" in u for u in urls(exa.search(QUERY, exclude_domains=["blog.example"])))
    assert exa.search("zebra").results == []


def test_uses_exa_py_validation():
    with pytest.raises(ValueError, match="num_results"):
        MockExa().search(QUERY, num_results="five")


def test_snapshot_pins_content_but_not_ranking():
    exa = MockExa(NEW)
    live = exa.search(QUERY, contents={"text": True})
    pinned = exa.search(QUERY, contents={"text": True, "snapshot_as_of": OLD})
    text = {item.url: item.text for item in pinned.results}
    assert "in seconds" in text[MIGRATION]
    assert "in milliseconds" in {item.url: item.text for item in live.results}[MIGRATION]
    # Pages with no version yet are left out; the rest keep today's order.
    assert urls(pinned)[0] == "https://blog.example/lumen-v2-upgrade"
    assert "https://aggregator.example/best-http-libraries" not in text


def test_snapshot_restrictions_match_exa():
    exa = MockExa()
    with pytest.raises(ValueError, match="status code 400"):
        exa.search(QUERY, type="deep", contents={"text": True, "snapshot_as_of": OLD})
    with pytest.raises(ValueError, match="status code 400"):
        exa.get_contents([MIGRATION], text=True, snapshot_as_of=OLD, max_age_hours=0)


def test_contents_statuses():
    exa = MockExa(NEW)
    response = exa.get_contents(
        [MIGRATION, "https://docs.lumen.example/client", "https://nowhere.example/"], text=True
    )
    tags = [item.error.tag if item.error else None for item in response.statuses]
    assert tags == [None, "CRAWL_TIMEOUT", "CRAWL_NOT_FOUND"]
    missing = exa.get_contents([MIGRATION], text=True, snapshot_as_of="2026-01-01")
    assert missing.results == []
    assert missing.statuses[0].error.tag == "CONTENT_NOT_CACHED"
