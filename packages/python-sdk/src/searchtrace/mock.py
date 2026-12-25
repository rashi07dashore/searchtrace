"""An offline stand-in for Exa over a small, fictional web.

``MockExa`` is the real exa-py client with only its network call replaced, so options are
validated and responses parsed by Exa's own code. All pages describe "Lumen", a library
that does not exist, on reserved ``.example`` domains. Its ranking is simple keyword
matching and says nothing about how Exa ranks.
"""

import json
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from importlib.resources import files
from typing import Any

from exa_py import Exa

from searchtrace.hashing import canonical_json, sha256_text
from searchtrace.urls import canonicalize_url, domain_matches, domain_of

BASELINE_DATE = "2026-06-01"
LATEST_DATE = "2026-12-01"
_SNAPSHOT_CONFLICTS = ("livecrawl", "livecrawlTimeout", "maxAgeHours", "subpages")
_STOP_WORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "did",
        "do",
        "for",
        "from",
        "how",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "the",
        "to",
        "what",
        "with",
    ]
)


class MockExa(Exa):
    """Search the fictional web as it was on ``world_date``."""

    searchtrace_data_source = "mock"

    def __init__(self, world_date: str = LATEST_DATE) -> None:
        super().__init__(api_key="mock-key")
        self.world_date = _date(world_date)
        text = files("searchtrace").joinpath("data/mock_pages.json").read_text(encoding="utf-8")
        self._pages: list[dict[str, Any]] = json.loads(text)["pages"]

    def request(
        self,
        endpoint: str,
        data: dict[str, Any] | str | None = None,
        method: str = "POST",
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout: float | None = None,
        extra_headers: Mapping[str, str | None] | None = None,
        extra_query: Mapping[str, Any] | None = None,
        extra_body: Mapping[str, Any] | None = None,
    ) -> Any:
        body = data if isinstance(data, dict) else {}
        if endpoint == "/search":
            payload = self._search(body)
        elif endpoint == "/contents":
            payload = self._contents(body)
        else:
            raise NotImplementedError(f"MockExa does not support {endpoint}")
        identity = canonical_json([endpoint, body, self.world_date.isoformat()])
        return {
            "requestId": f"mock-{sha256_text(identity)[:12]}",
            "costDollars": {"total": 0.0},
            **payload,
        }

    def _search(self, body: dict[str, Any]) -> dict[str, Any]:
        contents = body.get("contents") or {}
        cutoff = self._cutoff(contents)
        kind = body.get("type", "auto")
        if cutoff and kind not in ("auto", "lite"):
            raise _rejected(400, "INVALID_REQUEST", "snapshotAsOf needs type auto or lite")
        words = _words(body["query"])
        scored = []
        for page in self._pages:
            # Like Exa, a cutoff pins content but ranking uses the page as it is now.
            current, served = self._version(page, None), self._version(page, cutoff)
            if current is None or served is None or not self._allowed(page, body):
                continue
            title = len(words & _words(current["title"]))
            text = 0 if kind == "lite" else len(words & _words(current["text"]))
            score = 3 * title + text + current.get("boost", 0)
            if title + text:
                scored.append((-score, page["url"], page, served))
        scored.sort(key=lambda item: item[:2])
        limit = body.get("numResults", 10)
        return {
            "resolvedSearchType": "mock",
            "results": [
                self._result(page, served, contents, body["query"])
                for _, _, page, served in scored[:limit]
            ],
        }

    def _contents(self, body: dict[str, Any]) -> dict[str, Any]:
        cutoff = self._cutoff(body)
        pages = {canonicalize_url(page["url"]): page for page in self._pages}
        results, statuses = [], []
        for url in body["urls"]:
            page = pages.get(canonicalize_url(url))
            version = self._version(page, cutoff) if page else None
            tag = None
            if version is None:
                tag = ("CONTENT_NOT_CACHED", 404) if cutoff else ("CRAWL_NOT_FOUND", 404)
            elif not cutoff and version.get("fetch_error"):
                tag = ("CRAWL_TIMEOUT", 504)
            if tag or page is None or version is None:
                name, code = tag or ("CRAWL_NOT_FOUND", 404)
                error = {"tag": name, "httpStatusCode": code}
                statuses.append({"id": url, "status": "error", "error": error})
                continue
            results.append(self._result(page, version, body, "") | {"id": url, "url": url})
            statuses.append({"id": url, "status": "success", "source": "cached"})
        return {"results": results, "statuses": statuses}

    def _cutoff(self, contents: dict[str, Any]) -> datetime | None:
        value = contents.get("snapshotAsOf")
        if value is None:
            return None
        if any(name in contents for name in _SNAPSHOT_CONFLICTS):
            raise _rejected(400, "INVALID_REQUEST", "option not allowed with snapshotAsOf")
        return _date(value)

    def _version(self, page: dict[str, Any], cutoff: datetime | None) -> dict[str, Any] | None:
        """The newest version stored by the cutoff, or by the world's date."""
        until = min(cutoff, self.world_date) if cutoff else self.world_date
        stored = [item for item in page["versions"] if _date(item["stored_at"]) <= until]
        if not stored or (cutoff is None and stored[-1].get("removed")):
            return None
        version: dict[str, Any] = stored[-1]
        return None if version.get("removed") else version

    def _allowed(self, page: dict[str, Any], body: dict[str, Any]) -> bool:
        domain = domain_of(page["url"])
        include, exclude = body.get("includeDomains"), body.get("excludeDomains") or []
        if include and not any(domain_matches(domain, item) for item in include):
            return False
        if any(domain_matches(domain, item) for item in exclude):
            return False
        after, before = body.get("startPublishedDate"), body.get("endPublishedDate")
        published = _date(page["published"])
        return not (after and published < _date(after)) and not (
            before and published > _date(before)
        )

    def _result(
        self, page: dict[str, Any], version: dict[str, Any], contents: dict[str, Any], query: str
    ) -> dict[str, Any]:
        result = {
            "id": page["url"],
            "url": page["url"],
            "title": version["title"],
            "publishedDate": f"{page['published']}T00:00:00.000Z",
        }
        if options := contents.get("text"):
            limit = options.get("maxCharacters") if isinstance(options, dict) else None
            result["text"] = version["text"][:limit]
        if contents.get("highlights"):
            words = _words(query)
            sentences = re.split(r"(?<=[.!?])\s+", version["text"])
            matching = [item for item in sentences if words & _words(item)]
            result["highlights"] = (matching or sentences)[:2]
        return result


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower())) - _STOP_WORDS


def _date(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _rejected(status: int, tag: str, message: str) -> ValueError:
    # The same exception and wording exa-py uses for an HTTP error.
    detail = json.dumps({"tag": tag, "error": message})
    return ValueError(f"Request failed with status code {status}: {detail}")
