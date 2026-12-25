"""An API over a freshly migrated database. SQLite by default, PostgreSQL with -m postgres."""

import os
import shutil

import pytest
from fastapi.testclient import TestClient
from searchtrace import MockExa, SearchTrace
from searchtrace_api.app import create_app
from searchtrace_api.db import make_engine, migrate
from searchtrace_api.settings import Settings
from sqlalchemy import text

HOST = "http://localhost"


@pytest.fixture(scope="session")
def migrated_sqlite(tmp_path_factory):
    path = tmp_path_factory.mktemp("template") / "template.db"
    engine = make_engine(f"sqlite:///{path.as_posix()}")
    migrate(engine)
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")
    engine.dispose()
    return path


@pytest.fixture(params=["sqlite", pytest.param("postgresql", marks=pytest.mark.postgres)])
def database_url(request, tmp_path):
    if request.param == "sqlite":
        template = request.getfixturevalue("migrated_sqlite")
        path = shutil.copy(template, tmp_path / "test.db")
        return f"sqlite:///{path.as_posix()}"
    url = os.environ.get("SEARCHTRACE_TEST_POSTGRES_URL")
    if not url:
        pytest.fail("SEARCHTRACE_TEST_POSTGRES_URL is not set")
    engine = make_engine(url)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    engine.dispose()
    return url


@pytest.fixture
def make_api(database_url):
    clients = []

    def build(**options):
        settings = Settings(database_url=database_url, environment="test", **options)
        client = TestClient(create_app(settings), base_url=HOST, raise_server_exceptions=False)
        clients.append(client)
        return client.__enter__()

    yield build
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture
def api(make_api):
    return make_api()


@pytest.fixture
def capture(api, make_tracer, sink):
    """Run mock searches and store them. Returns their records."""

    def run(*searches, project="demo", version=None, mode="metadata"):
        start = len(sink.executions)
        tracer = SearchTrace(project, sink, application_version=version, capture_mode=mode)
        with tracer.session("task", question="What changed?") as session:
            for search in searches:
                options = {"contents": {"text": True}, **search}
                exa = MockExa(options.pop("world", "2026-12-01"))
                fetch, cite = options.pop("fetch", None), options.pop("cite", ())
                query = options.pop("query", "Lumen v2 migration API changes")
                execution = session.search(exa, query, **options)
                if fetch:
                    execution.fetch(exa, fetch, text=True)
                if cite:
                    execution.record_answer(f"Answer citing {cite}", cite)
        created = api.post("/api/v1/sessions", json=session.record.model_dump(mode="json"))
        assert created.status_code == 201, created.text
        records = sink.executions[start:]
        for record in records:
            sent = api.post("/api/v1/executions", json=record.model_dump(mode="json"))
            assert sent.status_code == 201, sent.text
        return records

    return run
