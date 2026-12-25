from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from searchtrace_api.db import alembic_config, make_engine, migrate
from searchtrace_api.migrations.versions import __path__ as versions
from searchtrace_api.orm import IMMUTABLE_TABLES, Base
from sqlalchemy import inspect


def test_migrations_match_the_models_and_can_be_reversed(database_url):
    engine = make_engine(database_url)
    migrate(engine)
    migrate(engine)  # repeating is harmless
    with engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []

    config = alembic_config()
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, "base")
    assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
    migrate(engine)
    engine.dispose()


def test_every_captured_table_has_a_trigger():
    source = "".join(
        path.read_text(encoding="utf-8")
        for path in __import__("pathlib").Path(next(iter(versions))).glob("*.py")
    )
    for table in IMMUTABLE_TABLES:
        assert f'"{table}",' in source
