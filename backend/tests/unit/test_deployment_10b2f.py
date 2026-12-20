"""The deployment files must carry the login settings through (Phase 10B2f).

These read the real ``docker-compose.yml``, ``frontend/nginx.conf`` and ``.env.example``. They do
not start Docker or nginx; the nginx behaviour itself was checked by hand against a real nginx
(see docs/TESTING.md) because CI has neither.
"""

from pathlib import Path

import pytest

from app.core.config import Settings

ROOT = Path(__file__).resolve().parents[3]


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def _backend_block() -> str:
    text = _read("docker-compose.yml")
    start = text.index("\n  backend:")
    end = text.index("\n  frontend:")
    return text[start:end]


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("APP_ENV", "DATABASE_URL", "SESSION_COOKIE_SECURE", "CLIENT_IP_HEADER"):
        monkeypatch.delenv(name, raising=False)


def test_compose_passes_the_login_settings_to_the_api() -> None:
    block = _backend_block()
    assert "APP_ENV: ${APP_ENV:-development}" in block
    assert "SESSION_COOKIE_SECURE: ${SESSION_COOKIE_SECURE:-}" in block
    assert "CLIENT_IP_HEADER: ${CLIENT_IP_HEADER:-}" in block


def test_compose_defaults_keep_local_use_unchanged() -> None:
    """With no .env file: development, cookie not forced Secure, no proxy header trusted."""
    block = _backend_block()
    assert "APP_ENV: development" not in block  # no longer fixed; the default is the same
    settings = Settings(_env_file=None, app_env="development", session_cookie_secure=None)  # type: ignore[call-arg]
    assert settings.cookie_secure is False
    assert settings.docs_enabled is True
    assert settings.client_ip_header == ""


def test_a_server_env_file_gives_a_secure_production_api(monkeypatch: pytest.MonkeyPatch) -> None:
    """What the server's .env asks for (docs/DEPLOYMENT.md) is accepted and does what it says."""
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql://feedform:a-real-secret@db:5432/feedform")
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "true")
    monkeypatch.setenv("CLIENT_IP_HEADER", "X-Forwarded-For")
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert settings.cookie_secure is True
    assert settings.docs_enabled is False
    assert settings.client_ip_header == "X-Forwarded-For"


def test_nginx_forwards_one_client_address_not_a_growing_list() -> None:
    conf = _read("frontend/nginx.conf")
    # Appending its own neighbour's address would make the API's "last value" the proxy for everybody.
    assert "$proxy_add_x_forwarded_for" not in conf
    assert "map $http_x_forwarded_for $feedform_client_ip" in conf
    assert "proxy_set_header X-Forwarded-For $feedform_client_ip;" in conf
    assert "proxy_set_header X-Real-IP $feedform_client_ip;" in conf
    assert "default $remote_addr;" in conf


def test_the_env_example_names_the_server_settings_and_no_longer_says_there_is_no_login() -> None:
    text = _read(".env.example")
    for name in (
        "APP_ENV=production",
        "SESSION_COOKIE_SECURE=true",
        "CLIENT_IP_HEADER=X-Forwarded-For",
    ):
        assert name in text
    assert "no login yet" not in text
