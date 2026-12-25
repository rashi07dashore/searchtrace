# Security

SearchTrace is a local tool for one user. It has no login.

## What protects you

| Risk | Protection |
|---|---|
| The Exa key leaks | Read from the environment or `.env` only. Never stored, logged, returned by the API or sent to the browser. Keys and tokens in captured parameters and errors are redacted |
| The key is committed | `.env` is ignored by git and by Docker builds. `scripts/check_secrets.py` runs in CI and in `check.ps1` |
| Another website uses your local server, for example to spend credits | The API and dashboard refuse unknown `Host` and `Origin` values, and the dashboard cannot be framed |
| Someone on your network connects | Servers and Compose ports listen on 127.0.0.1 |
| A captured URL is malicious | Only `http` and `https` URLs become links. React escapes all captured text |
| Captures are changed later | Snapshots, results and fingerprints refuse updates, in the application and by database trigger |
| Private text ends up in logs | Validation errors omit the rejected input and database errors omit their values |
| Oversized requests | Bodies are limited to 20 MB by default |

## What does not

- Anyone who can use your account on this computer can read the database and `.env`.
- Queries, questions, titles and URLs are stored in every mode, and can be private.
- The default PostgreSQL password in `docker-compose.yml` is public. The database port is not published. Set
  `SEARCHTRACE_DB_PASSWORD` before the first start to change it.
- Before exposing SearchTrace to a network, put it behind a proxy that adds authentication and TLS.

If a key was ever pasted into a chat, a ticket or a commit, replace it in the Exa dashboard.
