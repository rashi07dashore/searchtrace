# Competitive analysis

Researched 24 December 2026 from public pages and the installed `exa-py` 2.31.0 source.
"Not stated" means the pages read did not mention it. It does not mean the feature is missing.

## What Exa already provides

| Capability | Source |
|---|---|
| Search and page contents | [docs](https://exa.ai/docs) |
| Historical page content through `snapshotAsOf`, on `/search` (inside `contents`) and `/contents` | [Snapshot docs](https://exa.ai/docs/search/snapshot) |
| An open evaluation harness with 12 suites for search APIs | [exa-labs/benchmarks](https://github.com/exa-labs/benchmarks) |
| An MCP server for search and fetching | [exa-labs/exa-mcp-server](https://github.com/exa-labs/exa-mcp-server) |

### Snapshot facts that shape the design

- It returns "the newest available version stored by that date". A plain date means the start of that day, UTC.
- On `/search` it works with `auto` and `lite` only.
- `livecrawl`, `livecrawlTimeout`, `maxAgeHours` and `subpages` are rejected alongside it.
  `startPublishedDate` and `endPublishedDate` are ignored, with an `IGNORED_FIELD` warning.
- `/search` omits pages with no stored version. `/contents` reports them in `statuses` as `CONTENT_NOT_CACHED`.
- The free plan returns `403 SNAPSHOT_NOT_ON_PLAN`. Developer and Growth plans reach back 8 months.
- **Ranking is not pinned.** "The available page versions, search results and their order can change between requests."

## Adjacent products

| Product | Overlap | What the pages read do not describe |
|---|---|---|
| [Langfuse](https://langfuse.com/docs/evaluation/experiments/experiments-ci-cd) | Traces retrieval steps, turns production traces into dataset items, compares experiment runs, gates CI | Diffs of source sets, ranks or page-content hashes |
| [Arize Phoenix](https://arize.com/docs/phoenix/tracing/llm-traces) | Captures retrieved documents with "score and order", builds datasets from spans, runs experiments | The same diffs between runs |
| [Braintrust](https://www.braintrust.dev/product/evaluate) | Turns traces into dataset rows, diffs experiments, "Build regression tests from real failures" | Retrieved-document comparison |
| [agent-replay](https://github.com/xeeshan16/agent-replay) | Records agent runs, finds the first divergence, gates CI | Search-specific diffs. Tools replay from saved results by default |
| [agent-flight-recorder](https://github.com/DIVA505/agent-flight-recorder) | "Turns a failed agent run into a reusable test" | Live re-execution. Tools answer from saved results |

### Known only from search summaries

These pages could not be read directly, so treat the descriptions as leads.

- [Releval](https://releval.co/): search relevance evaluation with judged results and metrics such as NDCG and MRR, for your own search endpoint. The home page rendered empty and the docs returned 404.
- [rag-contract](https://pypi.org/project/rag-contract/): CI checks on golden queries, including missing documents, rank drops and forbidden documents. **This overlaps directly with our regression checks.** The page was behind a browser challenge.
- `ragcitecheck`: compares cited evidence across repeated runs. The article returned 403.

## Conclusion

Tracing, snapshots, evaluation, result diffs and failure-to-test workflows all exist already, and SearchTrace
does not claim any of them as new. No product we could read covers the whole path for web search:
capture, evidence-linked diff, test case, live re-run. We could not read every candidate, so this is not a
claim that none exists.
