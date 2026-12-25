"""Reproduction cases: saved searches with expectations, and their runs."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from searchtrace.models import DataSource, ExecutionRecord
from searchtrace_diagnosis import evaluate
from sqlalchemy import Select, select
from sqlalchemy.orm import Session, joinedload, selectinload

from searchtrace_api import orm, store
from searchtrace_api.deps import AppSettings, Db, Page, Paging, paginate
from searchtrace_api.errors import ApiError, not_found
from searchtrace_api.routes.investigations import load_investigation
from searchtrace_api.schemas import CaseCheckIn, CaseDetail, CaseIn, CaseOut, RunIn, RunOut
from searchtrace_api.search import (
    Overrides,
    SearchRequest,
    check_parameters,
    check_snapshot,
    run_searches,
)

router = APIRouter(tags=["reproduction cases"])
Pages = Annotated[Paging, Depends()]


@router.post("/reproduction-cases", status_code=201)
def create_case(body: CaseIn, db: Db) -> CaseDetail:
    """Save a test, from an investigation or from a query of your own."""
    question: str | None = None
    if body.failure_report_id:
        report = load_investigation(db, body.failure_report_id)
        source = report.failed if body.request_from == "failed" else report.baseline
        project_id = report.session.project_id
        question = report.session.original_question
        query, saved, data_source = source.query, dict(source.parameters), source.data_source
    elif body.project_id and body.query and body.data_source:
        if db.get(orm.Project, body.project_id) is None:
            raise not_found("project", body.project_id)
        project_id, saved, data_source = body.project_id, {}, body.data_source
        query = body.query
    else:
        raise ApiError(
            422,
            "incomplete_case",
            "Give failure_report_id, or project_id, query and data_source.",
        )
    if body.search_parameters is not None:
        saved = dict(body.search_parameters)
    contents = saved.get("contents")
    if isinstance(contents, dict):
        # The case's own cutoff replaces one that was in the captured request.
        saved["contents"] = {k: v for k, v in contents.items() if k != "snapshot_as_of"}
    parameters = check_parameters(saved)
    if body.snapshot_as_of:
        check_snapshot(body.snapshot_as_of, parameters)
    case = orm.ReproductionCase(
        project=db.get_one(orm.Project, project_id),
        failure_report_id=body.failure_report_id,
        name=body.name,
        original_question=body.original_question or question,
        query=body.query or query,
        data_source=data_source,
        search_parameters=parameters,
        snapshot_as_of=body.snapshot_as_of,
        extra={},
        **body.stored_expectations(),
    )
    db.add(case)
    db.flush()
    return CaseDetail.of(case)


@router.get("/reproduction-cases")
def list_cases(db: Db, paging: Pages, project_id: UUID | None = None) -> Page[CaseOut]:
    query = (
        select(orm.ReproductionCase)
        .options(joinedload(orm.ReproductionCase.project), selectinload(orm.ReproductionCase.runs))
        .order_by(orm.ReproductionCase.created_at.desc(), orm.ReproductionCase.id)
    )
    if project_id:
        query = query.where(orm.ReproductionCase.project_id == project_id)
    rows, total = paginate(db, query, paging)
    items = [CaseOut.of(row) for row in rows]
    return Page(items=items, total=total, limit=paging.limit, offset=paging.offset)


def _load_case(db: Session, case_id: UUID) -> orm.ReproductionCase:
    case = db.get(orm.ReproductionCase, case_id)
    if case is None:
        raise not_found("reproduction case", case_id)
    return case


@router.get("/reproduction-cases/{case_id}")
def get_case(case_id: UUID, db: Db) -> CaseDetail:
    return CaseDetail.of(_load_case(db, case_id))


@router.post("/reproduction-cases/{case_id}/run", status_code=201)
def run_case(case_id: UUID, body: RunIn, request: Request, settings: AppSettings) -> RunOut:
    """Search again and check the results. Live cases use Exa credits.

    ``overrides`` tries a fix without changing the case.
    """
    sessions = request.app.state.sessions
    # No transaction stays open during the search, which can take a while.
    with sessions.read.begin() as db:
        case = CaseDetail.of(_load_case(db, case_id))
    query, parameters = body.overrides.apply(case.query, case.search_parameters)
    if case.snapshot_as_of:
        check_snapshot(case.snapshot_as_of, parameters)
    client = request.app.state.make_exa(case.data_source)
    session, (record,) = run_searches(
        client,
        settings,
        project=case.project_name,
        task_name=f"Case: {case.name}",
        question=case.original_question,
        metadata={"reproduction_case_id": str(case_id)},
        requests=[SearchRequest(name="case run", query=query, parameters=parameters)],
        snapshot_as_of=case.snapshot_as_of,
        inspect_urls=case.expectations.expected_urls,
    )
    with sessions.write.begin() as db:
        store.save_session(db, session)
        execution, _ = store.save_execution(db, record)
        return _save_run(db, case_id, execution, record, body.overrides)


@router.post("/reproduction-cases/{case_id}/check", status_code=201)
def check_execution(case_id: UUID, body: CaseCheckIn, db: Db) -> RunOut:
    """Check an execution your agent already made. Searches nothing and costs nothing."""
    case = _load_case(db, case_id)
    execution = store.load_execution(db, body.execution_id)
    if execution.session.project_id != case.project_id:
        raise ApiError(422, "different_projects", "The execution belongs to another project.")
    source: DataSource = execution.data_source  # type: ignore[assignment]
    if source != case.data_source:
        raise ApiError(
            422,
            "different_data_source",
            f"The case uses {case.data_source} data and the execution {source} data.",
        )
    return _save_run(db, case_id, execution, store.execution_record(execution), Overrides())


def _save_run(
    db: Session,
    case_id: UUID,
    execution: orm.SearchExecution,
    record: ExecutionRecord,
    overrides: Overrides,
) -> RunOut:
    case = _load_case(db, case_id)
    contents = record.parameters.get("contents")
    pinned = isinstance(contents, dict) and "snapshot_as_of" in contents
    result = evaluate(
        CaseOut.of(case).expectations, record, case.snapshot_as_of if pinned else None
    )
    run = orm.ReproductionRun(
        case=case,
        execution=execution,
        status=result.status,
        overrides=overrides.model_dump(exclude_defaults=True),
        result=result.model_dump(mode="json"),
    )
    db.add(run)
    db.flush()
    return RunOut.of(run)


@router.get("/reproduction-runs/{run_id}")
def get_run(run_id: UUID, db: Db) -> RunOut:
    run = db.get(orm.ReproductionRun, run_id)
    if run is None:
        raise not_found("reproduction run", run_id)
    return RunOut.of(run)


def recent_runs(project_id: UUID | None, limit: int) -> Select[orm.ReproductionRun]:
    run = orm.ReproductionRun
    query = select(run).join(run.case).options(joinedload(run.case)).limit(limit)
    if project_id:
        query = query.where(orm.ReproductionCase.project_id == project_id)
    return query.order_by(run.created_at.desc(), run.id)
