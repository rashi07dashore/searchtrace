# SearchTrace

**Regression testing for Exa search.** Find out why your AI agent's web search changed, and turn the failure into a test.

> **Why I built it:** when a search agent starts giving worse answers, nothing records what the search used to
> return, so you can't tell what changed or prove that you fixed it.

![Comparing a good run with a bad one, on mock data](docs/images/compare.png)

## The problem

An agent that gave a good answer last month can give a bad one today, although nobody touched the code. The web
changed, the ranking changed, or somebody changed a search setting. Ordinary logs show that the search succeeded.
They don't show that the official guide dropped from rank 1 to rank 3, below a comparison site.

SearchTrace records what each search returned, compares a bad run with a good one, and saves the failure as a test
that you can run again after a fix.

## What is Exa?

[Exa](https://exa.ai) is a search engine and index of the web built for AI agents. An application sends a query to
its API and gets back ranked pages, with their text or highlights if it asks for them. Agents use it to find current
information that a language model doesn't know.

SearchTrace works with these parts of Exa:

| Exa feature | What SearchTrace does with it |
|---|---|
| [Search](https://exa.ai/docs/reference/search) | Records the request, the ranked results and the time taken |
| [Contents](https://exa.ai/docs/reference/get-contents) | Records which pages were read, which failed, and whether their text changed |
| [Snapshot](https://exa.ai/docs/search/snapshot) | Can pin page content to a past date in a test. Exa's free plan does not include it |

More from Exa: [documentation](https://exa.ai/docs) ·
[API keys](https://dashboard.exa.ai/api-keys) ·
[search best practices](https://exa.ai/docs/search/best-practices) ·
[Python SDK](https://github.com/exa-labs/exa-py) ·
[MCP server](https://github.com/exa-labs/exa-mcp-server) ·
[terms of service](https://exa.ai/terms)

SearchTrace is an independent project. It is not made, endorsed or supported by Exa.

## How it works

```mermaid
flowchart LR
    A[Your agent] -->|searches through the SDK| B[1. Capture]
    B --> C[2. Compare<br>good run and bad run]
    C --> D[3. Investigate<br>facts and possible causes]
    D --> E[4. Regression test<br>expected sources]
    E -->|try a fix, run again| E
    B --> F[5. Experiment<br>change one setting]
```

1. **Capture.** A small Python SDK wraps your Exa calls. It records searches, page fetches and citations, and
   returns exactly what Exa returned.
2. **Compare.** Pick two runs and see which sources were added or dropped, how ranks moved, which pages changed, and
   which settings differ.
3. **Investigate.** SearchTrace lists the observed facts, each linked to its evidence. Possible explanations are kept
   apart, each with a way to test it.
4. **Test.** Say what you expect: these sources, in the top 5, nothing from that domain. Run it, try a fix, and see
   whether it passes.
5. **Experiment.** Repeat a search with changed settings and see what each change does.

Everything runs on your computer: a FastAPI server, a Next.js dashboard, and SQLite or PostgreSQL. You need no
SearchTrace account, and captured data is not sent to a language model.

![A regression test that failed, then passed with a fix, on mock data](docs/images/case.png)

## Ways to use it

| You want to | Use |
|---|---|
| Find out why an agent's answer got worse | Compare the bad run with an earlier good one |
| Make sure an official source keeps appearing | A case with an expected source and a top-K limit |
| Keep unwanted sites out of your results | A case with excluded domains |
| Check that your agent still cites the right page | A case with required citations, checked against an agent run |
| Choose between search types or filters | An experiment, with the sources you consider relevant |
| Check a settings change before release | Run your saved cases with that change |
| Build or demo without a key | The mock mode, which needs no network |
| Run cases from a script | The [REST API](docs/API.md) |

## Quick start, without an Exa key

You need [uv](https://docs.astral.sh/uv/) and Node.js 20.9 or later.
On Windows, [docs/SETUP_WINDOWS.md](docs/SETUP_WINDOWS.md) covers every step.

Start the API from the repository folder:

```powershell
uv sync
uv run searchtrace-api serve
```

In a second terminal, start the dashboard and leave it running:

```powershell
cd apps/dashboard
npm ci
npm run build
npm start
```

In a third, run the demo from the repository folder. It plays through the whole workflow and prints links to the
results:

```powershell
uv run python examples/research-agent/demo.py
```

Then open http://127.0.0.1:3000. The demo's web pages are fictional, and mock data is labelled everywhere.

To use Docker instead, including PostgreSQL, run `docker compose up --build`.

## Use it in your agent

Copy `.env.example` to `.env` and set `EXA_API_KEY` to your own key. SearchTrace is not on PyPI yet, so install the
SDK from your copy of this repository: `pip install ./packages/python-sdk python-dotenv`.

```python
import os

from dotenv import load_dotenv
from exa_py import Exa
from searchtrace import SearchTrace

load_dotenv()
exa = Exa(api_key=os.environ["EXA_API_KEY"])

with (
    SearchTrace.connect(project="my-agent", application_version="1.4.0") as tracer,
    tracer.session("Migration research", question="What changed in v2?") as session,
):
    execution = session.search(exa, "library v2 breaking changes", num_results=5)
    urls = [item.url for item in execution.response.results[:3]]
    pages = execution.fetch(exa, urls, text=True)
    execution.record_answer("Timeouts are now in seconds.", citations=urls[:1])
```

- **Already have Exa calls?** `exa = session.wrap(exa)` records them without other changes.
- **Is the API not running?** Captures go to `.searchtrace/`, and `uv run searchtrace push` sends them later.
- **Does something in SearchTrace fail?** It is logged, and your agent carries on. Errors from Exa reach your code
  unchanged.

A short live example, which uses a few Exa credits:

```powershell
uv run python examples/research-agent/agent.py --mode live --api --question "SQLAlchemy 2.0 migration steps"
```

## What it cannot do

- **It cannot bring back an old ranking.** Snapshot pins page *content* to a date. Exa still ranks with current
  signals, so sources and their order can differ. Pinning has been tested on mock data only.
- **It does not prove causes.** It shows what differs and suggests explanations to test.
- **It does not judge quality by itself.** Recall and precision use only the sources you label as relevant.
- **It works with Exa only**, and the SDK is for Python only.
- **It has no login.** It accepts connections from your own computer only. Do not expose it to a network.

## Your data and your key

- By default SearchTrace stores queries, URLs, titles, ranks, dates and content *hashes*, but not page text. Set
  `SEARCHTRACE_CAPTURE_MODE=content` to store text too.
- `SEARCHTRACE_RETENTION_DAYS` deletes old captures.
- Your Exa key stays in the environment or `.env`, which git ignores. It is never stored, logged or sent to the
  browser. See [docs/SECURITY.md](docs/SECURITY.md).
- Exa's [terms](https://exa.ai/terms) apply to the results you collect. Read them before you publish or share any.

## Project layout

| Path | Contents |
|---|---|
| `packages/python-sdk` | The SDK and the mock version of Exa |
| `services/diagnosis` | Comparison, diagnosis and test checks |
| `apps/api` | The server and database |
| `apps/dashboard` | The web interface |
| `examples/research-agent` | An example agent and the demo |

More: [architecture](docs/ARCHITECTURE.md) · [API](docs/API.md) · [design decisions](docs/PRODUCT_DECISIONS.md) ·
[similar tools](docs/COMPETITIVE_ANALYSIS.md) · [test results and limitations](docs/PHASE_STATUS.md)

To run every check: `.\scripts\check.ps1 -E2E`

## License

[MIT](LICENSE)
