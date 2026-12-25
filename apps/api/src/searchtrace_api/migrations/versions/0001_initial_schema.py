"""initial schema"""

import sqlalchemy as sa
from alembic import op
from searchtrace_api.db import JsonColumn, NullableJson, UtcDateTime

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


IMMUTABLE_TABLES = (
    "citations",
    "content_fingerprints",
    "fetch_records",
    "search_executions",
    "search_results",
    "search_snapshots",
)


def _create_triggers() -> None:
    """Refuse updates to captured data, whichever client makes them."""
    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            """
            CREATE FUNCTION searchtrace_refuse_update() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION '% rows cannot change', TG_TABLE_NAME;
            END $$
            """
        )
        for table in IMMUTABLE_TABLES:
            op.execute(
                f"CREATE TRIGGER {table}_immutable BEFORE UPDATE ON {table} "
                "FOR EACH ROW EXECUTE FUNCTION searchtrace_refuse_update()"
            )
    else:
        for table in IMMUTABLE_TABLES:
            op.execute(
                f"CREATE TRIGGER {table}_immutable BEFORE UPDATE ON {table} "
                f"BEGIN SELECT RAISE(ABORT, '{table} rows cannot change'); END"
            )


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("created_at", UtcDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_projects")),
        sa.UniqueConstraint("name", name=op.f("uq_projects_name")),
    )
    op.create_table(
        "experiments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("query", sa.String(), nullable=False),
        sa.Column("data_source", sa.String(length=10), nullable=False),
        sa.Column("search_parameters", JsonColumn, nullable=False),
        sa.Column("relevant_urls", JsonColumn, nullable=False),
        sa.Column("created_at", UtcDateTime(), nullable=False),
        sa.CheckConstraint(
            "data_source IN ('live', 'mock')", name=op.f("ck_experiments_data_source")
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_experiments_project_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_experiments")),
    )
    with op.batch_alter_table("experiments", schema=None) as batch_op:
        batch_op.create_index(
            "ix_experiments_project_created", ["project_id", "created_at"], unique=False
        )

    op.create_table(
        "search_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("task_name", sa.String(length=500), nullable=False),
        sa.Column("original_question", sa.String(), nullable=True),
        sa.Column("created_at", UtcDateTime(), nullable=False),
        sa.Column("metadata", JsonColumn, nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_search_sessions_project_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_search_sessions")),
    )
    with op.batch_alter_table("search_sessions", schema=None) as batch_op:
        batch_op.create_index(
            "ix_search_sessions_project_created", ["project_id", "created_at"], unique=False
        )

    op.create_table(
        "sources",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("url_hash", sa.String(length=64), nullable=False),
        sa.Column("canonical_url", sa.String(), nullable=False),
        sa.Column("domain", sa.String(length=255), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name=op.f("fk_sources_project_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sources")),
        sa.UniqueConstraint("project_id", "url_hash", name=op.f("uq_sources_project_id")),
    )
    with op.batch_alter_table("sources", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_sources_domain"), ["domain"], unique=False)

    op.create_table(
        "search_executions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("execution_name", sa.String(length=500), nullable=False),
        sa.Column("query", sa.String(), nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("data_source", sa.String(length=10), nullable=False),
        sa.Column("capture_mode", sa.String(length=10), nullable=False),
        sa.Column("search_type", sa.String(length=50), nullable=False),
        sa.Column("parameters", JsonColumn, nullable=False),
        sa.Column("application_version", sa.String(), nullable=True),
        sa.Column("started_at", UtcDateTime(), nullable=False),
        sa.Column("completed_at", UtcDateTime(), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("duration_ms", sa.Double(), nullable=False),
        sa.Column("error", NullableJson, nullable=True),
        sa.Column("answer_hash", sa.String(length=64), nullable=True),
        sa.Column("answer_length", sa.Integer(), nullable=True),
        sa.Column("answer_text", sa.String(), nullable=True),
        sa.Column("metadata", JsonColumn, nullable=False),
        sa.CheckConstraint(
            "data_source IN ('live', 'mock')", name=op.f("ck_search_executions_data_source")
        ),
        sa.CheckConstraint(
            "status IN ('success', 'partial', 'error')", name=op.f("ck_search_executions_status")
        ),
        sa.CheckConstraint("duration_ms >= 0", name=op.f("ck_search_executions_duration")),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["search_sessions.id"],
            name=op.f("fk_search_executions_session_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_search_executions")),
    )
    with op.batch_alter_table("search_executions", schema=None) as batch_op:
        batch_op.create_index(
            "ix_search_executions_session_started", ["session_id", "started_at"], unique=False
        )
        batch_op.create_index("ix_search_executions_started", ["started_at"], unique=False)

    op.create_table(
        "citations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("execution_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("original_url", sa.String(), nullable=False),
        sa.Column("canonical_url", sa.String(), nullable=False),
        sa.Column("metadata", JsonColumn, nullable=False),
        sa.ForeignKeyConstraint(
            ["execution_id"],
            ["search_executions.id"],
            name=op.f("fk_citations_execution_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_citations")),
        sa.UniqueConstraint("execution_id", "position", name=op.f("uq_citations_execution_id")),
    )
    op.create_table(
        "experiment_variants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("experiment_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("overrides", JsonColumn, nullable=False),
        sa.Column("execution_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["execution_id"],
            ["search_executions.id"],
            name=op.f("fk_experiment_variants_execution_id"),
        ),
        sa.ForeignKeyConstraint(
            ["experiment_id"],
            ["experiments.id"],
            name=op.f("fk_experiment_variants_experiment_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_experiment_variants")),
        sa.UniqueConstraint(
            "experiment_id", "position", name=op.f("uq_experiment_variants_experiment_id")
        ),
    )
    with op.batch_alter_table("experiment_variants", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_experiment_variants_execution_id"), ["execution_id"], unique=False
        )

    op.create_table(
        "failure_reports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("baseline_execution_id", sa.Uuid(), nullable=False),
        sa.Column("failed_execution_id", sa.Uuid(), nullable=False),
        sa.Column("failure_type", sa.String(length=50), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("diagnosis", JsonColumn, nullable=False),
        sa.Column("created_at", UtcDateTime(), nullable=False),
        sa.CheckConstraint(
            "baseline_execution_id <> failed_execution_id",
            name=op.f("ck_failure_reports_two_executions"),
        ),
        sa.ForeignKeyConstraint(
            ["baseline_execution_id"],
            ["search_executions.id"],
            name=op.f("fk_failure_reports_baseline_execution_id"),
        ),
        sa.ForeignKeyConstraint(
            ["failed_execution_id"],
            ["search_executions.id"],
            name=op.f("fk_failure_reports_failed_execution_id"),
        ),
        sa.ForeignKeyConstraint(
            ["session_id"], ["search_sessions.id"], name=op.f("fk_failure_reports_session_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_failure_reports")),
    )
    with op.batch_alter_table("failure_reports", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_failure_reports_baseline_execution_id"),
            ["baseline_execution_id"],
            unique=False,
        )
        batch_op.create_index(
            batch_op.f("ix_failure_reports_created_at"), ["created_at"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_failure_reports_failed_execution_id"),
            ["failed_execution_id"],
            unique=False,
        )
        batch_op.create_index(
            batch_op.f("ix_failure_reports_session_id"), ["session_id"], unique=False
        )

    op.create_table(
        "fetch_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("execution_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("original_url", sa.String(), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("duration_ms", sa.Double(), nullable=False),
        sa.Column("error", NullableJson, nullable=True),
        sa.Column("metadata", JsonColumn, nullable=False),
        sa.CheckConstraint("status IN ('success', 'error')", name=op.f("ck_fetch_records_status")),
        sa.ForeignKeyConstraint(
            ["execution_id"],
            ["search_executions.id"],
            name=op.f("fk_fetch_records_execution_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fetch_records")),
        sa.UniqueConstraint("execution_id", "position", name=op.f("uq_fetch_records_execution_id")),
    )
    op.create_table(
        "search_snapshots",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("execution_id", sa.Uuid(), nullable=False),
        sa.Column("captured_at", UtcDateTime(), nullable=False),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("response_metadata", JsonColumn, nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("result_count", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["execution_id"],
            ["search_executions.id"],
            name=op.f("fk_search_snapshots_execution_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_search_snapshots")),
        sa.UniqueConstraint("execution_id", name=op.f("uq_search_snapshots_execution_id")),
    )
    with op.batch_alter_table("search_snapshots", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_search_snapshots_request_fingerprint"),
            ["request_fingerprint"],
            unique=False,
        )

    op.create_table(
        "reproduction_cases",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("failure_report_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("original_question", sa.String(), nullable=True),
        sa.Column("query", sa.String(), nullable=False),
        sa.Column("data_source", sa.String(length=10), nullable=False),
        sa.Column("expected_urls", JsonColumn, nullable=False),
        sa.Column("expected_domains", JsonColumn, nullable=False),
        sa.Column("excluded_domains", JsonColumn, nullable=False),
        sa.Column("search_parameters", JsonColumn, nullable=False),
        sa.Column("thresholds", JsonColumn, nullable=False),
        sa.Column("snapshot_as_of", sa.String(length=40), nullable=True),
        sa.Column("metadata", JsonColumn, nullable=False),
        sa.Column("created_at", UtcDateTime(), nullable=False),
        sa.CheckConstraint(
            "data_source IN ('live', 'mock')", name=op.f("ck_reproduction_cases_data_source")
        ),
        sa.ForeignKeyConstraint(
            ["failure_report_id"],
            ["failure_reports.id"],
            name=op.f("fk_reproduction_cases_failure_report_id"),
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_reproduction_cases_project_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reproduction_cases")),
    )
    with op.batch_alter_table("reproduction_cases", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_reproduction_cases_failure_report_id"),
            ["failure_report_id"],
            unique=False,
        )
        batch_op.create_index(
            "ix_reproduction_cases_project_created", ["project_id", "created_at"], unique=False
        )

    op.create_table(
        "search_results",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("snapshot_id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("original_url", sa.String(), nullable=False),
        sa.Column("canonical_url", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=True),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("domain", sa.String(length=255), nullable=False),
        sa.Column("published_at", sa.String(), nullable=True),
        sa.Column("highlights", JsonColumn, nullable=False),
        sa.Column("metadata", JsonColumn, nullable=False),
        sa.ForeignKeyConstraint(
            ["snapshot_id"],
            ["search_snapshots.id"],
            name=op.f("fk_search_results_snapshot_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"], ["sources.id"], name=op.f("fk_search_results_source_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_search_results")),
        sa.UniqueConstraint("snapshot_id", "rank", name=op.f("uq_search_results_snapshot_id")),
    )
    with op.batch_alter_table("search_results", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_search_results_source_id"), ["source_id"], unique=False
        )

    op.create_table(
        "content_fingerprints",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("search_result_id", sa.Uuid(), nullable=True),
        sa.Column("fetch_record_id", sa.Uuid(), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("hash_algorithm", sa.String(length=20), nullable=False),
        sa.Column("content_length", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("extraction", sa.String(), nullable=False),
        sa.Column("captured_at", UtcDateTime(), nullable=False),
        sa.Column("capture_mode", sa.String(length=10), nullable=False),
        sa.Column("content", sa.String(), nullable=True),
        sa.CheckConstraint(
            "capture_mode = 'content' OR content IS NULL",
            name=op.f("ck_content_fingerprints_metadata_only"),
        ),
        sa.CheckConstraint(
            "(search_result_id IS NULL) <> (fetch_record_id IS NULL)",
            name=op.f("ck_content_fingerprints_one_owner"),
        ),
        sa.ForeignKeyConstraint(
            ["fetch_record_id"],
            ["fetch_records.id"],
            name=op.f("fk_content_fingerprints_fetch_record_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["search_result_id"],
            ["search_results.id"],
            name=op.f("fk_content_fingerprints_search_result_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_content_fingerprints")),
        sa.UniqueConstraint(
            "fetch_record_id", name=op.f("uq_content_fingerprints_fetch_record_id")
        ),
        sa.UniqueConstraint(
            "search_result_id", name=op.f("uq_content_fingerprints_search_result_id")
        ),
    )
    with op.batch_alter_table("content_fingerprints", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_content_fingerprints_content_hash"), ["content_hash"], unique=False
        )

    op.create_table(
        "reproduction_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("reproduction_case_id", sa.Uuid(), nullable=False),
        sa.Column("execution_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("overrides", JsonColumn, nullable=False),
        sa.Column("result", JsonColumn, nullable=False),
        sa.Column("created_at", UtcDateTime(), nullable=False),
        sa.CheckConstraint(
            "status IN ('passed', 'failed', 'error')", name=op.f("ck_reproduction_runs_status")
        ),
        sa.ForeignKeyConstraint(
            ["execution_id"],
            ["search_executions.id"],
            name=op.f("fk_reproduction_runs_execution_id"),
        ),
        sa.ForeignKeyConstraint(
            ["reproduction_case_id"],
            ["reproduction_cases.id"],
            name=op.f("fk_reproduction_runs_reproduction_case_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reproduction_runs")),
    )
    with op.batch_alter_table("reproduction_runs", schema=None) as batch_op:
        batch_op.create_index(
            "ix_reproduction_runs_case_created",
            ["reproduction_case_id", "created_at"],
            unique=False,
        )
        batch_op.create_index(
            batch_op.f("ix_reproduction_runs_created_at"), ["created_at"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_reproduction_runs_execution_id"), ["execution_id"], unique=False
        )

    _create_triggers()


def downgrade() -> None:
    with op.batch_alter_table("reproduction_runs", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_reproduction_runs_execution_id"))
        batch_op.drop_index(batch_op.f("ix_reproduction_runs_created_at"))
        batch_op.drop_index("ix_reproduction_runs_case_created")

    op.drop_table("reproduction_runs")
    with op.batch_alter_table("content_fingerprints", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_content_fingerprints_content_hash"))

    op.drop_table("content_fingerprints")
    with op.batch_alter_table("search_results", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_search_results_source_id"))

    op.drop_table("search_results")
    with op.batch_alter_table("reproduction_cases", schema=None) as batch_op:
        batch_op.drop_index("ix_reproduction_cases_project_created")
        batch_op.drop_index(batch_op.f("ix_reproduction_cases_failure_report_id"))

    op.drop_table("reproduction_cases")
    with op.batch_alter_table("search_snapshots", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_search_snapshots_request_fingerprint"))

    op.drop_table("search_snapshots")
    op.drop_table("fetch_records")
    with op.batch_alter_table("failure_reports", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_failure_reports_session_id"))
        batch_op.drop_index(batch_op.f("ix_failure_reports_failed_execution_id"))
        batch_op.drop_index(batch_op.f("ix_failure_reports_created_at"))
        batch_op.drop_index(batch_op.f("ix_failure_reports_baseline_execution_id"))

    op.drop_table("failure_reports")
    with op.batch_alter_table("experiment_variants", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_experiment_variants_execution_id"))

    op.drop_table("experiment_variants")
    op.drop_table("citations")
    with op.batch_alter_table("search_executions", schema=None) as batch_op:
        batch_op.drop_index("ix_search_executions_started")
        batch_op.drop_index("ix_search_executions_session_started")

    op.drop_table("search_executions")
    with op.batch_alter_table("sources", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_sources_domain"))

    op.drop_table("sources")
    with op.batch_alter_table("search_sessions", schema=None) as batch_op:
        batch_op.drop_index("ix_search_sessions_project_created")

    op.drop_table("search_sessions")
    with op.batch_alter_table("experiments", schema=None) as batch_op:
        batch_op.drop_index("ix_experiments_project_created")

    op.drop_table("experiments")
    op.drop_table("projects")
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP FUNCTION searchtrace_refuse_update()")
