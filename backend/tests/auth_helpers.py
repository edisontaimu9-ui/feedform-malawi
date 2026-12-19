"""Helpers for the login tests (Phase 10B2b)."""

from typing import Any

from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.models.auth import User
from app.services import auth_service
from tests.factories import API

PASSWORD = "correct horse battery"
# Every request that changes data must carry this (design decision 2 in AUTHENTICATION.md).
CLIENT_HEADERS = {"X-FeedForm-Client": "1"}


def make_user(
    session: Session,
    username: str = "amina",
    *,
    password: str = PASSWORD,
    role: str = "nutritionist",
    must_change_password: bool = False,
    active: bool = True,
) -> User:
    user = auth_service.create_user(
        session,
        username=username,
        display_name=username.title(),
        password=password,
        role=role,
        must_change_password=must_change_password,
    )
    user.is_active = active
    session.commit()
    return user


def sign_in(client: TestClient, username: str = "amina", password: str = PASSWORD) -> Response:
    return client.post(
        f"{API}/auth/login",
        json={"username": username, "password": password},
        headers=CLIENT_HEADERS,
    )


def audit(session: Session, event: str | None = None) -> list[dict[str, Any]]:
    where = "WHERE event = :e" if event else ""
    rows = session.execute(
        text(
            "SELECT event, user_id, username, ip_address, detail FROM audit_events "
            f"{where} ORDER BY id"
        ),
        {"e": event} if event else {},
    ).mappings()
    return [dict(r) for r in rows]
