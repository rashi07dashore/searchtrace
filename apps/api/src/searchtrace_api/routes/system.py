"""Overview and server information."""

from datetime import timedelta
from uuid import UUID

from fastapi import APIRouter
from searchtrace.models import utc_now
from sqlalchemy import func, select

from searchtrace_api import __version__, orm
from searchtrace_api.deps import AppSettings, Db
from searchtrace_api.routes.cases import recent_runs
from searchtrace_api.routes.investigations import investigations_query, newest
from searchtrace_api.schemas import DayCount, InvestigationSummary, Overview, RunOut, ServerInfo

router = APIRouter(tags=["system"])
CHART_DAYS = 14
RECENT = 5


@router.get("/overview")
def overview(db: Db, project_id: UUID | None = None) -> Overview:
    execution = orm.SearchExecution
    scope = (
        [
            execution.session_id.in_(
                select(orm.SearchSession.id).where(orm.SearchSession.project_id == project_id)
            )
        ]
        if project_id
        else []
    )
    by_status = select(execution.status, func.count()).where(*scope).group_by(execution.status)
    counts = {status: count for status, count in db.execute(by_status)}
    average = db.scalar(
        select(func.avg(execution.duration_ms)).where(execution.status != "error", *scope)
    )
    today = utc_now().replace(hour=0, minute=0, second=0, microsecond=0)
    first = today - timedelta(days=CHART_DAYS - 1)
    days = {
        (first + timedelta(days=n)).date().isoformat(): {"success": 0, "partial": 0, "error": 0}
        for n in range(CHART_DAYS)
    }
    recent = select(execution.started_at, execution.status).where(
        execution.started_at >= first, *scope
    )
    for started_at, status in db.execute(recent):
        if (day := days.get(started_at.date().isoformat())) is not None:
            day[status] += 1
    reports = investigations_query(project_id)
    cases = select(orm.ReproductionCase.id)
    if project_id:
        cases = cases.where(orm.ReproductionCase.project_id == project_id)
    return Overview(
        total_executions=sum(counts.values()),
        failed_executions=counts.get("error", 0),
        partial_executions=counts.get("partial", 0),
        average_duration_ms=average,
        investigation_count=db.scalar(select(func.count()).select_from(reports.subquery())) or 0,
        recent_investigations=[
            InvestigationSummary.of(row) for row in db.scalars(newest(reports).limit(RECENT))
        ],
        case_count=db.scalar(select(func.count()).select_from(cases.subquery())) or 0,
        recent_runs=[RunOut.of(row) for row in db.scalars(recent_runs(project_id, RECENT))],
        daily=[DayCount(date=date, **values) for date, values in days.items()],
    )


@router.get("/server")
def server(db: Db, settings: AppSettings) -> ServerInfo:
    return ServerInfo(
        version=__version__,
        environment=settings.environment,
        database=db.get_bind().dialect.name,
        capture_mode=settings.capture_mode,
        exa_key_configured=settings.exa_api_key is not None,
        retention_days=settings.retention_days,
    )
