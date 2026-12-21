"""The seed-suppliers command: two real suppliers, added once, never prices."""

import contextlib

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import cli


@pytest.fixture(autouse=True)
def _use_the_test_session(monkeypatch: pytest.MonkeyPatch, session: Session) -> None:
    monkeypatch.setattr(cli, "get_session_factory", lambda: lambda: contextlib.nullcontext(session))


def names(session: Session) -> list[str]:
    return [r[0] for r in session.execute(text("SELECT name FROM suppliers ORDER BY name"))]


def test_it_adds_both_suppliers_and_no_prices(
    session: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["seed-suppliers"]) == 0
    assert names(session) == ["Uwiza Feeding", "Ziweto Enterprise"]
    assert session.scalar(text("SELECT count(*) FROM supplier_ingredient_prices")) == 0
    out = capsys.readouterr().out
    assert "Added supplier: Ziweto Enterprise" in out and "Added supplier: Uwiza Feeding" in out
    row = session.execute(
        text("SELECT phone, email, district FROM suppliers WHERE name = 'Ziweto Enterprise'")
    ).one()
    assert row == ("+265 991 077 569", "info@ziweto.com", None)
    # The town on the Uwiza receipt is cut off, so it is not guessed.
    assert (
        session.scalar(text("SELECT district FROM suppliers WHERE name = 'Uwiza Feeding'")) is None
    )


def test_running_it_twice_changes_nothing(
    session: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    cli.main(["seed-suppliers"])
    session.execute(text("UPDATE suppliers SET district = 'Zomba' WHERE name = 'Uwiza Feeding'"))
    capsys.readouterr()
    assert cli.main(["seed-suppliers"]) == 0
    assert names(session) == ["Uwiza Feeding", "Ziweto Enterprise"]
    assert (
        session.scalar(text("SELECT district FROM suppliers WHERE name = 'Uwiza Feeding'"))
        == "Zomba"
    )
    assert capsys.readouterr().out.count("Already there") == 2


def test_it_records_the_change_in_the_audit_trail(session: Session) -> None:
    cli.main(["seed-suppliers"])
    count = session.scalar(
        text(
            "SELECT count(*) FROM audit_events WHERE event = 'data_changed' AND path = 'seed-suppliers'"
        )
    )
    assert count == 2
