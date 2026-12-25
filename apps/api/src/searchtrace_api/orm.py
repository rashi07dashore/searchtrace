"""Database tables.

Captured data (``Captured`` subclasses) never changes after it is written. The ORM
refuses updates here, and database triggers refuse them for any other client.
"""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from searchtrace.models import utc_now
from sqlalchemy import CheckConstraint, ForeignKey, Index, MetaData, String, UniqueConstraint, event
from sqlalchemy.orm import DeclarativeBase, Mapped, Mapper, mapped_column, relationship

from searchtrace_api.db import JsonColumn, NullableJson, UtcDateTime


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {  # noqa: RUF012
        dict[str, Any]: JsonColumn,
        list[str]: JsonColumn,
        datetime: UtcDateTime,
    }


class ImmutableRecordError(Exception):
    """Something tried to change captured data."""


class Captured:
    """Marks a table whose rows are written once."""


@event.listens_for(Captured, "before_update", propagate=True)
def _refuse_update(mapper: Mapper[Any], _: Any, target: Any) -> None:
    raise ImmutableRecordError(f"{mapper.class_.__tablename__} rows cannot change")


def _cascade(target: str) -> ForeignKey:
    return ForeignKey(target, ondelete="CASCADE")


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)


class SearchSession(Base):
    __tablename__ = "search_sessions"
    __table_args__ = (Index("ix_search_sessions_project_created", "project_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    project_id: Mapped[UUID] = mapped_column(_cascade("projects.id"))
    task_name: Mapped[str] = mapped_column(String(500))
    original_question: Mapped[str | None]
    created_at: Mapped[datetime]
    extra: Mapped[dict[str, Any]] = mapped_column("metadata")

    project: Mapped[Project] = relationship()
    executions: Mapped[list["SearchExecution"]] = relationship(
        back_populates="session",
        order_by="SearchExecution.started_at",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class SearchExecution(Captured, Base):
    __tablename__ = "search_executions"
    __table_args__ = (
        CheckConstraint("status IN ('success', 'partial', 'error')", name="status"),
        CheckConstraint("data_source IN ('live', 'mock')", name="data_source"),
        CheckConstraint("duration_ms >= 0", name="duration"),
        Index("ix_search_executions_session_started", "session_id", "started_at"),
        Index("ix_search_executions_started", "started_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    session_id: Mapped[UUID] = mapped_column(_cascade("search_sessions.id"))
    execution_name: Mapped[str] = mapped_column(String(500))
    query: Mapped[str]
    provider: Mapped[str] = mapped_column(String(50))
    data_source: Mapped[str] = mapped_column(String(10))
    capture_mode: Mapped[str] = mapped_column(String(10))
    search_type: Mapped[str] = mapped_column(String(50))
    parameters: Mapped[dict[str, Any]]
    application_version: Mapped[str | None]
    started_at: Mapped[datetime]
    completed_at: Mapped[datetime]
    status: Mapped[str] = mapped_column(String(10))
    duration_ms: Mapped[float]
    error: Mapped[dict[str, Any] | None] = mapped_column(NullableJson)
    answer_hash: Mapped[str | None] = mapped_column(String(64))
    answer_length: Mapped[int | None]
    answer_text: Mapped[str | None]
    extra: Mapped[dict[str, Any]] = mapped_column("metadata")

    session: Mapped[SearchSession] = relationship(back_populates="executions")
    snapshot: Mapped["SearchSnapshot | None"] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )
    fetches: Mapped[list["FetchRecord"]] = relationship(
        order_by="FetchRecord.position", cascade="all, delete-orphan", passive_deletes=True
    )
    citations: Mapped[list["Citation"]] = relationship(
        order_by="Citation.position", cascade="all, delete-orphan", passive_deletes=True
    )


class SearchSnapshot(Captured, Base):
    __tablename__ = "search_snapshots"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    execution_id: Mapped[UUID] = mapped_column(_cascade("search_executions.id"), unique=True)
    captured_at: Mapped[datetime]
    request_fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    response_metadata: Mapped[dict[str, Any]]
    schema_version: Mapped[int]
    result_count: Mapped[int]

    results: Mapped[list["SearchResult"]] = relationship(
        order_by="SearchResult.rank", cascade="all, delete-orphan", passive_deletes=True
    )


class Source(Base):
    """A page's identity within a project. ``SearchResult`` is one appearance of it."""

    __tablename__ = "sources"
    __table_args__ = (UniqueConstraint("project_id", "url_hash"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(_cascade("projects.id"))
    # URLs can be longer than PostgreSQL allows in an index, so the hash is indexed.
    url_hash: Mapped[str] = mapped_column(String(64))
    canonical_url: Mapped[str]
    domain: Mapped[str] = mapped_column(String(255), index=True)


class SearchResult(Captured, Base):
    __tablename__ = "search_results"
    __table_args__ = (UniqueConstraint("snapshot_id", "rank"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    snapshot_id: Mapped[UUID] = mapped_column(_cascade("search_snapshots.id"))
    source_id: Mapped[UUID] = mapped_column(ForeignKey("sources.id"), index=True)
    original_url: Mapped[str]
    canonical_url: Mapped[str]
    title: Mapped[str | None]
    rank: Mapped[int]
    domain: Mapped[str] = mapped_column(String(255))
    published_at: Mapped[str | None]
    highlights: Mapped[list[str]]
    extra: Mapped[dict[str, Any]] = mapped_column("metadata")

    fingerprint: Mapped["ContentFingerprint | None"] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )


class ContentFingerprint(Captured, Base):
    """Belongs to exactly one search result or one fetch."""

    __tablename__ = "content_fingerprints"
    __table_args__ = (
        CheckConstraint(
            "(search_result_id IS NULL) <> (fetch_record_id IS NULL)", name="one_owner"
        ),
        CheckConstraint("capture_mode = 'content' OR content IS NULL", name="metadata_only"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    search_result_id: Mapped[UUID | None] = mapped_column(
        _cascade("search_results.id"), unique=True
    )
    fetch_record_id: Mapped[UUID | None] = mapped_column(_cascade("fetch_records.id"), unique=True)
    content_hash: Mapped[str] = mapped_column(String(64), index=True)
    hash_algorithm: Mapped[str] = mapped_column(String(20))
    content_length: Mapped[int]
    kind: Mapped[str] = mapped_column(String(20))
    extraction: Mapped[str]
    captured_at: Mapped[datetime]
    capture_mode: Mapped[str] = mapped_column(String(10))
    content: Mapped[str | None]


class FetchRecord(Captured, Base):
    __tablename__ = "fetch_records"
    __table_args__ = (
        CheckConstraint("status IN ('success', 'error')", name="status"),
        UniqueConstraint("execution_id", "position"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    execution_id: Mapped[UUID] = mapped_column(_cascade("search_executions.id"))
    position: Mapped[int]
    original_url: Mapped[str]
    status: Mapped[str] = mapped_column(String(10))
    duration_ms: Mapped[float]
    error: Mapped[dict[str, Any] | None] = mapped_column(NullableJson)
    extra: Mapped[dict[str, Any]] = mapped_column("metadata")

    fingerprint: Mapped[ContentFingerprint | None] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )


class Citation(Captured, Base):
    __tablename__ = "citations"
    __table_args__ = (UniqueConstraint("execution_id", "position"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    execution_id: Mapped[UUID] = mapped_column(_cascade("search_executions.id"))
    position: Mapped[int]
    original_url: Mapped[str]
    canonical_url: Mapped[str]
    extra: Mapped[dict[str, Any]] = mapped_column("metadata")


class FailureReport(Base):
    __tablename__ = "failure_reports"
    __table_args__ = (
        CheckConstraint("baseline_execution_id <> failed_execution_id", name="two_executions"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(ForeignKey("search_sessions.id"), index=True)
    baseline_execution_id: Mapped[UUID] = mapped_column(
        ForeignKey("search_executions.id"), index=True
    )
    failed_execution_id: Mapped[UUID] = mapped_column(
        ForeignKey("search_executions.id"), index=True
    )
    failure_type: Mapped[str] = mapped_column(String(50))
    description: Mapped[str]
    diagnosis: Mapped[dict[str, Any]]
    created_at: Mapped[datetime] = mapped_column(default=utc_now, index=True)

    session: Mapped[SearchSession] = relationship()
    baseline: Mapped[SearchExecution] = relationship(foreign_keys=[baseline_execution_id])
    failed: Mapped[SearchExecution] = relationship(foreign_keys=[failed_execution_id])


class ReproductionCase(Base):
    __tablename__ = "reproduction_cases"
    __table_args__ = (
        CheckConstraint("data_source IN ('live', 'mock')", name="data_source"),
        Index("ix_reproduction_cases_project_created", "project_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(_cascade("projects.id"))
    failure_report_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("failure_reports.id"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    original_question: Mapped[str | None]
    query: Mapped[str]
    data_source: Mapped[str] = mapped_column(String(10))
    expected_urls: Mapped[list[str]]
    expected_domains: Mapped[list[str]]
    excluded_domains: Mapped[list[str]]
    required_citations: Mapped[list[str]] = mapped_column(server_default="[]")
    search_parameters: Mapped[dict[str, Any]]
    thresholds: Mapped[dict[str, Any]]
    snapshot_as_of: Mapped[str | None] = mapped_column(String(40))
    extra: Mapped[dict[str, Any]] = mapped_column("metadata")
    created_at: Mapped[datetime] = mapped_column(default=utc_now)

    project: Mapped[Project] = relationship()
    failure_report: Mapped[FailureReport | None] = relationship()
    runs: Mapped[list["ReproductionRun"]] = relationship(
        back_populates="case",
        order_by="ReproductionRun.created_at.desc()",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class ReproductionRun(Base):
    __tablename__ = "reproduction_runs"
    __table_args__ = (
        CheckConstraint("status IN ('passed', 'failed', 'error')", name="status"),
        Index("ix_reproduction_runs_case_created", "reproduction_case_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    reproduction_case_id: Mapped[UUID] = mapped_column(_cascade("reproduction_cases.id"))
    execution_id: Mapped[UUID] = mapped_column(ForeignKey("search_executions.id"), index=True)
    status: Mapped[str] = mapped_column(String(10))
    overrides: Mapped[dict[str, Any]]
    result: Mapped[dict[str, Any]]
    created_at: Mapped[datetime] = mapped_column(default=utc_now, index=True)

    case: Mapped[ReproductionCase] = relationship(back_populates="runs")
    execution: Mapped[SearchExecution] = relationship()


class Experiment(Base):
    __tablename__ = "experiments"
    __table_args__ = (
        CheckConstraint("data_source IN ('live', 'mock')", name="data_source"),
        Index("ix_experiments_project_created", "project_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(_cascade("projects.id"))
    name: Mapped[str] = mapped_column(String(200))
    query: Mapped[str]
    data_source: Mapped[str] = mapped_column(String(10))
    search_parameters: Mapped[dict[str, Any]]
    # Labelled by a person. Relevance metrics exist only when this is not empty.
    relevant_urls: Mapped[list[str]]
    created_at: Mapped[datetime] = mapped_column(default=utc_now)

    project: Mapped[Project] = relationship()
    variants: Mapped[list["ExperimentVariant"]] = relationship(
        order_by="ExperimentVariant.position", cascade="all, delete-orphan", passive_deletes=True
    )


class ExperimentVariant(Base):
    """Position 0 is the control."""

    __tablename__ = "experiment_variants"
    __table_args__ = (UniqueConstraint("experiment_id", "position"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    experiment_id: Mapped[UUID] = mapped_column(_cascade("experiments.id"))
    position: Mapped[int]
    name: Mapped[str] = mapped_column(String(200))
    overrides: Mapped[dict[str, Any]]
    execution_id: Mapped[UUID] = mapped_column(ForeignKey("search_executions.id"), index=True)

    execution: Mapped[SearchExecution] = relationship()


IMMUTABLE_TABLES = sorted(
    table.name
    for table in Base.metadata.sorted_tables
    if any(
        issubclass(mapper.class_, Captured) and mapper.local_table is table
        for mapper in Base.registry.mappers
    )
)
