"""Alembic environment. Uses the connection from ``db.migrate``, or the configured database."""

from alembic import context
from searchtrace_api.db import make_engine
from searchtrace_api.orm import Base
from searchtrace_api.settings import Settings
from sqlalchemy import Connection


def run(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        render_as_batch=connection.dialect.name == "sqlite",
    )
    with context.begin_transaction():
        context.run_migrations()


provided = context.config.attributes.get("connection")
if provided is not None:
    run(provided)
else:
    with make_engine(Settings().resolved_database_url).begin() as opened:
        run(opened)
