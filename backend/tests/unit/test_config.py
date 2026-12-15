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
