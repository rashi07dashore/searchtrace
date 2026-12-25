"""Projects, sessions and executions."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from searchtrace.models import DataSource, ExecutionRecord, ExecutionStatus, SessionRecord
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, joinedload

from searchtrace_api import orm, store
from searchtrace_api.deps import Db, Page, Paging, paginate
from searchtrace_api.errors import ApiError, not_found
from searchtrace_api.schemas import (
    ExecutionDetail,
    ExecutionSummary,
    ProjectIn,
    ProjectOut,
    SessionDetail,
    SessionOut,
)

router = APIRouter(tags=["captures"])
Pages = Annotated[Paging, Depends()]
Search = Annotated[str | None, Query(max_length=200, description="Text to look for")]


@router.post("/projects", status_code=201)
def create_project(body: ProjectIn, db: Db) -> ProjectOut:
    if db.scalar(select(orm.Project).where(orm.Project.name == body.name)):
        raise ApiError(409, "conflict", f"A project named {body.name!r} already exists.")
    project = orm.Project(name=body.name)
    db.add(project)
    db.flush()
    return ProjectOut.model_validate(project)


@router.get("/projects")
def list_projects(db: Db, paging: Pages) -> Page[ProjectOut]:
    rows, total = paginate(db, select(orm.Project).order_by(orm.Project.name), paging)
    items = [ProjectOut.model_validate(row) for row in rows]
    return Page(items=items, total=total, limit=paging.limit, offset=paging.offset)


@router.post("/sessions", status_code=201)
def create_session(body: SessionRecord, db: Db, response: Response) -> SessionOut:
    """Store a session, creating its project if needed. Sending it again changes nothing."""
    row, created = store.save_session(db, body)
    if not created:
        response.status_code = 200
    return _sessions_out(db, [row])[0]


@router.get("/sessions")
def list_sessions(
    db: Db, paging: Pages, project_id: UUID | None = None, q: Search = None
) -> Page[SessionOut]:
    query = (
        select(orm.SearchSession)
        .options(joinedload(orm.SearchSession.project))
        .order_by(orm.SearchSession.created_at.desc(), orm.SearchSession.id)
    )
    if project_id:
        query = query.where(orm.SearchSession.project_id == project_id)
    if q:
        query = query.where(
            orm.SearchSession.task_name.icontains(q, autoescape=True)
            | orm.SearchSession.original_question.icontains(q, autoescape=True)
        )
    rows, total = paginate(db, query, paging)
    return Page(
        items=_sessions_out(db, rows), total=total, limit=paging.limit, offset=paging.offset
    )


@router.get("/sessions/{session_id}")
def get_session(session_id: UUID, db: Db) -> SessionDetail:
    row = db.get(orm.SearchSession, session_id)
    if row is None:
        raise not_found("session", session_id)
    executions = [
        store.execution_record(store.load_execution(db, item.id)) for item in row.executions
    ]
    return SessionDetail(**_sessions_out(db, [row])[0].model_dump(), executions=executions)


def _sessions_out(db: Session, rows: list[orm.SearchSession]) -> list[SessionOut]:
    failed = func.sum(case((orm.SearchExecution.status != "success", 1), else_=0))
    counts = {
        session_id: (total, failures)
        for session_id, total, failures in db.execute(
            select(orm.SearchExecution.session_id, func.count(), failed)
            .where(orm.SearchExecution.session_id.in_([row.id for row in rows]))
            .group_by(orm.SearchExecution.session_id)
        )
    }
    return [
        SessionOut(
            id=row.id,
            project_id=row.project_id,
            project_name=row.project.name,
            task_name=row.task_name,
            original_question=row.original_question,
            created_at=row.created_at,
            metadata=row.extra,
            execution_count=counts.get(row.id, (0, 0))[0],
            failure_count=counts.get(row.id, (0, 0))[1],
        )
        for row in rows
    ]


@router.post("/executions", status_code=201)
def create_execution(body: ExecutionRecord, db: Db, response: Response) -> ExecutionSummary:
    """Store an execution. It can never change; sending it again changes nothing."""
    row, created = store.save_execution(db, body)
    if not created:
        response.status_code = 200
    return ExecutionSummary.of(row)


@router.get("/executions")
def list_executions(
    db: Db,
    paging: Pages,
    project_id: UUID | None = None,
    status: ExecutionStatus | None = None,
    data_source: DataSource | None = None,
    q: Search = None,
) -> Page[ExecutionSummary]:
    query = (
        select(orm.SearchExecution)
        .join(orm.SearchExecution.session)
        .options(joinedload(orm.SearchExecution.session), joinedload(orm.SearchExecution.snapshot))
        .order_by(orm.SearchExecution.started_at.desc(), orm.SearchExecution.id)
    )
    if project_id:
        query = query.where(orm.SearchSession.project_id == project_id)
    if status:
        query = query.where(orm.SearchExecution.status == status)
    if data_source:
        query = query.where(orm.SearchExecution.data_source == data_source)
    if q:
        query = query.where(orm.SearchExecution.query.icontains(q, autoescape=True))
    rows, total = paginate(db, query, paging)
    items = [ExecutionSummary.of(row) for row in rows]
    return Page(items=items, total=total, limit=paging.limit, offset=paging.offset)


@router.get("/executions/{execution_id}")
def get_execution(execution_id: UUID, db: Db) -> ExecutionDetail:
    row = store.load_execution(db, execution_id)
    return ExecutionDetail(
        project_id=row.session.project_id,
        project_name=row.session.project.name,
        task_name=row.session.task_name,
        original_question=row.session.original_question,
        record=store.execution_record(row),
    )
