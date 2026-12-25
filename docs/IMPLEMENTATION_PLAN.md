# Implementation plan

Each phase ends with `scripts/check.ps1` passing and its workflow exercised by hand.

| Phase | Delivers |
|---|---|
| 0 | Research, decisions, architecture, repository |
| 1 | SDK: capture, metadata mode, mock Exa, local files, CLI, example agent |
| 2 | API: schema, migrations, sessions, executions, immutability, HTTP capture |
| 3 | Comparison, evidence-linked reports, investigation endpoints |
| 4 | Dashboard: overview, sessions, executions, comparison, investigations |
| 5 | Regression cases, runs, Snapshot support, experiments |
| 6 | Security review, retention, Docker, CI, demo, clean-install check |

## Dependencies

Python 3.12, `exa-py` 2.31, FastAPI 0.168, SQLAlchemy 2.1, Alembic 1.20, Pydantic 2.14, psycopg 3.3.
Node 24 LTS, Next.js 16, React 19, Tailwind CSS 4, shadcn/ui, Recharts 3. Exact versions are in the lockfiles.
