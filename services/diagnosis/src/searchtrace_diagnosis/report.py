"""Turn a comparison into a readable report.

Three layers that never mix: observed differences (from ``compare``), hypotheses that name
the differences they rest on, and recommended next steps.
"""

from collections.abc import Callable, Iterable

from pydantic import Field
from searchtrace.models import ExecutionRecord

from searchtrace_diagnosis.compare import compare
from searchtrace_diagnosis.comparison import Comparison, Difference, DifferenceKind, Model

REPORT_VERSION = 1

_REQUEST: tuple[DifferenceKind, ...] = ("query_changed", "parameter_changed")
_RESULTS: tuple[DifferenceKind, ...] = (
    "source_dropped",
    "source_added",
    "rank_changed",
    "result_count_changed",
)
_CONTENT: tuple[DifferenceKind, ...] = ("content_changed", "highlights_changed")
_OUTPUT: tuple[DifferenceKind, ...] = ("answer_changed", "citation_dropped", "citation_added")


class Hypothesis(Model):
    """A possible explanation. It is never presented as a confirmed cause."""

    statement: str
    based_on: list[str] = Field(description="IDs of the observed differences")
    how_to_test: str


class Recommendation(Model):
    text: str
    based_on: list[str]


class DiagnosisReport(Model):
    report_version: int = REPORT_VERSION
    summary: str
    comparison: Comparison
    hypotheses: list[Hypothesis]
    recommendations: list[Recommendation]


def diagnose(baseline: ExecutionRecord, candidate: ExecutionRecord) -> DiagnosisReport:
    comparison = compare(baseline, candidate)
    found = _Index(comparison.differences)
    return DiagnosisReport(
        summary=_summary(comparison, found),
        comparison=comparison,
        hypotheses=_hypotheses(comparison, found),
        recommendations=_recommendations(comparison, found),
    )


class _Index:
    def __init__(self, differences: list[Difference]) -> None:
        self._items = differences

    def __call__(self, *kinds: DifferenceKind) -> list[str]:
        return [item.id for item in self._items if item.kind in kinds]


_Found = Callable[..., list[str]]


def _summary(comparison: Comparison, found: _Found) -> str:
    if not comparison.differences:
        return "No differences were observed in what was captured."
    if failed := found("execution_failed"):
        return (
            "Both searches failed."
            if len(failed) == 2
            else "One of the two searches failed, so its results cannot be compared."
        )
    metrics = comparison.metrics
    request = "The request was identical" if comparison.request_identical else "The request changed"
    parts = [f"{metrics.dropped} dropped", f"{metrics.added} added"]
    text = f"{request}. Sources: {metrics.common} shared, {', '.join(parts)}."
    if changed := len(found("content_changed")):
        text += f" Page text changed for {changed}."
    if failures := len(found("fetch_failed")):
        text += f" Failed fetches: {failures}."
    return text


def _hypotheses(comparison: Comparison, found: _Found) -> list[Hypothesis]:
    items: list[Hypothesis] = []

    def add(statement: str, based_on: Iterable[str], how_to_test: str) -> None:
        items.append(
            Hypothesis(statement=statement, based_on=list(based_on), how_to_test=how_to_test)
        )

    if mixed := found("data_source_changed"):
        add(
            "The runs may differ only because one used mock data and the other did not.",
            mixed,
            "Compare two runs that use the same data source.",
        )
        return items

    request, results = found(*_REQUEST), found(*_RESULTS)
    if results and request:
        several = len(request) > 1
        add(
            "The changed request may have contributed to the different results."
            + (
                " Several settings changed at once, so their effects cannot be told apart."
                * several
            ),
            request + results,
            "Run the failed request again with one setting restored at a time.",
        )
    elif results:
        add(
            "The request was identical, so the results changed on the search side. The index, "
            "the ranking or normal variation between requests could each explain it.",
            results,
            "Repeat the same request a few times to see how much the results normally vary.",
        )
    if content := found(*_CONTENT):
        add(
            "Source content changed between the runs, which may have changed the evidence "
            "the agent used.",
            content,
            "Compare the page with an earlier version, for example through Exa Snapshot.",
        )
    if fetches := found("fetch_failed"):
        add(
            "The agent may have answered without the pages that failed to load.",
            fetches,
            "Fetch those pages again and run the agent with them available.",
        )
    if version := found("application_version_changed"):
        add(
            "The application changed too, so code outside the search may have contributed.",
            version,
            "Run both application versions on the same search results.",
        )
    if output := found(*_OUTPUT):
        unchanged = not (request or results or content or fetches or found("execution_failed"))
        content_known = not any(
            item.content in ("not_captured", "not_comparable") for item in comparison.sources
        )
        if unchanged:
            add(
                "Possible downstream generation difference: the captured search evidence did not "
                "change, but the output did."
                + ("" if content_known else " Page content was not fully compared."),
                output,
                "Run the generation step several times on the same evidence.",
            )
    if invented := found("citation_not_retrieved"):
        add(
            "The answer may cite a page from the model's own knowledge, or from a step that "
            "was not captured.",
            invented,
            "Check whether another tool supplied the URL, and whether the page supports the claim.",
        )
    return items


def _recommendations(comparison: Comparison, found: _Found) -> list[Recommendation]:
    items: list[Recommendation] = []

    def add(text: str, based_on: list[str]) -> None:
        if based_on:
            items.append(Recommendation(text=text, based_on=based_on))

    add("Check the API key, plan limits and request options.", found("execution_failed"))
    add("Check whether the query change was intended.", found("query_changed"))
    add("Check whether the configuration change was intended.", found("parameter_changed"))
    add(
        "Decide which dropped sources matter and add them as expected sources in a "
        "reproduction case.",
        found("source_dropped"),
    )
    add(
        "Review the new sources. Exclude domains you do not want the agent to rely on.",
        found("source_added"),
    )
    add("Compare the content versions of the changed pages.", found(*_CONTENT))
    add("Handle failed fetches in the agent, for example by retrying.", found("fetch_failed"))
    add("Check that every citation points to a retrieved page.", found("citation_not_retrieved"))
    if comparison.differences:
        add(
            "Save this as a reproduction case and run it again after a fix.",
            [comparison.differences[0].id],
        )
    return items
