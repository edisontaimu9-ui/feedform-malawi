"""Phase 10B2b: the first-administrator command."""

import contextlib
import getpass
from collections.abc import Iterator

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import cli
from tests.auth_helpers import PASSWORD, audit, make_user


@pytest.fixture(autouse=True)
def _use_the_test_session(monkeypatch: pytest.MonkeyPatch, session: Session) -> None:
    """The command opens its own session; give it the rolled-back test one."""
    monkeypatch.setattr(cli, "get_session_factory", lambda: lambda: contextlib.nullcontext(session))


@pytest.fixture
def typed(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """Passwords 'typed' at the prompt: put them in the list, in order."""
    answers: list[str] = []
    monkeypatch.setattr(getpass, "getpass", lambda prompt="": answers.pop(0))
    yield answers


def admins(session: Session) -> list[str]:
    rows = session.execute(text("SELECT username FROM users WHERE role = 'admin'"))
    return [r[0] for r in rows]


def test_it_creates_an_administrator(
    typed: list[str], session: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    typed += [PASSWORD, PASSWORD]
    assert cli.main(["create-admin", "--username", "Edison", "--display-name", "Edison T"]) == 0
    assert admins(session) == ["edison"]
    row = session.execute(
        text("SELECT display_name, must_change_password, password_hash FROM users")
    ).one()
    # He chose the password himself, so he is not made to change it at first sign-in.
    assert row.display_name == "Edison T" and row.must_change_password is False
    assert row.password_hash.startswith("scrypt$") and PASSWORD not in row.password_hash
    assert "created" in capsys.readouterr().out
    assert len(audit(session, "user_created")) == 1


def test_it_asks_for_what_it_was_not_given(
    typed: list[str], session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    prompts = iter(["edison", "Edison Taimu"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(prompts))
    typed += [PASSWORD, PASSWORD]
    assert cli.main(["create-admin"]) == 0
    assert session.execute(text("SELECT username, display_name FROM users")).one() == (
        "edison",
        "Edison Taimu",
    )


def test_two_different_passwords_create_nothing(
    typed: list[str], session: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    typed += [PASSWORD, "something else entirely"]
    assert cli.main(["create-admin", "--username", "edison", "--display-name", "E"]) == 1
    assert admins(session) == []
    assert "not the same" in capsys.readouterr().err


def test_a_weak_password_is_refused_with_the_reason(
    typed: list[str], session: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    typed += ["password1234", "password1234"]
    assert cli.main(["create-admin", "--username", "edison", "--display-name", "E"]) == 1
    assert admins(session) == []
    assert "too common" in capsys.readouterr().err


def test_a_taken_name_is_refused_and_the_existing_account_is_untouched(
    typed: list[str], session: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    make_user(session, "edison", role="viewer")
    typed += [PASSWORD, PASSWORD]
    assert cli.main(["create-admin", "--username", "Edison", "--display-name", "E"]) == 1
    assert "already exists" in capsys.readouterr().err
    assert session.execute(text("SELECT role FROM users")).scalar_one() == "viewer"


def test_a_second_administrator_can_be_made_to_get_back_in(
    typed: list[str], session: Session
) -> None:
    make_user(session, "edison", role="admin")
    typed += [PASSWORD, PASSWORD]
    assert cli.main(["create-admin", "--username", "rescue", "--display-name", "R"]) == 0
    assert sorted(admins(session)) == ["edison", "rescue"]


def test_a_command_is_required() -> None:
    with pytest.raises(SystemExit) as stopped:
        cli.main([])
    assert stopped.value.code == 2
