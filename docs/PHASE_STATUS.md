# Phase status

| Phase | Status |
|---|---|
| 0 Foundation | Complete |
| 1 SDK | Complete |
| 2 API and storage | Complete |
| 3 Diagnosis | Complete |
| 4 Dashboard | Complete |
| 5 Regression and experiments | Complete, except that pinned content is verified on mock data only |
| 6 Hardening and release | Complete |

Last checked on 26 December 2026, on Windows 11 with Python 3.12 and Node 24.

## Final checks

`.\scripts\check.ps1 -E2E -Live`, then the PostgreSQL tests on their own: `uv run pytest -m postgres tests/integration`

| Check | Result |
|---|---|
| Format, lint, types, lockfile, secret scan | Pass |
| Unit tests | 88 passed |
| Integration tests, SQLite | 46 passed |
| Integration tests, PostgreSQL 17 | 41 passed |
| Demo against a real server process | 1 passed |
| Live Exa | 1 passed, 1 skipped: this plan does not include Snapshot |
| Dashboard tests | 23 passed |
| Dashboard production build | Pass |
| Browser test in Microsoft Edge, whole workflow | 1 passed |

GitHub Actions also passes: Python on Linux and Windows, PostgreSQL, the dashboard with its browser test, and the
Docker setup.

Checked by hand, before the project was renamed from ExaTrace:

- `docker compose` builds and starts all three services, and the demo runs against them on PostgreSQL.
- The Docker stack refuses unknown hosts and origins, and its log had no errors.
- A copy of only the files git would commit installs with `uv sync` and `npm ci`, and its Python tests pass.
- `pip-audit` and `npm audit` report no known vulnerabilities.

## Problems found on the way

- An experiment could show results under the wrong variant when a search failed. Records are now kept in request order.
- A case looked fixed after a trial run with changed settings. Its status now comes only from runs of the case as saved.
- SQLite could reject simultaneous writes. Writers now take the lock first.

## Known limitations

- **Snapshot is not verified against real historical content.** The Exa plan used for testing answers with
  `SNAPSHOT_NOT_ON_PLAN`. That error is verified live. Pinning and missing versions are verified on the mock.
- **A historical ranking cannot be reproduced.** The dashboard says so wherever a cutoff is used.
- Cases and experiments run one search at a time, inside the request. There are no scheduled runs or alerts.
- Experiments run each request once, so they do not separate an effect from normal variation.
- Cases cannot be edited or deleted. Save a new one instead.
- Citations are checked only on agent runs, since a repeated search produces no answer.
- There is no login. SearchTrace is for one person on one computer.
- The competitive analysis marks what is known only second-hand.
