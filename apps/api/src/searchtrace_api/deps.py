"""Request dependencies."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from searchtrace_api.settings import Settings


def get_db(request: Request) -> Iterator[Session]:
    """One transaction per request: committed on success, rolled back on any error."""
    sessions = request.app.state.sessions
    factory = sessions.read if request.method == "GET" else sessions.write
    with factory() as db, db.begin():
        yield db


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


# scope="function" commits before the response is sent, so a client never sees a
# success for a write that then fails.
Db = Annotated[Session, Depends(get_db, scope="function")]
AppSettings = Annotated[Settings, Depends(get_settings)]


class Paging:
    def __init__(
        self,
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> None:
        self.limit = limit
        self.offset = offset


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


def paginate[R](db: Session, query: Select[R], paging: Paging) -> tuple[list[R], int]:
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    rows = db.scalars(query.limit(paging.limit).offset(paging.offset)).unique().all()
    return list(rows), total
