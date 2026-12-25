"""Convert between the wire format and tables, and store captures exactly once."""

from uuid import UUID

from searchtrace import models as wire
from searchtrace.hashing import sha256_text
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from searchtrace_api import orm
from searchtrace_api.errors import ApiError, not_found


def get_or_create_project(db: Session, name: str) -> orm.Project:
    query = select(orm.Project).where(orm.Project.name == name)
    if project := db.scalar(query):
        return project
    try:
        with db.begin_nested():
            project = orm.Project(name=name)
            db.add(project)
        return project
    except IntegrityError:  # another request created it first
        return db.scalars(query).one()


def save_session(db: Session, record: wire.SessionRecord) -> tuple[orm.SearchSession, bool]:
    """Store a session. Returns it and whether it is new."""
    if existing := db.get(orm.SearchSession, record.id):
        if session_record(existing) != record:
            raise _changed("session")
        return existing, False
    row = orm.SearchSession(
        id=record.id,
        project=get_or_create_project(db, record.project),
        task_name=record.task_name,
        original_question=record.original_question,
        created_at=record.created_at,
        extra=record.metadata,
    )
    db.add(row)
    db.flush()
    return row, True


def session_record(row: orm.SearchSession) -> wire.SessionRecord:
    return wire.SessionRecord(
        id=row.id,
        project=row.project.name,
        task_name=row.task_name,
        original_question=row.original_question,
        created_at=row.created_at,
        metadata=row.extra,
    )


def save_execution(db: Session, record: wire.ExecutionRecord) -> tuple[orm.SearchExecution, bool]:
    """Store an execution. Returns it and whether it is new."""
    if existing := db.scalar(_full_execution(record.id)):
        if execution_record(existing) != record:
            raise _changed("execution")
        return existing, False
    session = db.get(orm.SearchSession, record.session_id)
    if session is None:
        raise not_found("session", record.session_id)
    answer = record.answer
    row = orm.SearchExecution(
        id=record.id,
        session_id=session.id,
        execution_name=record.execution_name,
        query=record.query,
        provider=record.provider,
        data_source=record.data_source,
        capture_mode=record.capture_mode,
        search_type=record.search_type,
        parameters=record.parameters,
        application_version=record.application_version,
        started_at=record.started_at,
        completed_at=record.completed_at,
        status=record.status,
        duration_ms=record.duration_ms,
        error=record.error.model_dump() if record.error else None,
        answer_hash=answer.content_hash if answer else None,
        answer_length=answer.content_length if answer else None,
        answer_text=answer.text if answer else None,
        extra=record.metadata,
        snapshot=_snapshot_row(db, session.project_id, record.snapshot),
        fetches=[
            orm.FetchRecord(
                id=item.id,
                position=position,
                original_url=item.original_url,
                status=item.status,
                duration_ms=item.duration_ms,
                error=item.error.model_dump() if item.error else None,
                extra=item.metadata,
                fingerprint=_fingerprint_row(item.fingerprint),
            )
            for position, item in enumerate(record.fetches)
        ],
        citations=[
            orm.Citation(
                id=item.id,
                position=position,
                original_url=item.original_url,
                canonical_url=item.canonical_url,
                extra=item.metadata,
            )
            for position, item in enumerate(record.citations)
        ],
    )
    db.add(row)
    db.flush()
    return row, True


def _snapshot_row(
    db: Session, project_id: UUID, snapshot: wire.SnapshotRecord | None
) -> orm.SearchSnapshot | None:
    if snapshot is None:
        return None
    sources = _sources(db, project_id, snapshot.results)
    return orm.SearchSnapshot(
        id=snapshot.id,
        captured_at=snapshot.captured_at,
        request_fingerprint=snapshot.request_fingerprint,
        response_metadata=snapshot.response_metadata,
        schema_version=snapshot.schema_version,
        result_count=snapshot.result_count,
        results=[
            orm.SearchResult(
                id=item.id,
                source_id=sources[item.canonical_url],
                original_url=item.original_url,
                canonical_url=item.canonical_url,
                title=item.title,
                rank=item.rank,
                domain=item.domain,
                published_at=item.published_at,
                highlights=item.highlights,
                extra=item.metadata,
                fingerprint=_fingerprint_row(item.fingerprint),
            )
            for item in snapshot.results
        ],
    )


