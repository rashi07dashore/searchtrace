"""The whole SearchTrace workflow on mock data. Start the API first: uv run searchtrace-api serve

    uv run python examples/research-agent/demo.py

The mock web changes between June and December 2026: a comparison site starts to outrank the
official migration guide. Nothing here calls Exa or needs a key.
"""

import os
import sys
from typing import Any

import httpx
from agent import QUESTION, make_client, research
from searchtrace import SearchTrace
from searchtrace.mock import BASELINE_DATE, LATEST_DATE

API = os.environ.get("SEARCHTRACE_API_URL", "http://127.0.0.1:8000")
DASHBOARD = os.environ.get("SEARCHTRACE_DASHBOARD_URL", "http://127.0.0.1:3000")
GUIDE = "https://docs.lumen.example/migration/v2"
SPAM = "aggregator.example"
OPTIONS: dict[str, Any] = {"num_results": 5, "contents": {"highlights": True}}


def run_agent(world_date: str) -> str:
    with (
        SearchTrace.connect(project="demo (mock data)", application_version="demo-1") as tracer,
        tracer.session("Library migration research", question=QUESTION) as session,
    ):
        execution, answer = research(session, make_client("mock", world_date), QUESTION, **OPTIONS)
    if execution.record is None:
        sys.exit("The run could not be captured; see the log above.")
    print(f"   {answer.splitlines()[0]}\n   captured as {execution.record.id}")
    return str(execution.record.id)


def main() -> None:
    with httpx.Client(base_url=f"{API}/api/v1", timeout=60) as http:

        def post(path: str, body: dict[str, Any]) -> Any:
            response = http.post(path, json=body)
            if response.is_error:
                sys.exit(f"{path} failed: {response.text}")
            return response.json()

        try:
            http.get("/server").raise_for_status()
        except httpx.HTTPError as error:
            sys.exit(f"The API at {API} did not answer ({type(error).__name__}). Is it running?")

        print("ALL DATA BELOW IS MOCK DATA, not Exa results.\n")
        print("1. The agent answers a question in June. This is the known-good run.")
        good = run_agent(BASELINE_DATE)
        print("2. The same agent answers it in December.")
        bad = run_agent(LATEST_DATE)

        print("3. Compare them and open an investigation.")
        investigation = post(
            "/investigations",
            {
                "baseline_execution_id": good,
                "failed_execution_id": bad,
                "failure_type": "unwanted_source",
                "description": "The answer now relies on a comparison site.",
            },
        )
        print(f"   {investigation['report']['summary']}")
        for item in investigation["report"]["hypotheses"]:
            print(f"   Possible, not confirmed: {item['statement']}")

        print("4. Convert it to a regression case and run it.")
        case = post(
            "/reproduction-cases",
            {
                "name": "Migration guide without comparison sites",
                "failure_report_id": investigation["id"],
                "expected_urls": [GUIDE],
                "excluded_domains": [SPAM],
            },
        )
        run = f"/reproduction-cases/{case['id']}/run"
        before = post(run, {})
        print(f"   {before['status'].upper()}: {before['result']['summary']}")

        print(f"5. Try a fix: exclude {SPAM}.")
        fix = {"parameters": {"exclude_domains": [SPAM]}}
        after = post(run, {"overrides": fix})
        print(f"   {after['status'].upper()}: {after['result']['summary']}")

        print("6. Measure the change on its own in an experiment.")
        experiment = post(
            "/experiments",
            {
                "name": "Exclude comparison sites",
                "execution_id": bad,
                "relevant_urls": [GUIDE],
                "variants": [{"name": "Without the site", "overrides": fix}],
            },
        )
        for variant in experiment["variants"]:
            metrics = variant["relevance"]
            print(f"   {variant['name']}: reciprocal rank {metrics['reciprocal_rank']:.2f}")

    print("\nWith the dashboard running, see:")
    print(f"   {DASHBOARD}/investigations/{investigation['id']}")
    print(f"   {DASHBOARD}/reproduction-cases/{case['id']}")
    print(f"   {DASHBOARD}/experiments/{experiment['id']}")


if __name__ == "__main__":
    main()
