"""Compare two executions field by field.

Every ``Difference`` states only what the two records show and cites the values.
Causes are not discussed here; see ``report``.
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any, Literal

from searchtrace.models import ExecutionRecord, FetchRecord, Fingerprint, ResultRecord
from searchtrace.urls import domain_of

from searchtrace_diagnosis.comparison import (
    CitationChange,
    Comparison,
    ContentState,
    Difference,
    DifferenceKind,
    DomainChange,
    Evidence,
    FetchChange,
    Latency,
    ParameterChange,
    Presence,
    Side,
    SourceChange,
    SourceMetrics,
)

_MISSING = object()

LABELS: dict[DifferenceKind, str] = {
    "data_source_changed": "Different data sources",
    "query_changed": "Confirmed query difference",
    "parameter_changed": "Confirmed configuration difference",
    "application_version_changed": "Confirmed application version difference",
    "execution_failed": "Search failed",
    "result_count_changed": "Observed result count difference",
    "source_dropped": "Observed source-set difference",
    "source_added": "Observed source-set difference",
    "rank_changed": "Observed rank movement",
    "domain_distribution_changed": "Observed domain difference",
    "content_changed": "Content changed",
    "highlights_changed": "Highlights changed",
    "fetch_failed": "Fetch failed",
    "fetch_recovered": "Fetch no longer fails",
    "citation_dropped": "Citation changed",
    "citation_added": "Citation changed",
    "citation_not_retrieved": "Cited page was not retrieved",
    "answer_changed": "Answer changed",
}


class _Run:
    """One execution, indexed by canonical URL."""

    def __init__(self, record: ExecutionRecord, side: Side) -> None:
        self.record = record
        self.side = side
        self.searched = record.snapshot is not None
        self.results: dict[str, ResultRecord] = {}
        self.duplicates = 0
        for item in record.snapshot.results if record.snapshot else []:
            if item.canonical_url in self.results:
                self.duplicates += 1  # the best rank counts
            else:
                self.results[item.canonical_url] = item
        # A later fetch of the same page replaces an earlier one, as with a retry.
        self.fetches: dict[str, FetchRecord] = {f.canonical_url: f for f in record.fetches}
        self.citations = {c.canonical_url: c for c in reversed(record.citations)}

    def retrieved(self, url: str) -> bool:
        fetch = self.fetches.get(url)
        return url in self.results or (fetch is not None and fetch.status == "success")

    def fingerprints(self, url: str) -> dict[tuple[str, str], tuple[Fingerprint, Evidence]]:
        """Captured content of a page, keyed by what was hashed and how."""
        found: dict[tuple[str, str], tuple[Fingerprint, Evidence]] = {}
        pages: list[tuple[Literal["result", "fetch"], ResultRecord | FetchRecord | None]] = [
            ("result", self.results.get(url)),
            ("fetch", self.fetches.get(url)),
        ]
        for record, page in pages:
            if page is not None and page.fingerprint is not None:
                item = page.fingerprint
                evidence = self.cite(record, "content_hash", item.content_hash, page.id)
                found[item.kind, item.extraction] = (item, evidence)
        return found

    def cite(self, record: Any, field: str, value: Any, record_id: Any = None) -> Evidence:
        return Evidence(
            side=self.side,
            execution_id=self.record.id,
            record=record,
            record_id=record_id,
            field=field,
            value=value,
        )


class _Differences:
    def __init__(self) -> None:
        self.items: list[Difference] = []
        self._count: Counter[str] = Counter()

    def add(self, kind: DifferenceKind, summary: str, *evidence: Evidence) -> None:
        self._count[kind] += 1
        self.items.append(
            Difference(
                id=f"{kind}:{self._count[kind]}",
                kind=kind,
                label=LABELS[kind],
                summary=summary,
                evidence=list(evidence),
            )
        )


def compare(baseline: ExecutionRecord, candidate: ExecutionRecord) -> Comparison:
    """Compare ``candidate`` with ``baseline``. The same inputs always give the same output."""
    old, new = _Run(baseline, "baseline"), _Run(candidate, "candidate")
    found = _Differences()
    limitations: list[str] = []

    if baseline.data_source != candidate.data_source:
        found.add(
            "data_source_changed",
            f"The baseline used {baseline.data_source} data and the other run used "
            f"{candidate.data_source} data.",
            old.cite("execution", "data_source", baseline.data_source),
            new.cite("execution", "data_source", candidate.data_source),
        )
    parameters = _compare_request(old, new, found)
    _compare_outcome(old, new, found, limitations)

    both_searched = old.searched and new.searched
    content = {
        url: _compare_content(url, old, new, found)
        for url in _ordered(old.results, new.results, old.fetches, new.fetches)
    }
    sources = _compare_sources(old, new, content, found) if both_searched else []
    domains = _compare_domains(old, new, found) if both_searched else []
    fetches = _compare_fetches(old, new, content, found)
    citations = _compare_citations(old, new, found)
    answer = _compare_answer(old, new, found)

    limitations += _limitations(old, new, content.values(), bool(citations), answer)
    return Comparison(
        baseline_id=baseline.id,
        candidate_id=candidate.id,
        request_identical=baseline.query == candidate.query and not parameters,
        baseline_query=baseline.query,
        candidate_query=candidate.query,
        parameters=parameters,
        sources=sources,
        domains=domains,
        fetches=fetches,
        citations=citations,
        answer=answer,
        metrics=_metrics(old, new, sources),
        latency=Latency(
            baseline_ms=baseline.duration_ms,
            candidate_ms=candidate.duration_ms,
            change_ms=candidate.duration_ms - baseline.duration_ms,
        ),
        differences=_in_reading_order(found.items),
        limitations=limitations,
    )


def _in_reading_order(items: list[Difference]) -> list[Difference]:
    order = {kind: position for position, kind in enumerate(LABELS)}
    return sorted(items, key=lambda item: order[item.kind])


def _ordered(*groups: Iterable[str]) -> list[str]:
    """Unique values in order of first appearance."""
    return list(dict.fromkeys(url for group in groups for url in group))


def _flatten(value: Any, path: str = "") -> dict[str, Any]:
    if isinstance(value, Mapping) and value:
        flat: dict[str, Any] = {}
        for key, item in value.items():
            flat |= _flatten(item, f"{path}.{key}" if path else str(key))
        return flat
    return {path: value}


def _compare_request(old: _Run, new: _Run, found: _Differences) -> list[ParameterChange]:
    if old.record.query != new.record.query:
        found.add(
            "query_changed",
            f'The query changed from "{old.record.query}" to "{new.record.query}".',
            old.cite("request", "query", old.record.query),
            new.cite("request", "query", new.record.query),
        )
    before = _flatten(old.record.parameters) if old.record.parameters else {}
    after = _flatten(new.record.parameters) if new.record.parameters else {}
    changes = []
    for path in sorted(before.keys() | after.keys()):
        a, b = before.get(path, _MISSING), after.get(path, _MISSING)
        if a == b and type(a) is type(b):
            continue
        change = ParameterChange(
            path=path,
            baseline=None if a is _MISSING else a,
            candidate=None if b is _MISSING else b,
        )
        changes.append(change)
        found.add(
            "parameter_changed",
            f"{path} changed from {_show(a)} to {_show(b)}.",
            old.cite("request", f"parameters.{path}", change.baseline),
            new.cite("request", f"parameters.{path}", change.candidate),
        )
    versions = (old.record.application_version, new.record.application_version)
    if versions[0] != versions[1]:
        found.add(
            "application_version_changed",
            f"The application version changed from {versions[0] or 'not recorded'} "
            f"to {versions[1] or 'not recorded'}.",
            old.cite("execution", "application_version", versions[0]),
            new.cite("execution", "application_version", versions[1]),
        )
    return changes


def _show(value: Any) -> str:
    if value is _MISSING:
        return "not set"
    if isinstance(value, list):
        return ", ".join(str(item) for item in value) or "an empty list"
    return str(value)


def _compare_outcome(old: _Run, new: _Run, found: _Differences, limitations: list[str]) -> None:
    for run, name in ((old, "baseline"), (new, "other")):
        error = run.record.error
        if error is not None:
            status = f" (HTTP {error.http_status})" if error.http_status else ""
            found.add(
                "execution_failed",
                f"The {name} run's search failed with {error.type}{status}.",
                run.cite("execution", "error", error.model_dump()),
            )
        if not run.searched:
            limitations.append(
                f"The {name} run has no search results, so sources, ranks and domains "
                "were not compared."
            )


def _compare_content(url: str, old: _Run, new: _Run, found: _Differences) -> ContentState:
    before, after = old.fingerprints(url), new.fingerprints(url)
    if not before or not after:
        return "not_captured"
    shared = [key for key in before if key in after]
    if not shared:
        return "not_comparable"
    state: ContentState = "same"
    reported = set()
    for key in shared:
        (a, a_evidence), (b, b_evidence) = before[key], after[key]
        if a.content_hash == b.content_hash:
            continue
        state = "changed"
        if a.kind in reported:
            continue
        reported.add(a.kind)
        kind: DifferenceKind = "content_changed" if a.kind == "text" else "highlights_changed"
        what = "text of" if a.kind == "text" else "highlights returned for"
        found.add(
            kind,
            f"The {what} {url} differs ({a.content_length} characters before, "
            f"{b.content_length} after).",
            a_evidence,
            b_evidence,
        )
    return state


def _compare_sources(
    old: _Run, new: _Run, content: Mapping[str, ContentState], found: _Differences
) -> list[SourceChange]:
    if len(old.results) != len(new.results):
        assert old.record.snapshot is not None  # noqa: S101 - both runs searched
        assert new.record.snapshot is not None  # noqa: S101
        found.add(
            "result_count_changed",
            f"The number of sources changed from {len(old.results)} to {len(new.results)}.",
            old.cite("snapshot", "result_count", len(old.results), old.record.snapshot.id),
            new.cite("snapshot", "result_count", len(new.results), new.record.snapshot.id),
        )
    changes = []
    for url in _ordered(new.results, old.results):
        before, after = old.results.get(url), new.results.get(url)
        page = after or before
        assert page is not None  # noqa: S101 - the URL came from one of them
        presence: Presence = "common"
        moved = None
        if after is None and before is not None:
            presence = "dropped"
            found.add(
                "source_dropped",
                f"{url} was rank {before.rank} and is no longer in the results.",
                old.cite("result", "rank", before.rank, before.id),
            )
        elif before is None and after is not None:
            presence = "added"
            found.add(
                "source_added",
                f"{url} is new, at rank {after.rank}.",
                new.cite("result", "rank", after.rank, after.id),
            )
        elif before is not None and after is not None:
            moved = before.rank - after.rank
            if moved:
                found.add(
                    "rank_changed",
                    f"{url} moved {'up' if moved > 0 else 'down'} from rank {before.rank} "
                    f"to {after.rank}.",
                    old.cite("result", "rank", before.rank, before.id),
                    new.cite("result", "rank", after.rank, after.id),
                )
        changes.append(
            SourceChange(
                canonical_url=url,
                domain=page.domain,
                title=page.title,
                presence=presence,
                baseline_rank=before.rank if before else None,
                candidate_rank=after.rank if after else None,
                rank_change=moved,
                content=content[url],
            )
        )
    return changes


def _compare_domains(old: _Run, new: _Run, found: _Differences) -> list[DomainChange]:
    before = Counter(item.domain for item in old.results.values())
    after = Counter(item.domain for item in new.results.values())
    changes = [
        DomainChange(domain=name, baseline_count=before[name], candidate_count=after[name])
        for name in sorted(before.keys() | after.keys(), key=lambda n: (-before[n], -after[n], n))
    ]
    changed = [item for item in changes if item.baseline_count != item.candidate_count]
    if changed:
        listed = "; ".join(
            f"{item.domain or 'unknown'} {item.baseline_count} to {item.candidate_count}"
            for item in changed
        )
        found.add(
            "domain_distribution_changed",
            f"Results per domain changed: {listed}.",
            old.cite("snapshot", "domains", dict(sorted(before.items()))),
            new.cite("snapshot", "domains", dict(sorted(after.items()))),
        )
    return changes


def _compare_fetches(
    old: _Run, new: _Run, content: Mapping[str, ContentState], found: _Differences
) -> list[FetchChange]:
    changes = []
    for url in _ordered(new.fetches, old.fetches):
        before, after = old.fetches.get(url), new.fetches.get(url)
        evidence = [
            run.cite("fetch", "status", item.status, item.id)
            for run, item in ((old, before), (new, after))
            if item is not None
        ]
        error = after.error if after else None
        if after is not None and after.status == "error":
            if before is not None and before.status == "error":
                context = "It failed in the baseline too."
            elif before is not None:
                context = "It succeeded in the baseline."
            else:
                context = "The baseline did not fetch it."
            reason = error.type if error else "an unknown error"
            found.add("fetch_failed", f"Fetching {url} failed with {reason}. {context}", *evidence)
        elif before is not None and before.status == "error" and after is not None:
            found.add("fetch_recovered", f"Fetching {url} failed before and now works.", *evidence)
        changes.append(
            FetchChange(
                canonical_url=url,
                baseline=before.status if before else None,
                candidate=after.status if after else None,
                candidate_error=error.type if error else None,
                content=content[url],
            )
        )
    return changes


def _compare_citations(old: _Run, new: _Run, found: _Differences) -> list[CitationChange]:
    changes = []
    # Without an answer there is nothing to say about missing citations.
    comparable = old.record.answer is not None and new.record.answer is not None
    for url in sorted(old.citations.keys() | new.citations.keys()):
        before, after = old.citations.get(url), new.citations.get(url)
        presence: Presence = (
            "common" if before and after else "added" if after is not None else "dropped"
        )
        if comparable and before is not None and after is None:
            found.add(
                "citation_dropped",
                f"{url} was cited before and is not cited now.",
                old.cite("citation", "url", before.original_url, before.id),
            )
        elif comparable and before is None and after is not None:
            found.add(
                "citation_added",
                f"{url} is a new citation.",
                new.cite("citation", "url", after.original_url, after.id),
            )
        retrieved = new.retrieved(url)
        if after is not None and not retrieved:
            found.add(
                "citation_not_retrieved",
                f"{url} is cited, but this run's search and fetches did not return it.",
                new.cite("citation", "url", after.original_url, after.id),
            )
        changes.append(
            CitationChange(canonical_url=url, presence=presence, retrieved_by_candidate=retrieved)
        )
    return changes


def _compare_answer(
    old: _Run, new: _Run, found: _Differences
) -> Literal["same", "changed", "not_captured"]:
    before, after = old.record.answer, new.record.answer
    if before is None or after is None:
        return "not_captured"
    if before.content_hash == after.content_hash:
        return "same"
    found.add(
        "answer_changed",
        "The final answer's text differs.",
        old.cite("answer", "content_hash", before.content_hash),
        new.cite("answer", "content_hash", after.content_hash),
    )
    return "changed"


def _metrics(old: _Run, new: _Run, sources: list[SourceChange]) -> SourceMetrics:
    count = Counter(item.presence for item in sources)
    shared = [item for item in sources if item.presence == "common"]
    by_baseline = sorted(shared, key=lambda item: item.baseline_rank or 0)
    by_candidate = sorted(shared, key=lambda item: item.candidate_rank or 0)
    return SourceMetrics(
        baseline_count=len(old.results),
        candidate_count=len(new.results),
        common=count["common"],
        added=count["added"],
        dropped=count["dropped"],
        overlap=count["common"] / len(sources) if sources else None,
        shared_order_kept=by_baseline == by_candidate if len(shared) > 1 else None,
    )


def _limitations(
    old: _Run,
    new: _Run,
    content: Iterable[ContentState],
    has_citations: bool,
    answer: Literal["same", "changed", "not_captured"],
) -> list[str]:
    notes = []
    states = Counter(content)
    if states["not_captured"]:
        notes.append(
            f"Content was not captured in both runs for {_pages(states['not_captured'])}, "
            "so changes to it cannot be ruled out."
        )
    if states["not_comparable"]:
        notes.append(
            f"The runs captured {_pages(states['not_comparable'])} in different ways, "
            "so the hashes cannot be compared."
        )
    if old.duplicates or new.duplicates:
        notes.append(
            f"Repeated URLs were counted once, at their best rank (baseline "
            f"{old.duplicates}, other run {new.duplicates})."
        )
    if answer == "not_captured":
        missing = "Answers were not recorded in both runs, so they were not compared."
        if has_citations:
            missing = missing.replace("so they", "so answers and citations")
        notes.append(missing)
    if unknown := [run for run in (old, new) if any(not domain_of(u) for u in run.results)]:
        names = " and ".join("baseline" if r.side == "baseline" else "other run" for r in unknown)
        notes.append(f"Some results in the {names} have no usable URL.")
    return notes


def _pages(count: int) -> str:
    return "1 page" if count == 1 else f"{count} pages"
