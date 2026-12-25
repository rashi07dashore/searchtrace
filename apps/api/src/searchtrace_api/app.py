"""The FastAPI application."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from sqlalchemy import text
from starlette.middleware.trustedhost import TrustedHostMiddleware

from searchtrace_api import __version__
from searchtrace_api.db import Sessions, make_engine, migrate
from searchtrace_api.deps import Db
from searchtrace_api.errors import error_response, install_error_handlers
from searchtrace_api.retention import prune
from searchtrace_api.routes import captures, cases, experiments, investigations, system
from searchtrace_api.search import make_exa_factory
from searchtrace_api.settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    engine = make_engine(settings.resolved_database_url)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        migrate(engine)
        if settings.retention_days:
            with app.state.sessions.write.begin() as db:
                prune(db, settings.retention_days)
        yield
        engine.dispose()

    app = FastAPI(
        title="SearchTrace API",
        version=__version__,
        description="Store captured searches, compare them and turn failures into tests.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.sessions = Sessions(engine)
    app.state.make_exa = make_exa_factory(settings)
    install_error_handlers(app)

    @app.middleware("http")
    async def guard(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # Other websites can make a browser send requests here. They cannot hide their origin.
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).hostname not in settings.allowed_hosts:
            return error_response(403, "forbidden_origin", "This origin is not allowed.")
        length = request.headers.get("content-length", "0")
        if request.method == "POST" and not (
            length.isdigit() and int(length) <= settings.max_body_bytes
        ):
            return error_response(413, "too_large", "The request body is too large.")
        if request.method == "POST" and "content-length" not in request.headers:
            return error_response(411, "length_required", "Content-Length is required.")
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)

    @app.get("/health", tags=["system"])
    def health(db: Db) -> dict[str, str]:
        db.execute(text("SELECT 1"))
        return {"status": "ok"}

    for module in (captures, investigations, cases, experiments, system):
        app.include_router(module.router, prefix="/api/v1")
    return app