def _sources(db: Session, project_id: UUID, results: list[wire.ResultRecord]) -> dict[str, UUID]:
    """Find or create the source of each result, keyed by canonical URL."""
    pages = {sha256_text(item.canonical_url): item for item in results}
    query = select(orm.Source).where(
        orm.Source.project_id == project_id, orm.Source.url_hash.in_(pages)
    )
    found = {row.url_hash: row for row in db.scalars(query)}
    for url_hash, page in pages.items():
        if url_hash in found:
            continue
        row = orm.Source(
            project_id=project_id,
            url_hash=url_hash,
            canonical_url=page.canonical_url,
            domain=page.domain,
        )
        try:
            with db.begin_nested():
                db.add(row)
        except IntegrityError:  # another request created it first
            row = db.scalars(query.where(orm.Source.url_hash == url_hash)).one()
        found[url_hash] = row
    return {row.canonical_url: row.id for row in found.values()}


def _fingerprint_row(item: wire.Fingerprint | None) -> orm.ContentFingerprint | None:
    return orm.ContentFingerprint(**item.model_dump()) if item else None


def _fingerprint_record(row: orm.ContentFingerprint | None) -> wire.Fingerprint | None:
    if row is None:
        return None
    return wire.Fingerprint.model_validate(
        {name: getattr(row, name) for name in wire.Fingerprint.model_fields}
    )


def execution_record(row: orm.SearchExecution) -> wire.ExecutionRecord:
    """Rebuild exactly what was sent."""
    snapshot = row.snapshot
    return wire.ExecutionRecord.model_validate(
        {
            "id": row.id,
            "session_id": row.session_id,
            "execution_name": row.execution_name,
            "query": row.query,
            "provider": row.provider,
            "data_source": row.data_source,
            "capture_mode": row.capture_mode,
            "search_type": row.search_type,
            "parameters": row.parameters,
            "application_version": row.application_version,
            "started_at": row.started_at,
            "completed_at": row.completed_at,
            "status": row.status,
            "duration_ms": row.duration_ms,
            "error": row.error,
            "metadata": row.extra,
            "answer": None
            if row.answer_hash is None
            else {
                "content_hash": row.answer_hash,
                "content_length": row.answer_length,
                "text": row.answer_text,
            },
            "snapshot": None
            if snapshot is None
            else {
                "id": snapshot.id,
                "captured_at": snapshot.captured_at,
                "request_fingerprint": snapshot.request_fingerprint,
                "response_metadata": snapshot.response_metadata,
                "schema_version": snapshot.schema_version,
                "results": [
                    {
                        "id": item.id,
                        "original_url": item.original_url,
                        "title": item.title,
                        "rank": item.rank,
                        "published_at": item.published_at,
                        "highlights": item.highlights,
                        "metadata": item.extra,
                        "fingerprint": _fingerprint_record(item.fingerprint),
                    }
                    for item in snapshot.results
                ],
            },
            "fetches": [
                {
                    "id": item.id,
                    "original_url": item.original_url,
                    "status": item.status,
                    "duration_ms": item.duration_ms,
                    "error": item.error,
                    "metadata": item.extra,
                    "fingerprint": _fingerprint_record(item.fingerprint),
                }
                for item in row.fetches
            ],
            "citations": [
                {"id": item.id, "original_url": item.original_url, "metadata": item.extra}
                for item in row.citations
            ],
        }
    )


def _full_execution(execution_id: UUID):  # type: ignore[no-untyped-def]
    results = joinedload(orm.SearchExecution.snapshot).selectinload(orm.SearchSnapshot.results)
    return (
        select(orm.SearchExecution)
        .where(orm.SearchExecution.id == execution_id)
        .options(
            joinedload(orm.SearchExecution.session).joinedload(orm.SearchSession.project),
            results.joinedload(orm.SearchResult.fingerprint),
            selectinload(orm.SearchExecution.fetches).joinedload(orm.FetchRecord.fingerprint),
            selectinload(orm.SearchExecution.citations),
        )
    )


def load_execution(db: Session, execution_id: UUID) -> orm.SearchExecution:
    row: orm.SearchExecution | None = db.scalar(_full_execution(execution_id))
    if row is None:
        raise not_found("execution", execution_id)
    return row


def _changed(kind: str) -> ApiError:
    return ApiError(
        409, "immutable_record", f"This {kind} is already stored with different content."
    )
