import inspect
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any, cast

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    """Created lazily so importing the app never opens a database connection."""
    return create_engine(get_settings().database_url, pool_pre_ping=True)


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def get_db() -> Generator[Session]:
    with get_session_factory()() as session:
        yield session


@contextmanager
def open_session(dependency_overrides: dict[Any, Any] | None = None) -> Iterator[Session]:
    """A session for code that runs outside a route (after the response is made).

    It is opened the way a request would open one, including any override of `get_db`, so that
    tests which hand every request one shared session see this code use the same one.
    """
    provider = (dependency_overrides or {}).get(get_db, get_db)
    opened = provider()
    if inspect.isgenerator(opened):
        try:
            yield cast(Session, next(opened))
        finally:
            opened.close()
    else:
        yield cast(Session, opened)
