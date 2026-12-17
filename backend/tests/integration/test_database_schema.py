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
    assert count("nutrients") == 34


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


def test_digestible_definitions_exist_once_per_basis(session: Session) -> None:
    """Each digestible amino acid is a separate nutrient per basis, so bases cannot be mixed."""
    rows = session.execute(
        text("SELECT code, basis FROM nutrients WHERE basis LIKE 'digestible%' ORDER BY code")
    ).all()
    assert len(rows) == 12
    for amino in ("lys", "met", "metcys", "thr"):
        assert {b for c, b in rows if c.startswith(f"{amino}_dig_")} == {
            "digestible_standardised_ileal",
            "digestible_apparent_ileal",
            "digestible_true_ileal",
        }


def test_no_nutritional_values_or_requirements_are_seeded(session: Session) -> None:
    for table in ("ingredient_nutrient_values", "nutritional_specifications"):
        n = session.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()
        assert n == 0, table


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
        assert conn.execute(text("SELECT count(*) FROM nutrients")).scalar_one() == 34


# ---- Phase 2 constraints, exercised directly in SQL ----


def _ids(session: Session) -> dict[str, int]:
    def one(sql: str) -> int:
        return int(session.execute(text(sql)).scalar_one())

    ing = one(
        "INSERT INTO ingredients (category_id, name, availability_status, is_active) "
        "SELECT id, 'Db test', 'available', true FROM ingredient_categories LIMIT 1 RETURNING id"
    )
    src = one(
        "INSERT INTO data_sources (source_type, title) VALUES ('user_estimate','s') RETURNING id"
    )
    src2 = one(
        "INSERT INTO data_sources (source_type, title) VALUES ('user_estimate','s2') RETURNING id"
    )
    cp = one("SELECT id FROM nutrients WHERE code='cp'")
    sup = one("INSERT INTO suppliers (name, is_active) VALUES ('Db sup', true) RETURNING id")
    return {"ing": ing, "src": src, "src2": src2, "cp": cp, "sup": sup}


def _value_sql(i: dict[str, int], src: str, selected: str) -> str:
    return (
        "INSERT INTO ingredient_nutrient_values (ingredient_id, nutrient_id, value, data_source_id, "
        f"verification_status, is_selected) VALUES ({i['ing']}, {i['cp']}, 10, {i[src]}, 'estimated', {selected})"
    )


def test_only_one_selected_value_per_nutrient(session: Session) -> None:
    i = _ids(session)
    session.execute(text(_value_sql(i, "src", "true")))
    session.execute(text(_value_sql(i, "src2", "false")))  # fine
    with pytest.raises(IntegrityError):
        session.execute(text(_value_sql(i, "src2", "true")))
        session.flush()


def test_one_value_per_source_and_nutrient(session: Session) -> None:
    i = _ids(session)
    session.execute(text(_value_sql(i, "src", "false")))
    with pytest.raises(IntegrityError):
        session.execute(text(_value_sql(i, "src", "false")))
        session.flush()


def test_negative_value_and_bad_status_rejected(session: Session) -> None:
    i = _ids(session)
    for sql in (
        _value_sql(i, "src", "false").replace("10,", "-1,"),
        _value_sql(i, "src", "false").replace("'estimated'", "'trusted'"),
    ):
        with pytest.raises(IntegrityError):
            session.execute(text(sql))
            session.flush()
        session.rollback()
        i = _ids(session)


def test_laboratory_source_requires_lab_name_in_database(session: Session) -> None:
    with pytest.raises(IntegrityError):
        session.execute(
            text("INSERT INTO data_sources (source_type, title) VALUES ('laboratory','x')")
        )
        session.flush()


def test_published_source_requires_year_in_database(session: Session) -> None:
    with pytest.raises(IntegrityError):
        session.execute(
            text("INSERT INTO data_sources (source_type, title) VALUES ('published_reference','x')")
        )
        session.flush()


def test_active_ingredient_name_unique_case_insensitively(session: Session) -> None:
    _ids(session)
    with pytest.raises(IntegrityError):
        session.execute(
            text(
                "INSERT INTO ingredients (category_id, name, availability_status, is_active) "
                "SELECT id, 'DB TEST', 'available', true FROM ingredient_categories LIMIT 1"
            )
        )
        session.flush()


def test_only_one_open_price_per_supplier_and_ingredient(session: Session) -> None:
    i = _ids(session)
    sql = (
        "INSERT INTO supplier_ingredient_prices (supplier_id, ingredient_id, price_per_kg, currency_code, "
        f"effective_from, availability_status) VALUES ({i['sup']}, {i['ing']}, 5, 'MWK', '2026-01-01', 'available')"
    )
    session.execute(text(sql))
    with pytest.raises(IntegrityError):
        session.execute(text(sql))
        session.flush()


def test_price_must_be_positive_and_dates_ordered(session: Session) -> None:
    i = _ids(session)
    base = (
        "INSERT INTO supplier_ingredient_prices (supplier_id, ingredient_id, price_per_kg, currency_code, "
        "effective_from, effective_to, availability_status) VALUES "
        f"({i['sup']}, {i['ing']}, %s, 'MWK', '2026-02-01', %s, 'available')"
    )
    for price, end in (("0", "NULL"), ("5", "'2026-01-01'")):
        with pytest.raises(IntegrityError):
            session.execute(text(base % (price, end)))
            session.flush()
        session.rollback()
        i = _ids(session)


def test_values_cannot_outlive_data_source(session: Session) -> None:
    i = _ids(session)
    session.execute(text(_value_sql(i, "src", "false")))
    with pytest.raises(IntegrityError):
        session.execute(text(f"DELETE FROM data_sources WHERE id = {i['src']}"))
        session.flush()
