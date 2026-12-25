# API

Interactive documentation is at http://127.0.0.1:8000/docs while the API runs. All paths below start with `/api/v1`.

| Method and path | Purpose |
|---|---|
| `POST, GET /projects` | Create and list projects |
| `POST, GET /sessions`, `GET /sessions/{id}` | One task of an agent |
| `POST, GET /executions`, `GET /executions/{id}` | One captured search. Posting the same ID again changes nothing |
| `POST /executions/compare` | Compare two executions without saving anything |
| `POST, GET /investigations`, `GET /investigations/{id}` | A failure with its diagnosis |
| `POST, GET /reproduction-cases`, `GET /reproduction-cases/{id}` | A saved search with expectations, and its runs |
| `POST /reproduction-cases/{id}/run` | Search again and check. **Live cases use Exa credits** |
| `POST /reproduction-cases/{id}/check` | Check an execution your agent already made. Free |
| `GET /reproduction-runs/{id}` | One result |
| `POST, GET /experiments`, `GET /experiments/{id}` | A control and up to 5 variants. **Live experiments use Exa credits** |
| `GET /overview`, `GET /server` | Dashboard totals and server settings, without secrets |

`GET /health` answers without the prefix.

Lists take `limit` (at most 100) and `offset`, and return `items`, `total`, `limit` and `offset`.
Errors look like `{"error": {"code": "not_found", "message": "...", "details": null}}`.

## Trying a fix

```json
POST /reproduction-cases/{id}/run
{"overrides": {"query": null, "parameters": {"exclude_domains": ["spam.example"]}}}
```

Parameters use the names of `Exa.search`. A value of `null` removes a saved setting. `contents` is replaced as a
whole. The saved case does not change.

## Statuses

- `passed`: every check that could be applied succeeded.
- `failed`: at least one check failed.
- `error`: the search failed, or no check could be applied. This never counts as a pass.
