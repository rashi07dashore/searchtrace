# Windows setup

For Windows 11 and PowerShell. A folder outside OneDrive works best, since syncing `.venv` and `node_modules` is
slow and can lock files. If you do use OneDrive, set `SEARCHTRACE_DATABASE_URL` in `.env` to a path outside it.

## 1. Tools

```powershell
winget install --id astral-sh.uv --exact
winget install --id OpenJS.NodeJS.LTS --exact
```

Open a new terminal, then check that `uv --version` works and `node --version` shows 20.9 or later.
Docker Desktop is needed only for PostgreSQL.

## 2. Install

From the repository folder:

```powershell
uv sync
Copy-Item .env.example .env
notepad .env
```

`uv sync` downloads Python 3.12 if needed, creates `.venv` and installs everything. There is no need to activate
it, because `uv run` uses it. Put your existing Exa key after `EXA_API_KEY=` for live searches, or leave it empty
to use mock data only.

## 3. Start the API

```powershell
uv run searchtrace-api serve
```

This creates the SQLite database in `.searchtrace` and applies migrations. Check http://127.0.0.1:8000/health.
To migrate without starting: `uv run searchtrace-api migrate`.

## 4. Start the dashboard

In a second terminal:

```powershell
cd apps\dashboard
npm ci
npm run build
npm start
```

Open http://127.0.0.1:3000. For development, `npm run dev` replaces the last two commands.

## 5. Run the example

In a third terminal, from the repository folder:

```powershell
uv run python examples\research-agent\demo.py                       # whole workflow, mock data
uv run python examples\research-agent\agent.py --mode live --api    # one live search, uses credits
```

## 6. Tests

```powershell
.\scripts\check.ps1          # format, lint, types, tests, build
.\scripts\check.ps1 -E2E     # also drives the dashboard in Microsoft Edge
.\scripts\check.ps1 -Live    # also calls Exa. Uses a few cents of credit
```

For the PostgreSQL tests, use a throwaway database, since they wipe it:

```powershell
docker run -d --rm --name searchtrace-test-pg -p 127.0.0.1:55432:5432 -e POSTGRES_USER=test -e POSTGRES_PASSWORD=test -e POSTGRES_DB=test postgres:17-alpine
$env:SEARCHTRACE_TEST_POSTGRES_URL = 'postgresql+psycopg://test:test@127.0.0.1:55432/test'
.\scripts\check.ps1 -Postgres
docker stop searchtrace-test-pg
```

## Everything in Docker

```powershell
docker compose up --build
docker compose down        # keeps the data. Add --volumes to delete it
```

## Problems

| Message | Fix |
|---|---|
| `running scripts is disabled on this system` | `powershell -ExecutionPolicy Bypass -File scripts\check.ps1` |
| `npm.ps1 cannot be loaded` | Use `npm.cmd` in place of `npm` |
| The dashboard says the API is not running | Start step 3 and choose Try again |
| `Live searches need EXA_API_KEY` | Set it in `.env` and restart the API |
| "Your Exa plan does not include Snapshot" | Leave the content cutoff empty, or change your Exa plan |
| Port already in use | API: add `--port 8001`. Then set `$env:SEARCHTRACE_API_URL='http://127.0.0.1:8001'` for the dashboard and example. Dashboard: `npm start -- --port 3001` |
