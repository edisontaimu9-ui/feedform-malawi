import pytest
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db, get_engine, get_session_factory


@pytest.fixture(autouse=True)
def _fresh_caches(monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/unused")
    for fn in (get_settings, get_engine, get_session_factory):
        fn.cache_clear()
    yield
    for fn in (get_settings, get_engine, get_session_factory):
        fn.cache_clear()


def test_get_db_yields_session_without_connecting() -> None:
    gen = get_db()
    session = next(gen)
    assert isinstance(session, Session)
    assert get_engine().url.drivername == "postgresql+psycopg"
    gen.close()
