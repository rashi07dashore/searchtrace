"""Check an execution against expectations, and measure it against labelled sources."""

from typing import Literal

from pydantic import Field
from searchtrace.models import ExecutionRecord, ResultRecord
from searchtrace.urls import canonicalize_url, domain_matches

from searchtrace_diagnosis.comparison import Model

RANKING_NOTE = (
    "Page content is pinned to the cutoff date, but ranking is not: Exa ranks with current "
    "signals, so sources and their order can differ from what was returned on that date."
)


class Expectations(Model):
    expected_urls: list[str] = Field(default_factory=list)
    expected_domains: list[str] = Field(default_factory=list)
    excluded_domains: list[str] = Field(default_factory=list)
    required_citations: list[str] = Field(default_factory=list)
    # Expected sources and domains must appear this high. None means anywhere.
    top_k: int | None = None
    # How many of ``expected_urls`` are needed. None means all of them.
    min_expected_sources: int | None = None
    min_results: int | None = None
    max_results: int | None = None


class Check(Model):
    name: Literal[
        "expected_sources",
        "expected_domains",
        "excluded_domains",
        "min_results",
        "max_results",
        "required_citations",
    ]
    status: Literal["passed", "failed", "skipped"]
    message: str
    details: list[str] = Field(default_factory=list)


class RelevanceMetrics(Model):
    """Measured only against sources a person labelled as relevant."""

    k: int
    labelled: int
    found: int
    recall_at_k: float
    # Unlabelled results count as not relevant, so this is a lower bound.
    precision_at_k: float | None
    reciprocal_rank: float


class SnapshotPage(Model):
    url: str
    status: Literal["available", "unavailable"]
    reason: str | None = None
    version_date: str | None = None


class SnapshotReport(Model):
    as_of: str
    note: str = RANKING_NOTE
    pages: list[SnapshotPage] = Field(default_factory=list)


class CaseResult(Model):
    status: Literal["passed", "failed", "error"]
    summary: str
    checks: list[Check] = Field(default_factory=list)
    metrics: RelevanceMetrics | None = None
    snapshot: SnapshotReport | None = None


def evaluate(
    expectations: Expectations, record: ExecutionRecord, snapshot_as_of: str | None = None
) -> CaseResult:
    """Check ``record``. A search that failed is an error, never a pass or a failed check."""
    snapshot = _snapshot_report(record, snapshot_as_of) if snapshot_as_of else None
    if record.snapshot is None:
        return CaseResult(
            status="error", summary=_explain_error(record, snapshot_as_of), snapshot=snapshot
        )
    results = _unique(record.snapshot.results)
    checks = _checks(expectations, record, results)
    failed = [item for item in checks if item.status == "failed"]
    evaluated = [item for item in checks if item.status != "skipped"]
    status: Literal["passed", "failed", "error"] = "failed" if failed else "passed"
    summary = (
        f"{len(failed)} of {len(evaluated)} checks failed."
        if failed
        else f"{len(evaluated)} {'check' if len(evaluated) == 1 else 'checks'} passed."
    )
    if not evaluated:
        status, summary = "error", "None of the checks could be applied to this execution."
    return CaseResult(
        status=status,
        summary=summary,
        checks=checks,
        metrics=relevance(expectations.expected_urls, record, expectations.top_k),
        snapshot=snapshot,
    )


def relevance(
    labelled: list[str], record: ExecutionRecord, k: int | None = None
) -> RelevanceMetrics | None:
    """Metrics for ``labelled`` URLs in the top ``k``. None without labels or results."""
    wanted = {canonicalize_url(url) for url in labelled}
    if not wanted or record.snapshot is None:
        return None
    results = _unique(record.snapshot.results)
    top = results[:k] if k else results
    hits = [n for n, item in enumerate(top, start=1) if item.canonical_url in wanted]
    return RelevanceMetrics(
        k=k or len(results),
        labelled=len(wanted),
        found=len(hits),
        recall_at_k=len(hits) / len(wanted),
        precision_at_k=len(hits) / len(top) if top else None,
        reciprocal_rank=1 / hits[0] if hits else 0.0,
    )


def _unique(results: list[ResultRecord]) -> list[ResultRecord]:
    return list({item.canonical_url: item for item in reversed(results)}.values())[::-1]


