# Product decisions

## Hypothesis

Developers whose agents depend on web search lose time working out *why* the evidence changed. General
tracing tools show both runs but leave the comparison to the reader. A tool that knows what a search is can
compare request, sources, ranks and content, say what it cannot tell, and save the failure as a test that
runs the live search again.

## What SearchTrace will not build

- A search engine, search proxy, MCP server or RAG framework
- A replacement for Exa Snapshot, or an archive of page versions
- General LLM tracing, prompt management or LLM judges
- Benchmarks of search providers
- Accounts, billing or hosted multi-tenancy (this release)

## Decisions

| # | Decision | Reason |
|---|---|---|
| 1 | One wire format, `ExecutionRecord`, defined in the SDK and accepted by the API | Local files, HTTP and the database cannot drift apart |
| 2 | The SDK works alone, writing one immutable JSON file per execution | Capture must not need a running server |
| 3 | Metadata mode by default: URLs, titles, ranks and hashes, but no page text, highlights or answers | Captured pages and answers can be sensitive |
| 4 | A content hash records what was hashed (`text` or `highlights`) and with which options | Highlights depend on the query and text can be truncated, so a different hash alone does not prove a page changed |
| 5 | Diagnosis is rule-based. Facts carry evidence links; hypotheses name the facts they rest on | Users must be able to check every statement |
| 6 | Regression cases run the live search again | Replaying saved results would only test the agent, not retrieval |
| 7 | Every record is marked `live` or `mock` | Mock output must never look like Exa output |
| 8 | No fallback from historical to current content | It would present today's page as evidence of the past |
| 9 | URL canonicalization removes only fragments, default ports and known tracking parameters | Other query parameters often select a different page |
| 10 | SQLite by default, PostgreSQL for deployment, one set of migrations | The quickstart should not need Docker |
| 11 | The API listens on localhost and checks the `Host` header; there is no login | It is a local tool, but live runs cost money and other websites must not trigger them |

## Technical limitations

- Exa's ranking cannot be pinned. Two identical requests may differ, and one pair of runs cannot separate a
  real change from normal variation.
- Snapshot needs a paid Exa plan and reaches back 8 months on standard plans.
- Exa returns no reason for a rank, so SearchTrace cannot explain one.
- Content comparison needs both runs to have captured the same kind of content.
- A changed answer with unchanged evidence points downstream, but SearchTrace does not see the model call.

## Assumptions to validate with users

1. Retrieval changes are a frequent cause of agent failures, not a rare one.
2. Teams keep, or can obtain, a known-good run to compare with.
3. Metadata-only capture is enough to diagnose most failures.
4. Expected sources stay stable long enough for the tests to be useful.
5. People will run a separate tool instead of extending their tracing product.
