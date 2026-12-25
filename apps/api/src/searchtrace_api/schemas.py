"""Response and request bodies that are not part of the wire format."""

from datetime import datetime
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator
from searchtrace.models import CaptureMode, DataSource, ExecutionRecord, ExecutionStatus
from searchtrace.urls import canonicalize_url, domain_of
from searchtrace_diagnosis import (
    CaseResult,
    Comparison,
    DiagnosisReport,
    Expectations,
    RelevanceMetrics,
)

from searchtrace_api import orm
from searchtrace_api.search import Overrides


def _not_blank(value: str) -> str:
    if not (value := value.strip()):
        raise ValueError("must not be blank")
    return value


Name = Annotated[str, Field(max_length=200), AfterValidator(_not_blank)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProjectIn(Body):
    name: Name


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    created_at: datetime


class SessionOut(BaseModel):
    id: UUID
    project_id: UUID
    project_name: str
    task_name: str
    original_question: str | None
    created_at: datetime
    metadata: dict[str, Any]
    execution_count: int
    failure_count: int


class ExecutionSummary(BaseModel):
    id: UUID
    session_id: UUID
    project_id: UUID
    task_name: str
    execution_name: str
    query: str
    search_type: str
    data_source: DataSource
    status: ExecutionStatus
    started_at: datetime
    duration_ms: float
    result_count: int | None
    application_version: str | None

    @classmethod
    def of(cls, row: orm.SearchExecution) -> "ExecutionSummary":
        return cls.model_validate(
            {
                **{
                    name: getattr(row, name)
                    for name in cls.model_fields
                    if name not in ("project_id", "task_name", "result_count")
                },
                "project_id": row.session.project_id,
                "task_name": row.session.task_name,
                "result_count": row.snapshot.result_count if row.snapshot else None,
            }
        )


class SessionDetail(SessionOut):
    executions: list[ExecutionRecord]


class ExecutionDetail(BaseModel):
    project_id: UUID
    project_name: str
    task_name: str
    original_question: str | None
    record: ExecutionRecord


class ComparisonIn(Body):
    baseline_execution_id: UUID
    candidate_execution_id: UUID


class ComparisonOut(BaseModel):
    baseline: ExecutionSummary
    candidate: ExecutionSummary
    comparison: Comparison


FailureType = Literal[
    "missing_source",
    "unwanted_source",
    "ranking_change",
    "content_change",
    "fetch_failure",
    "citation_problem",
    "wrong_answer",
    "other",
]


class InvestigationIn(Body):
    baseline_execution_id: UUID
    failed_execution_id: UUID
    failure_type: FailureType = "other"
    description: str = Field(default="", max_length=5000)


class InvestigationSummary(BaseModel):
    id: UUID
    project_id: UUID
    project_name: str
    session_id: UUID
    task_name: str
    failure_type: FailureType
    description: str
    summary: str
    difference_count: int
    data_source: DataSource
    created_at: datetime

    @classmethod
    def of(cls, row: orm.FailureReport) -> "InvestigationSummary":
        return cls(**_investigation_fields(row))


class InvestigationDetail(InvestigationSummary):
    baseline: ExecutionSummary
    failed: ExecutionSummary
    report: DiagnosisReport

    @classmethod
    def of(cls, row: orm.FailureReport) -> "InvestigationDetail":
        return cls(
            **_investigation_fields(row),
            baseline=ExecutionSummary.of(row.baseline),
            failed=ExecutionSummary.of(row.failed),
            report=DiagnosisReport.model_validate(row.diagnosis),
        )


def _investigation_fields(row: orm.FailureReport) -> dict[str, Any]:
    return {
        "id": row.id,
        "project_id": row.session.project_id,
        "project_name": row.session.project.name,
        "session_id": row.session_id,
        "task_name": row.session.task_name,
        "failure_type": row.failure_type,
        "description": row.description,
        "summary": row.diagnosis["summary"],
        "difference_count": len(row.diagnosis["comparison"]["differences"]),
        "data_source": row.failed.data_source,
        "created_at": row.created_at,
    }


def _web_urls(values: list[str]) -> list[str]:
    urls = list(dict.fromkeys(canonicalize_url(value) for value in values if value.strip()))
    for url in urls:
        if not (url.startswith(("http://", "https://")) and domain_of(url)):
            raise ValueError("every URL must start with http:// or https://")
    return urls


def _domains(values: list[str]) -> list[str]:
    names = [value.strip().lower().rstrip(".") for value in values if value.strip()]
    for name in names:
        if any(character in name for character in "/: ") or "." not in name:
            raise ValueError("give domains such as docs.example.com, without a path or scheme")
    return list(dict.fromkeys(names))


Urls = Annotated[list[str], Field(max_length=100), AfterValidator(_web_urls)]
Domains = Annotated[list[str], Field(max_length=100), AfterValidator(_domains)]


class Thresholds(Body):
    top_k: int | None = Field(default=None, ge=1, le=100)
    min_expected_sources: int | None = Field(default=None, ge=1)
    min_results: int | None = Field(default=None, ge=0, le=100)
    max_results: int | None = Field(default=None, ge=0, le=100)


class CaseIn(Body):
    name: Name
    failure_report_id: UUID | None = None
    # Which of the investigation's two requests to repeat.
    request_from: Literal["failed", "baseline"] = "failed"
    project_id: UUID | None = None
    data_source: DataSource | None = None
    query: str | None = Field(default=None, min_length=1, max_length=5000)
    original_question: str | None = Field(default=None, max_length=5000)
    search_parameters: dict[str, Any] | None = None
    expected_urls: Urls = []
    expected_domains: Domains = []
    excluded_domains: Domains = []
    required_citations: Urls = []
    thresholds: Thresholds = Thresholds()
    snapshot_as_of: str | None = Field(default=None, max_length=40)

    @model_validator(mode="after")
    def _is_a_test(self) -> Self:
        limits = self.thresholds
        if not (
            self.expected_urls
            or self.expected_domains
            or self.excluded_domains
            or self.required_citations
            or limits.min_results is not None
            or limits.max_results is not None
        ):
            raise ValueError("add at least one expectation, such as an expected source")
        if (limits.min_expected_sources or 0) > len(self.expected_urls):
            raise ValueError("min_expected_sources is higher than the number of expected sources")
        if (
            limits.min_results is not None
            and limits.max_results is not None
            and limits.min_results > limits.max_results
        ):
            raise ValueError("min_results is higher than max_results")
        return self

    def stored_expectations(self) -> dict[str, Any]:
        return {
            "expected_urls": self.expected_urls,
            "expected_domains": self.expected_domains,
            "excluded_domains": self.excluded_domains,
            "required_citations": self.required_citations,
            "thresholds": self.thresholds.model_dump(exclude_none=True),
        }


class RunIn(Body):
    overrides: Overrides = Overrides()


class CaseCheckIn(Body):
    execution_id: UUID


class RunOut(BaseModel):
    id: UUID
    reproduction_case_id: UUID
    case_name: str
    execution_id: UUID
    status: Literal["passed", "failed", "error"]
    overrides: Overrides
    result: CaseResult
    created_at: datetime

    @classmethod
    def of(cls, row: orm.ReproductionRun) -> "RunOut":
        return cls.model_validate(
            {
                "id": row.id,
                "reproduction_case_id": row.reproduction_case_id,
                "case_name": row.case.name,
                "execution_id": row.execution_id,
                "status": row.status,
                "overrides": row.overrides,
                "result": row.result,
                "created_at": row.created_at,
            }
        )


class CaseOut(BaseModel):
    id: UUID
    project_id: UUID
    project_name: str
    failure_report_id: UUID | None
    name: str
    original_question: str | None
    query: str
    data_source: DataSource
    search_parameters: dict[str, Any]
    expectations: Expectations
    snapshot_as_of: str | None
    created_at: datetime
    run_count: int
    # The latest run of the case as saved. Trying a fix does not change it.
    last_status: Literal["passed", "failed", "error"] | None

    @classmethod
    def of(cls, row: orm.ReproductionCase) -> "CaseOut":
        return cls(**_case_fields(row))


class CaseDetail(CaseOut):
    # The known-good execution, when the case came from an investigation.
    baseline_execution_id: UUID | None
    runs: list[RunOut]

    @classmethod
    def of(cls, row: orm.ReproductionCase) -> "CaseDetail":
        report = row.failure_report
        return cls(
            **_case_fields(row),
            baseline_execution_id=report.baseline_execution_id if report else None,
            runs=[RunOut.of(run) for run in row.runs[:50]],
        )


def _case_fields(row: orm.ReproductionCase) -> dict[str, Any]:
    names = (
        "id", "project_id", "failure_report_id", "name", "original_question", "query",
        "data_source", "search_parameters", "snapshot_as_of", "created_at",
    )  # fmt: skip
    return {
        **{name: getattr(row, name) for name in names},
        "project_name": row.project.name,
        "expectations": Expectations(
            expected_urls=row.expected_urls,
            expected_domains=row.expected_domains,
            excluded_domains=row.excluded_domains,
            required_citations=row.required_citations,
            **row.thresholds,
        ),
        "run_count": len(row.runs),
        "last_status": next((run.status for run in row.runs if not run.overrides), None),
    }


class VariantIn(Body):
    name: Name
    overrides: Overrides = Overrides()


class ExperimentIn(Body):
    name: Name
    # Its query and parameters become the control.
    execution_id: UUID
    # At most 5, since each one is a paid search in live mode.
    variants: list[VariantIn] = Field(min_length=1, max_length=5)
    relevant_urls: Urls = []


class VariantOut(BaseModel):
    id: UUID
    name: str
    overrides: Overrides
    execution_id: UUID
    status: ExecutionStatus
    duration_ms: float
    changed_settings: list[str]
    # Against the control. None for the control itself.
    comparison: Comparison | None
    relevance: RelevanceMetrics | None


class ExperimentOut(BaseModel):
    id: UUID
    project_id: UUID
    project_name: str
    name: str
    query: str
    data_source: DataSource
    variant_count: int
    created_at: datetime

    @classmethod
    def of(cls, row: orm.Experiment) -> "ExperimentOut":
        return cls(
            id=row.id,
            project_id=row.project_id,
            project_name=row.project.name,
            name=row.name,
            query=row.query,
            data_source=row.data_source,
            variant_count=len(row.variants) - 1,
            created_at=row.created_at,
        )


class ExperimentDetail(ExperimentOut):
    search_parameters: dict[str, Any]
    relevant_urls: list[str]
    variants: list[VariantOut]
    notes: list[str]


class DayCount(BaseModel):
    date: str
    success: int = 0
    partial: int = 0
    error: int = 0


class Overview(BaseModel):
    total_executions: int
    failed_executions: int
    partial_executions: int
    average_duration_ms: float | None
    investigation_count: int
    daily: list[DayCount]
    recent_investigations: list[InvestigationSummary]
    case_count: int
    recent_runs: list[RunOut]


class ServerInfo(BaseModel):
    """Never contains the key or the database address."""

    version: str
    environment: str
    database: str
    capture_mode: CaptureMode
    exa_key_configured: bool
    retention_days: int | None
