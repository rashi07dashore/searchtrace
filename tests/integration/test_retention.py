from datetime import timedelta

from searchtrace.models import utc_now
from searchtrace_api import orm
from searchtrace_api.retention import prune
from sqlalchemy import func, select

OLD, NEW = {"world": "2026-06-01"}, {"world": "2026-12-01"}


def test_prune_keeps_recent_and_referenced_executions(api, capture, monkeypatch):
    kept = capture(OLD, NEW)
    body = {"baseline_execution_id": str(kept[0].id), "failed_execution_id": str(kept[1].id)}
    investigation = api.post("/api/v1/investigations", json=body).json()
    capture({"fetch": ["https://docs.lumen.example/client"]}, {"query": "quickstart"})

    def count(db, table):
        return db.scalar(select(func.count()).select_from(table))

    with api.app.state.sessions.write.begin() as db:
        assert prune(db, 1) == 0
    later = utc_now() + timedelta(days=30)
    monkeypatch.setattr("searchtrace_api.retention.utc_now", lambda: later)
    with api.app.state.sessions.write.begin() as db:
        assert prune(db, 7) == 2
        assert count(db, orm.SearchExecution) == 2
        assert count(db, orm.SearchSession) == 1
        assert count(db, orm.FetchRecord) == 0
        assert count(db, orm.Source) == len(
            {r.canonical_url for item in kept for r in item.snapshot.results}
        )
    assert api.get(f"/api/v1/investigations/{investigation['id']}").status_code == 200