def _checks(
    expected: Expectations, record: ExecutionRecord, results: list[ResultRecord]
) -> list[Check]:
    top = results[: expected.top_k] if expected.top_k else results
    where = f"in the top {expected.top_k}" if expected.top_k else "in the results"
    checks: list[Check] = []

    def add(name: str, passed: bool, message: str, details: list[str] | None = None) -> None:
        checks.append(
            Check.model_validate(
                {
                    "name": name,
                    "status": "passed" if passed else "failed",
                    "message": message,
                    "details": details or [],
                }
            )
        )

    if expected.expected_urls:
        found = {item.canonical_url for item in top}
        ranks = {item.canonical_url: rank for rank, item in enumerate(results, start=1)}
        missing = [u for u in expected.expected_urls if canonicalize_url(u) not in found]
        total = len(expected.expected_urls)
        needed = expected.min_expected_sources or total
        add(
            "expected_sources",
            total - len(missing) >= needed,
            f"{total - len(missing)} of {total} expected sources {where}; {needed} needed.",
            [
                f"{url} is at rank {ranks[canonicalize_url(url)]}"
                if canonicalize_url(url) in ranks
                else f"{url} was not returned"
                for url in missing
            ],
        )
    if expected.expected_domains:
        absent = [
            name
            for name in expected.expected_domains
            if not any(domain_matches(item.domain, name) for item in top)
        ]
        total = len(expected.expected_domains)
        add(
            "expected_domains",
            not absent,
            f"{total - len(absent)} of {total} expected domains {where}.",
            [f"{name} is missing" for name in absent],
        )
    if expected.excluded_domains:
        unwanted = [
            f"{item.canonical_url} is at rank {rank}"
            for rank, item in enumerate(results, start=1)
            if any(domain_matches(item.domain, name) for name in expected.excluded_domains)
        ]
        add(
            "excluded_domains",
            not unwanted,
            f"{len(unwanted)} results from excluded domains.",
            unwanted,
        )
    if expected.min_results is not None:
        add(
            "min_results",
            len(results) >= expected.min_results,
            f"{len(results)} results; at least {expected.min_results} needed.",
        )
    if expected.max_results is not None:
        add(
            "max_results",
            len(results) <= expected.max_results,
            f"{len(results)} results; at most {expected.max_results} allowed.",
        )
    if expected.required_citations:
        if record.answer is None:
            checks.append(
                Check(
                    name="required_citations",
                    status="skipped",
                    message="This execution has no answer, so citations were not checked. "
                    "Check a run of your agent to include them.",
                )
            )
        else:
            cited = {item.canonical_url for item in record.citations}
            uncited = [u for u in expected.required_citations if canonicalize_url(u) not in cited]
            total = len(expected.required_citations)
            add(
                "required_citations",
                not uncited,
                f"{total - len(uncited)} of {total} required citations present.",
                [f"{url} is not cited" for url in uncited],
            )
    return checks


def _snapshot_report(record: ExecutionRecord, as_of: str) -> SnapshotReport:
    pages = []
    for item in record.fetches:
        if item.metadata.get("snapshot_as_of") != as_of:
            continue
        reason = None
        if item.error is not None:
            reason = (
                "Exa has no version of this page stored by the cutoff date."
                if item.error.type == "CONTENT_NOT_CACHED"
                else f"{item.error.type}: {item.error.message}"
            )
        pages.append(
            SnapshotPage(
                url=item.original_url,
                status="available" if item.status == "success" else "unavailable",
                reason=reason,
                version_date=item.metadata.get("snapshot_at"),
            )
        )
    return SnapshotReport(as_of=as_of, pages=pages)


def _explain_error(record: ExecutionRecord, snapshot_as_of: str | None) -> str:
    error = record.error
    if error is None:
        return "The execution has no captured results."
    text = f"The search failed with {error.type}"
    text += f" (HTTP {error.http_status})." if error.http_status else "."
    if "SNAPSHOT_NOT_ON_PLAN" in error.message:
        text = "Your Exa plan does not include Snapshot."
    if snapshot_as_of:
        text += " Current content was not used in place of historical content."
    return text
