"""Run the server or manage its database."""

import argparse
import sys

import uvicorn
from pydantic import ValidationError

from searchtrace_api.app import create_app
from searchtrace_api.db import Sessions, make_engine, migrate
from searchtrace_api.logs import configure_logging
from searchtrace_api.retention import prune
from searchtrace_api.settings import Settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="searchtrace-api", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="update the database and start the API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    commands.add_parser("migrate", help="update the database and exit")
    clean = commands.add_parser("prune", help="delete old captures that nothing refers to")
    clean.add_argument("--days", type=int, help="default: SEARCHTRACE_RETENTION_DAYS")
    options = parser.parse_args(argv)

    try:
        settings = Settings()
    except ValidationError as error:
        sys.stderr.write(f"Invalid configuration: {error}\n")
        return 2
    key = settings.exa_api_key
    configure_logging((key.get_secret_value(),) if key else ())
    if options.command == "migrate":
        migrate(make_engine(settings.resolved_database_url))
        return 0
    if options.command == "prune":
        days = options.days or settings.retention_days
        if not days or days < 1:
            sys.stderr.write("Pass --days or set SEARCHTRACE_RETENTION_DAYS.\n")
            return 2
        engine = make_engine(settings.resolved_database_url)
        migrate(engine)
        with Sessions(engine).write.begin() as db:
            prune(db, days)
        return 0
    uvicorn.run(create_app(settings), host=options.host, port=options.port, log_config=None)
    return 0
