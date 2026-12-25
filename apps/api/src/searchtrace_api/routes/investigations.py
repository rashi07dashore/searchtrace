"""Compare executions and keep the diagnosis of a failure."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from searchtrace_diagnosis import compare, diagnose
from sqlalchemy import Select, select
from sqlalchemy.orm import Session, joinedload

from searchtrace_api import orm, store
from searchtrace_api.deps import Db, Page, Paging, paginate
from searchtrace_api.errors import ApiError, not_found
from searchtrace_api.schemas import (
    ComparisonIn,
    ComparisonOut,
    ExecutionSummary,
    InvestigationDetail,
    InvestigationIn,
    InvestigationSummary,
)

router = APIRouter(tags=["investigations"])


def load_pair(
    db: Session, baseline_id: UUID, other_id: UUID
) -> tuple[orm.SearchExecution, orm.SearchExecution]:
    """Load two different executions of one project."""
    if baseline_id == other_id:
        raise ApiError(422, "same_execution", "Choose two different executions.")
    baseline, other = store.load_execution(db, baseline_id), store.load_execution(db, other_id)
    if baseline.session.project_id != other.session.project_id:
        raise ApiError(422, "different_projects", "The executions belong to different projects.")
    return baseline, other


@router.post("/executions/compare")
def compare_executions(body: ComparisonIn, db: Db) -> ComparisonOut:
    """Compare two executions without storing anything."""
    baseline, candidate = load_pair(db, body.baseline_execution_id, body.candidate_execution_id)
    return ComparisonOut(
        baseline=ExecutionSummary.of(baseline),
        candidate=ExecutionSummary.of(candidate),
        comparison=compare(store.execution_record(baseline), store.execution_record(candidate)),
    )


@router.post("/investigations", status_code=201)
def create_investigation(body: InvestigationIn, db: Db) -> InvestigationDetail:
    """Diagnose a failed execution against a known-good one and keep the report."""
    baseline, failed = load_pair(db, body.baseline_execution_id, body.failed_execution_id)
    report = diagnose(store.execution_record(baseline), store.execution_record(failed))
    row = orm.FailureReport(
        session=failed.session,
        baseline=baseline,
        failed=failed,
        failure_type=body.failure_type,
        description=body.description.strip(),
        diagnosis=report.model_dump(mode="json"),
    )
    db.add(row)
    db.flush()
    return InvestigationDetail.of(row)


@router.get("/investigations")
def list_investigations(
    db: Db, paging: Annotated[Paging, Depends()], project_id: UUID | None = None
) -> Page[InvestigationSummary]:
    rows, total = paginate(db, newest(investigations_query(project_id)), paging)
    items = [InvestigationSummary.of(row) for row in rows]
    return Page(items=items, total=total, limit=paging.limit, offset=paging.offset)


@router.get("/investigations/{investigation_id}")
def get_investigation(investigation_id: UUID, db: Db) -> InvestigationDetail:
    return InvestigationDetail.of(load_investigation(db, investigation_id))


def load_investigation(db: Session, investigation_id: UUID) -> orm.FailureReport:
    row = db.get(orm.FailureReport, investigation_id)
    if row is None:
        raise not_found("investigation", investigation_id)
    return row


def investigations_query(project_id: UUID | None) -> Select[orm.FailureReport]:
    report = orm.FailureReport
    query = (
        select(report)
        .join(report.session)
        .options(
            joinedload(report.session).joinedload(orm.SearchSession.project),
            joinedload(report.failed),
        )
    )
    return query.where(orm.SearchSession.project_id == project_id) if project_id else query


def newest(query: Select[orm.FailureReport]) -> Select[orm.FailureReport]:
    return query.order_by(orm.FailureReport.created_at.desc(), orm.FailureReport.id)
