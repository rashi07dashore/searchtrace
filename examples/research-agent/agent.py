"""A small research agent, instrumented with SearchTrace.

It searches, reads the top pages and writes a cited answer. The answer is extractive: it
quotes the sentences that share most words with the question. No language model is used.

    uv run python examples/research-agent/agent.py --mode mock
"""

import argparse
import os
import re
import sys
from typing import Any

from dotenv import load_dotenv
from exa_py import Exa
from searchtrace import Execution, MockExa, SearchTrace, Session
from searchtrace.mock import LATEST_DATE

QUESTION = "What API changes does the Lumen v2 migration need?"


def make_client(mode: str, world_date: str = LATEST_DATE) -> Exa:
    if mode == "mock":
        return MockExa(world_date)
    key = os.environ.get("EXA_API_KEY")
    if not key:
        sys.exit("Live mode needs EXA_API_KEY. Add it to .env, or use --mode mock.")
    return Exa(api_key=key, timeout=60)


def research(
    session: Session, client: Exa, question: str, *, read: int = 3, **options: Any
) -> tuple[Execution, str]:
    """Search, fetch and answer. ``options`` go to Exa unchanged."""
    execution = session.search(client, question, **options)
    urls = [item.url for item in execution.response.results[:read]]
    pages = execution.fetch(client, urls, text=True).results if urls else []
    answer, citations = answer_from(question, pages)
    execution.record_answer(answer, citations)
    execution.finish()
    return execution, answer


def answer_from(question: str, pages: list[Any]) -> tuple[str, list[str]]:
    words = set(re.findall(r"\w+", question.lower()))
    lines, citations = [], []
    for page in pages:
        sentences = re.split(r"(?<=[.!?])\s+", (page.text or "").strip())
        best = max(sentences, key=lambda s: len(words & set(re.findall(r"\w+", s.lower()))))
        if best:
            citations.append(page.url)
            lines.append(f"{' '.join(best.split())[:300]} [{len(citations)}]")
    return "\n".join(lines) or "No evidence found.", citations


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--question", default=QUESTION)
    parser.add_argument("--mode", choices=["mock", "live"], default="mock")
    parser.add_argument("--world-date", default=LATEST_DATE, help="mock mode: the date to simulate")
    parser.add_argument("--type", default="auto", help="Exa search type")
    parser.add_argument("--num-results", type=int, default=5)
    parser.add_argument("--api", action="store_true", help="send to the API, not local files")
    args = parser.parse_args()

    load_dotenv()
    client = make_client(args.mode, args.world_date)
    connect = SearchTrace.connect if args.api else SearchTrace.local
    with (
        connect(project="research-agent", application_version="example-1") as tracer,
        tracer.session("Library migration research", question=args.question) as session,
    ):
        execution, answer = research(
            session,
            client,
            args.question,
            type=args.type,
            num_results=args.num_results,
            contents={"highlights": True},
        )
    label = "MOCK DATA, not Exa results" if args.mode == "mock" else "live Exa results"
    print(f"[{label}]\n\n{answer}\n")
    record = execution.record
    if record is None:
        sys.exit("The execution could not be captured; see the log above.")
    for number, citation in enumerate(record.citations, start=1):
        print(f"[{number}] {citation.original_url}")
    print(f"\nCaptured execution {record.id} ({record.status}, {record.duration_ms:.0f} ms)")


if __name__ == "__main__":
    main()
