import pytest
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from alembic import command
from app.db.base import Base


def test_models_match_migrations(engine: Engine) -> None:
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        assert compare_metadata(ctx, Base.metadata) == []


def test_seed_counts(session: Session) -> None:
    def count(table: str) -> int:
        return int(session.execute(text(f"SELECT count(*) FROM {table}")).scalar_one())

    assert count("species") == 1
    assert count("production_categories") == 1
    assert count("feeding_stages") == 3
    assert count("currencies") == 1
    assert count("ingredient_categories") == 7
    assert count("nutrients") == 22


def test_seeded_stages_in_order(session: Session) -> None:
    rows = (
        session.execute(text("SELECT code FROM feeding_stages ORDER BY sort_order")).scalars().all()
    )
    assert list(rows) == ["starter", "grower", "finisher"]


def test_stage_days_are_not_invented(session: Session) -> None:
    n = session.execute(
        text(
            "SELECT count(*) FROM feeding_stages WHERE typical_start_day IS NOT NULL "
            "OR typical_end_day IS NOT NULL"
        )
    ).scalar_one()
    assert n == 0


def test_mwk_is_only_currency(session: Session) -> None:
    row = session.execute(text("SELECT code, minor_units FROM currencies")).one()
    assert tuple(row) == ("MWK", 2)


def test_no_digestible_nutrients_seeded_yet(session: Session) -> None:
    n = session.execute(
        text("SELECT count(*) FROM nutrients WHERE basis LIKE 'digestible%'")
    ).scalar_one()
    assert n == 0


def test_phosphorus_forms_are_distinct_bases(session: Session) -> None:
    rows: dict[str, str] = dict(
        session.execute(
            text("SELECT code, basis FROM nutrients WHERE code IN ('p_total','p_avail')")
        ).all()
    )
    assert rows == {"p_total": "total", "p_avail": "available"}


def test_nutrient_invalid_unit_rejected(session: Session) -> None:
    with pytest.raises(IntegrityError):
        session.execute(
            text(
                "INSERT INTO nutrients (code, name, unit, basis, nutrient_group, display_order, "
                "species_specific) VALUES ('x','x','bad_unit','total','mineral',1,false)"
            )
        )
        session.flush()


def test_duplicate_nutrient_code_rejected(session: Session) -> None:
    with pytest.raises(IntegrityError):
        session.execute(
            text(
                "INSERT INTO nutrients (code, name, unit, basis, nutrient_group, display_order, "
                "species_specific) VALUES ('cp','dup','pct','total','proximate',1,false)"
            )
        )
        session.flush()


def test_stage_day_range_check(session: Session) -> None:
    with pytest.raises(IntegrityError):
        session.execute(
            text(
                "INSERT INTO feeding_stages (production_category_id, code, name, sort_order, "
                "typical_start_day, typical_end_day) "
                "SELECT id, 'bad', 'Bad', 9, 20, 10 FROM production_categories LIMIT 1"
            )
        )
        session.flush()


def test_species_with_categories_cannot_be_deleted(session: Session) -> None:
    with pytest.raises(IntegrityError):
        session.execute(text("DELETE FROM species WHERE code = 'poultry'"))
        session.flush()


def test_downgrade_and_upgrade_roundtrip(engine: Engine, alembic_cfg: Config) -> None:
    """Runs against the shared test DB, so it restores head before finishing."""
    command.downgrade(alembic_cfg, "base")
    with engine.connect() as conn:
        tables = set(
            conn.execute(
                text("SELECT table_name FROM information_schema.tables WHERE table_schema='public'")
            ).scalars()
        )
    assert "nutrients" not in tables
    command.upgrade(alembic_cfg, "head")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM nutrients")).scalar_one() == 22
