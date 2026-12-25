"""Command line: list local captures and send them to the API."""

import argparse
import sys

import httpx

from searchtrace.sinks import DEFAULT_API_URL, DEFAULT_DIRECTORY, ApiClient, LocalStore


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="searchtrace", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (("list", "show local captures"), ("push", "send local captures to the API")):
        command = commands.add_parser(name, help=text)
        command.add_argument("--directory", default=DEFAULT_DIRECTORY)
        if name == "push":
            command.add_argument("--url", default=DEFAULT_API_URL)
    options = parser.parse_args(argv)

    captured = list(LocalStore(options.directory).read())
    if options.command == "list":
        for session, executions in captured:
            _say(f"{session.project} / {session.task_name}  ({session.id})")
            for item in executions:
                count = item.snapshot.result_count if item.snapshot else 0
                _say(
                    f"  {item.id}  {item.status:<7} {item.data_source:<4} {count:>3} results  "
                    f"{item.query}"
                )
        _say(f"{len(captured)} sessions")
        return 0

    client = ApiClient(options.url)
    try:
        for session, executions in captured:
            client.send_session(session)
            for item in executions:
                client.send_execution(item)
    except httpx.HTTPError as error:
        sys.stderr.write(f"Could not send captures to {options.url}: {error}\n")
        return 1
    finally:
        client.close()
    _say(f"Sent {len(captured)} sessions with {sum(len(e) for _, e in captured)} executions.")
    return 0


def _say(text: str) -> None:
    sys.stdout.write(text + "\n")
