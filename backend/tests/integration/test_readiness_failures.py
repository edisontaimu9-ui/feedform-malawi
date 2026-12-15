from collections.abc import Iterator

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.main import app


def test_unreachable_database_returns_503() -> None:
    dead_engine = create_engine(
        "postgresql+psycopg://x:y@127.0.0.1:1/none", connect_args={"connect_timeout": 2}
    )

    def dead_session() -> Iterator[Session]:
        with Session(bind=dead_engine) as s:
            yield s

    app.dependency_overrides[get_db] = dead_session
    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            r = c.get("/api/v1/health/ready")
    finally:
        app.dependency_overrides.clear()
        dead_engine.dispose()
    assert r.status_code == 503
    err = r.json()["error"]
    assert err["code"] == "SERVICE_UNAVAILABLE"
    assert "not reachable" in err["message"]


def test_unmigrated_database_returns_503_with_hint(client: TestClient, session: Session) -> None:
    session.execute(text("ALTER TABLE alembic_version RENAME TO alembic_version_hidden"))
    r = client.get("/api/v1/health/ready")
    assert r.status_code == 503
    assert "alembic upgrade head" in r.json()["error"]["message"]
