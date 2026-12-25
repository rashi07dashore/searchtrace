# Architecture

```mermaid
flowchart LR
    Agent[Your agent] --> SDK[searchtrace SDK]
    SDK <--> Exa[(Exa API)]
    SDK -->|ExecutionRecord| Files[.searchtrace JSON files]
    SDK -->|ExecutionRecord| API[FastAPI]
    Files -->|searchtrace push| API
    API --> Diagnosis[searchtrace-diagnosis]
    API --> DB[(SQLite or PostgreSQL)]
    API -->|re-runs through the SDK| Exa
    Dashboard[Next.js dashboard] --> API
```

| Part | Path | Responsibility |
|---|---|---|
| SDK | `packages/python-sdk` | Capture, redaction, hashing, URL canonicalization, mock Exa, local files, HTTP |
| Diagnosis | `services/diagnosis` | Pure functions: compare two records, build a report, check a case. No I/O |
| API | `apps/api` | Storage, REST endpoints, running cases and experiments |
| Dashboard | `apps/dashboard` | User interface. Talks only to the API and never sees the Exa key |

Dependencies point one way: API → diagnosis → SDK.

## Terms

- **Session**: one task the agent worked on.
- **Execution**: one search, plus the fetches, citations and answer that followed it.
- **Snapshot**: the immutable record of what that search returned.
- **Failure report**: a baseline and a failed execution, with their diagnosis. The dashboard calls this an investigation.
- **Reproduction case**: a saved search with expectations. A **run** is one attempt at it.

## Interfaces

```python
tracer = SearchTrace.local(project="research-agent")          # JSON files
tracer = SearchTrace.connect(project="research-agent")        # the API

with tracer.session("API migration", question="...") as session:
    execution = session.search(client=exa, query="...", num_results=10)
    execution.response                    # exactly what Exa returned
    execution.fetch(client=exa, urls=[...])
    execution.record_answer("...", citations=[...])

    exa = session.wrap(exa)               # or keep existing calls unchanged

compare(baseline, candidate) -> Comparison      # searchtrace_diagnosis
diagnose(comparison) -> DiagnosisReport
evaluate(expectations, record) -> CaseResult
```

Captured errors are raised again unchanged. A storage failure is logged and never breaks the agent.

## Data model

```mermaid
erDiagram
    PROJECT ||--o{ SEARCH_SESSION : has
    PROJECT ||--o{ SOURCE : knows
    SEARCH_SESSION ||--o{ SEARCH_EXECUTION : has
    SEARCH_EXECUTION ||--o| SEARCH_SNAPSHOT : captured
    SEARCH_SNAPSHOT ||--o{ SEARCH_RESULT : lists
    SOURCE ||--o{ SEARCH_RESULT : "occurs as"
    SEARCH_RESULT ||--o| CONTENT_FINGERPRINT : has
    SEARCH_EXECUTION ||--o{ FETCH_RECORD : made
    FETCH_RECORD ||--o| CONTENT_FINGERPRINT : has
    SEARCH_EXECUTION ||--o{ CITATION : cited
    SEARCH_SESSION ||--o{ FAILURE_REPORT : has
    FAILURE_REPORT ||--o{ REPRODUCTION_CASE : becomes
    REPRODUCTION_CASE ||--o{ REPRODUCTION_RUN : has
    REPRODUCTION_RUN ||--o| SEARCH_EXECUTION : executed
    PROJECT ||--o{ EXPERIMENT : has
    EXPERIMENT ||--o{ EXPERIMENT_VARIANT : has
    EXPERIMENT_VARIANT ||--o| SEARCH_EXECUTION : executed
```

Changes from the original brief, and why:

- `SOURCE` holds a page's identity (project and canonical URL). `SEARCH_RESULT` is one appearance of it.
- Executions store `data_source` (`live` or `mock`), `capture_mode` and the answer's hash.
- Fingerprints store the kind of content hashed and the extraction options.
- `EXPERIMENT` and `EXPERIMENT_VARIANT` hold controlled comparisons.

Snapshots, results and fingerprints reject updates in the ORM and through database triggers. Rows are removed
only by the retention job, which keeps any execution used by a report, case or experiment.
IDs are created by the SDK, so sending the same execution twice stores it once.
All timestamps are UTC.
