import os
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

from alembic import command

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://feedform:feedform_dev@localhost:5432/feedform_test",
)
BACKEND_DIR = Path(__file__).resolve().parent.parent


def _alembic_config(url: str) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    """A migrated test database. Rebuilt from scratch each session via Alembic."""
    eng = create_engine(TEST_DATABASE_URL)
    # The fixture below drops the whole public schema, so refuse anything not clearly a test DB.
    database_name = eng.url.database or ""
    if not database_name.endswith("_test"):
        pytest.exit(
            f"Refusing to wipe database '{database_name}': TEST_DATABASE_URL must name a "
            "database ending in '_test'.",
            returncode=2,
        )
    with eng.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    command.upgrade(_alembic_config(TEST_DATABASE_URL), "head")
    yield eng
    eng.dispose()


@pytest.fixture(autouse=True)
def cheap_password_hashing(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Real scrypt costs about 0.1 s a hash, which would slow every login in the test suite.

    The production cost is asserted, and one real hash is made, in tests/unit/test_passwords.py.
    """
    from app.core import passwords

    monkeypatch.setattr(passwords, "SCRYPT_N", 2**4)
    passwords._dummy_hash.cache_clear()
    yield
    passwords._dummy_hash.cache_clear()


@pytest.fixture
def alembic_cfg() -> Config:
    return _alembic_config(TEST_DATABASE_URL)


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    """Each test runs in a transaction that is rolled back; commit() only releases a savepoint."""
    connection = engine.connect()
    transaction = connection.begin()
    sess = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield sess
    finally:
        sess.close()
        transaction.rollback()
        connection.close()


def _app_client(session: Session) -> Iterator[TestClient]:
    from app.db.session import get_db
    from app.main import app

    app.dependency_overrides[get_db] = lambda: session
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def anon_client(session: Session) -> Iterator[TestClient]:
    """Nobody signed in and no client header: what a stranger's browser sends."""
    yield from _app_client(session)


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    """An administrator who is signed in and sends the client header on every request.

    Since 10B2c every route asks for a login, so the many tests of what the routes *do* use
    this. An administrator may do everything, so they see the behaviour the routes had before.
    The tests of who may do what use `anon_client` and `client_for_role`.
    """
    from tests.auth_helpers import CLIENT_HEADERS, make_user, sign_in

    for test_client in _app_client(session):
        make_user(session, "test.admin", role="admin")
        assert sign_in(test_client, "test.admin").status_code == 200
        test_client.headers.update(CLIENT_HEADERS)
        yield test_client


@pytest.fixture
def client_for_role(session: Session) -> Iterator[Callable[[str], TestClient]]:
    """`client_for_role("viewer")` is a client signed in as a new person with that role."""
    from app.db.session import get_db
    from app.main import app
    from tests.auth_helpers import CLIENT_HEADERS, make_user, sign_in

    app.dependency_overrides[get_db] = lambda: session
    with ExitStack() as stack:

        def make(role: str) -> TestClient:
            test_client = stack.enter_context(TestClient(app, raise_server_exceptions=False))
            make_user(session, f"test.{role}", role=role)
            assert sign_in(test_client, f"test.{role}").status_code == 200
            test_client.headers.update(CLIENT_HEADERS)
            return test_client

        yield make
    app.dependency_overrides.clear()
