from typing import Any

import pytest
from pydantic import ValidationError

from app.core.config import Settings


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests must not depend on the developer's shell environment."""
    for name in (
        "APP_ENV",
        "APP_DEBUG",
        "APP_NAME",
        "API_V1_PREFIX",
        "DATABASE_URL",
        "CORS_ORIGINS",
        "DEFAULT_CURRENCY",
        "REPORTS_DIR",
        "SESSION_COOKIE_SECURE",
        "CLIENT_IP_HEADER",
    ):
        monkeypatch.delenv(name, raising=False)


def _make(**kwargs: Any) -> Settings:
    return Settings(_env_file=None, **kwargs)  # type: ignore[call-arg]


def test_defaults_are_development() -> None:
    s = _make()
    assert s.app_env == "development"
    assert s.default_currency == "MWK"
    assert s.docs_enabled is True


@pytest.mark.parametrize("prefix", ["postgres://", "postgresql://"])
def test_provider_style_urls_are_normalised_to_psycopg(prefix: str) -> None:
    s = _make(database_url=f"{prefix}u:p@db.example.com:5432/feedform?sslmode=require")
    assert s.database_url == "postgresql+psycopg://u:p@db.example.com:5432/feedform?sslmode=require"


def test_non_postgres_url_rejected() -> None:
    with pytest.raises(ValidationError):
        _make(database_url="mysql://u:p@localhost/db")


def test_production_rejects_placeholder_password() -> None:
    with pytest.raises(ValidationError):
        _make(app_env="production")


def test_production_disables_docs() -> None:
    s = _make(app_env="production", database_url="postgresql://u:real-secret@h/db")
    assert s.docs_enabled is False


def test_cors_origins_parsed_and_trimmed() -> None:
    s = _make(cors_origins="http://a.test, http://b.test ,")
    assert s.cors_origin_list == ["http://a.test", "http://b.test"]


_PROD_DB = "postgresql://feedform:a-real-secret@db:5432/feedform"


def test_the_session_cookie_is_secure_in_production_only_by_default() -> None:
    assert _make().cookie_secure is False
    assert _make(app_env="test").cookie_secure is False
    assert _make(app_env="production", database_url=_PROD_DB).cookie_secure is True


def test_the_secure_flag_can_be_set_either_way() -> None:
    assert _make(session_cookie_secure=True).cookie_secure is True
    # A production server reached over plain HTTP (e.g. inside a private network).
    assert (
        _make(
            app_env="production", database_url=_PROD_DB, session_cookie_secure=False
        ).cookie_secure
        is False
    )


def test_no_proxy_header_is_trusted_by_default() -> None:
    assert _make().client_ip_header == ""


def test_an_empty_secure_flag_means_the_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """docker-compose passes ``SESSION_COOKIE_SECURE=`` (empty) when nobody set it (10B2f)."""
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "")
    assert _make().session_cookie_secure is None
    assert _make().cookie_secure is False
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", _PROD_DB)
    assert _make().cookie_secure is True
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "   ")
    assert _make().session_cookie_secure is None


def test_an_empty_proxy_header_means_none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLIENT_IP_HEADER", "")
    assert _make().client_ip_header == ""


def test_a_garbled_secure_flag_is_still_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "maybe")
    with pytest.raises(ValidationError):
        _make()
