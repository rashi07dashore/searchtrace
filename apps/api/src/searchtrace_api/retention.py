"""Delete old captures. Anything a report, case or experiment refers to is kept."""

import logging
from datetime import timedelta

from searchtrace.models import utc_now
from sqlalchemy import delete, exists, select, union_all
from sqlalchemy.orm import Session

from searchtrace_api import orm

logger = logging.getLogger("searchtrace_api")


def prune(db: Session, days: int) -> int:
    """Delete executions older than ``days``. Returns how many were deleted."""
    cutoff = utc_now() - timedelta(days=days)
    in_use = union_all(
        select(orm.FailureReport.baseline_execution_id),
        select(orm.FailureReport.failed_execution_id),
        select(orm.ReproductionRun.execution_id),
        select(orm.ExperimentVariant.execution_id),
    )
    old = select(orm.SearchExecution.id).where(
        orm.SearchExecution.started_at < cutoff, orm.SearchExecution.id.not_in(in_use)
    )
    ids = list(db.scalars(old))
    for start in range(0, len(ids), 500):
        batch = ids[start : start + 500]
        db.execute(delete(orm.SearchExecution).where(orm.SearchExecution.id.in_(batch)))
    db.execute(
        delete(orm.SearchSession).where(
            orm.SearchSession.created_at < cutoff,
            ~exists().where(orm.SearchExecution.session_id == orm.SearchSession.id),
            ~exists().where(orm.FailureReport.session_id == orm.SearchSession.id),
        )
    )
    db.execute(
        delete(orm.Source).where(~exists().where(orm.SearchResult.source_id == orm.Source.id))
    )
    logger.info("retention: deleted %d executions older than %d days", len(ids), days)
    return len(ids)
