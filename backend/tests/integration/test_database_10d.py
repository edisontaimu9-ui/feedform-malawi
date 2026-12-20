"""Phase 10D: the later tables (formulations, specifications, optimisation runs) exercised
directly in SQL, plus the migration chain walked one step at a time.

Everything here is invented test data. Each test runs in a transaction that is rolled back,
except the migration walk, which restores head before it finishes.
"""

import pytest
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, text
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import Session

from alembic import command
from app.db.base import Base


def rejected(session: Session, sql: str, **params: object) -> None:
    with pytest.raises((IntegrityError, DataError)):
        session.execute(text(sql), params)
        session.flush()


def one(session: Session, sql: str, **params: object) -> int:
    return int(session.execute(text(sql), params).scalar_one())


def make_formulation(session: Session, name: str = "Mix A", **overrides: object) -> int:
    values: dict[str, object] = {
        "name": name,
        "batch": "100.000",
        "method": "manual",
        "adequacy": "not_assessed",
    }
    values.update(overrides)
    return one(
        session,
        "INSERT INTO formulations (name, batch_size_kg, method, adequacy_status, currency_code, "
        "price_date, transport_included) VALUES (:name, :batch, :method, :adequacy, 'MWK', "
        "current_date, false) RETURNING id",
        **values,
    )


def make_ingredient(session: Session, name: str = "Test maize") -> int:
    return one(
        session,
        "INSERT INTO ingredients (category_id, name, availability_status, is_active) "
        "SELECT id, :n, 'available', true FROM ingredient_categories LIMIT 1 RETURNING id",
        n=name,
    )


def make_supplier(session: Session, name: str = "Test supplier") -> int:
    return one(
        session, "INSERT INTO suppliers (name, is_active) VALUES (:n, true) RETURNING id", n=name
    )


def add_line(
    session: Session, formulation: int, ingredient: int, supplier: int | None = None
) -> int:
    return one(
        session,
        "INSERT INTO formulation_ingredients (formulation_id, ingredient_id, position, "
        "ingredient_name, quantity_kg, inclusion_pct, supplier_id, supplier_name) "
        "VALUES (:f, :i, 1, 'Test maize', 10, 10, :s, 'Test supplier') RETURNING id",
        f=formulation,
        i=ingredient,
        s=supplier,
    )


def make_specification(session: Session, name: str = "Spec A", version: str = "1") -> int:
    source = one(
        session,
        "INSERT INTO data_sources (source_type, title) VALUES ('user_estimate', 'src') RETURNING id",
    )
    stage = one(session, "SELECT id FROM feeding_stages ORDER BY sort_order LIMIT 1")
    return one(
        session,
        "INSERT INTO nutritional_specifications (name, version, feeding_stage_id, data_source_id, "
        "status, is_user_edited) VALUES (:n, :v, :st, :src, 'draft', false) RETURNING id",
        n=name,
        v=version,
        st=stage,
        src=source,
    )


def nutrient(session: Session, code: str = "cp") -> int:
    return one(session, "SELECT id FROM nutrients WHERE code = :c", c=code)


# ---- formulations ----


@pytest.mark.parametrize("method", ["manual", "pearson", "optimised"])
def test_each_formulation_method_is_accepted(session: Session, method: str) -> None:
    assert make_formulation(session, method=method)


def test_an_unknown_formulation_method_is_rejected(session: Session) -> None:
    with pytest.raises(IntegrityError):
        make_formulation(session, method="guess")
        session.flush()


@pytest.mark.parametrize("status", ["meets", "fails", "incomplete_data", "not_assessed"])
def test_each_adequacy_status_is_accepted(session: Session, status: str) -> None:
    assert make_formulation(session, adequacy=status)


def test_an_unknown_adequacy_status_is_rejected(session: Session) -> None:
    with pytest.raises(IntegrityError):
        make_formulation(session, adequacy="fine")
        session.flush()


@pytest.mark.parametrize("batch", ["0", "-1"])
def test_a_batch_must_be_larger_than_zero(session: Session, batch: str) -> None:
    with pytest.raises(IntegrityError):
        make_formulation(session, batch=batch)
        session.flush()


def test_formulation_names_are_unique_ignoring_case(session: Session) -> None:
    make_formulation(session, "Grower mix")
    with pytest.raises(IntegrityError):
        make_formulation(session, "GROWER MIX")
        session.flush()


def test_a_formulation_needs_a_known_currency(session: Session) -> None:
    rejected(
        session,
        "INSERT INTO formulations (name, batch_size_kg, method, adequacy_status, currency_code, "
        "price_date, transport_included) VALUES ('X', 1, 'manual', 'not_assessed', 'ZZZ', "
        "current_date, false)",
    )


def test_a_currency_in_use_cannot_be_deleted(session: Session) -> None:
    make_formulation(session)
    rejected(session, "DELETE FROM currencies WHERE code = 'MWK'")


def test_batch_size_keeps_three_decimals_and_cost_is_not_rounded(session: Session) -> None:
    f = make_formulation(session, batch="123.456")
    session.execute(
        text(
            "UPDATE formulations SET total_cost = 1234.56789012, cost_per_kg = 10.00000001 WHERE id = :i"
        ),
        {"i": f},
    )
    row = session.execute(
        text(
            "SELECT batch_size_kg::text, total_cost::text, cost_per_kg::text FROM formulations WHERE id = :i"
        ),
        {"i": f},
    ).one()
    assert tuple(row) == ("123.456", "1234.56789012", "10.00000001")


def test_a_saved_formulation_gets_timestamps(session: Session) -> None:
    f = make_formulation(session)
    row = session.execute(
        text(
            "SELECT created_at IS NOT NULL, updated_at IS NOT NULL FROM formulations WHERE id = :i"
        ),
        {"i": f},
    ).one()
    assert tuple(row) == (True, True)


# ---- formulation lines ----


def test_a_line_cannot_have_a_negative_quantity(session: Session) -> None:
    f, i = make_formulation(session), make_ingredient(session)
    rejected(
        session,
        "INSERT INTO formulation_ingredients (formulation_id, ingredient_id, position, "
        "ingredient_name, quantity_kg, inclusion_pct) VALUES (:f, :i, 1, 'x', -1, 0)",
        f=f,
        i=i,
    )


def test_an_ingredient_appears_once_in_a_formulation(session: Session) -> None:
    f, i = make_formulation(session), make_ingredient(session)
    add_line(session, f, i)
    with pytest.raises(IntegrityError):
        add_line(session, f, i)
        session.flush()


def test_deleting_a_formulation_deletes_its_lines_and_results(session: Session) -> None:
    f, i = make_formulation(session), make_ingredient(session)
    add_line(session, f, i)
    session.execute(
        text(
            "INSERT INTO formulation_nutrient_results (formulation_id, nutrient_id, position, "
            "requirement_status, missing_ingredients) VALUES (:f, :n, 1, 'meets', '[]')"
        ),
        {"f": f, "n": nutrient(session)},
    )
    session.execute(text("DELETE FROM formulations WHERE id = :f"), {"f": f})
    for table in ("formulation_ingredients", "formulation_nutrient_results"):
        assert one(session, f"SELECT count(*) FROM {table} WHERE formulation_id = :f", f=f) == 0


def test_an_ingredient_used_in_a_formulation_cannot_be_deleted(session: Session) -> None:
    f, i = make_formulation(session), make_ingredient(session)
    add_line(session, f, i)
    rejected(session, "DELETE FROM ingredients WHERE id = :i", i=i)


def test_deleting_a_supplier_keeps_the_line_and_its_saved_name(session: Session) -> None:
    f, i, s = make_formulation(session), make_ingredient(session), make_supplier(session)
    line = add_line(session, f, i, s)
    session.execute(text("DELETE FROM suppliers WHERE id = :s"), {"s": s})
    row = session.execute(
        text("SELECT supplier_id, supplier_name FROM formulation_ingredients WHERE id = :l"),
        {"l": line},
    ).one()
    assert tuple(row) == (None, "Test supplier")


# ---- formulation results ----


@pytest.mark.parametrize(
    "status", ["meets", "below_min", "above_max", "no_requirement", "missing_data"]
)
def test_each_requirement_status_is_accepted(session: Session, status: str) -> None:
    f = make_formulation(session)
    session.execute(
        text(
            "INSERT INTO formulation_nutrient_results (formulation_id, nutrient_id, position, "
            "requirement_status, missing_ingredients) VALUES (:f, :n, 1, :s, '[]')"
        ),
        {"f": f, "n": nutrient(session), "s": status},
    )


def test_an_unknown_requirement_status_is_rejected(session: Session) -> None:
    f = make_formulation(session)
    rejected(
        session,
        "INSERT INTO formulation_nutrient_results (formulation_id, nutrient_id, position, "
        "requirement_status, missing_ingredients) VALUES (:f, :n, 1, 'ok', '[]')",
        f=f,
        n=nutrient(session),
    )


def test_an_unknown_lowest_verification_status_is_rejected(session: Session) -> None:
    f = make_formulation(session)
    rejected(
        session,
        "INSERT INTO formulation_nutrient_results (formulation_id, nutrient_id, position, "
        "requirement_status, missing_ingredients, lowest_verification_status) "
        "VALUES (:f, :n, 1, 'meets', '[]', 'trusted')",
        f=f,
        n=nutrient(session),
    )


def test_a_nutrient_is_reported_once_per_formulation(session: Session) -> None:
    f, n = make_formulation(session), nutrient(session)
    sql = (
        "INSERT INTO formulation_nutrient_results (formulation_id, nutrient_id, position, "
        "requirement_status, missing_ingredients) VALUES (:f, :n, 1, 'meets', '[]')"
    )
    session.execute(text(sql), {"f": f, "n": n})
    rejected(session, sql, f=f, n=n)


def test_missing_ingredients_are_stored_as_json_and_read_back(session: Session) -> None:
    f = make_formulation(session)
    session.execute(
        text(
            "INSERT INTO formulation_nutrient_results (formulation_id, nutrient_id, position, "
            "requirement_status, missing_ingredients) VALUES (:f, :n, 1, 'missing_data', "
            'CAST(\'["Maize", "Soya"]\' AS jsonb))'
        ),
        {"f": f, "n": nutrient(session)},
    )
    value = session.execute(
        text(
            "SELECT missing_ingredients FROM formulation_nutrient_results WHERE formulation_id = :f"
        ),
        {"f": f},
    ).scalar_one()
    assert value == ["Maize", "Soya"]


def test_a_nutrient_with_saved_results_cannot_be_deleted(session: Session) -> None:
    f, n = make_formulation(session), nutrient(session)
    session.execute(
        text(
            "INSERT INTO formulation_nutrient_results (formulation_id, nutrient_id, position, "
            "requirement_status, missing_ingredients) VALUES (:f, :n, 1, 'meets', '[]')"
        ),
        {"f": f, "n": n},
    )
    rejected(session, "DELETE FROM nutrients WHERE id = :n", n=n)


# ---- specifications ----


@pytest.mark.parametrize("status", ["draft", "approved", "archived"])
def test_each_specification_status_is_accepted(session: Session, status: str) -> None:
    spec = make_specification(session)
    session.execute(
        text("UPDATE nutritional_specifications SET status = :s WHERE id = :i"),
        {"s": status, "i": spec},
    )


def test_an_unknown_specification_status_is_rejected(session: Session) -> None:
    spec = make_specification(session)
    rejected(
        session, "UPDATE nutritional_specifications SET status = 'final' WHERE id = :i", i=spec
    )


@pytest.mark.parametrize("year", [1899, 2101])
def test_an_implausible_publication_year_is_rejected(session: Session, year: int) -> None:
    spec = make_specification(session)
    rejected(
        session,
        "UPDATE nutritional_specifications SET publication_year = :y WHERE id = :i",
        y=year,
        i=spec,
    )


@pytest.mark.parametrize("year", [1900, 2100])
def test_the_edge_publication_years_are_accepted(session: Session, year: int) -> None:
    spec = make_specification(session)
    session.execute(
        text("UPDATE nutritional_specifications SET publication_year = :y WHERE id = :i"),
        {"y": year, "i": spec},
    )


def test_a_specification_name_and_version_pair_is_unique_ignoring_case(session: Session) -> None:
    make_specification(session, "Starter", "2024")
    make_specification(session, "Starter", "2025")  # another version is fine
    with pytest.raises(IntegrityError):
        make_specification(session, "STARTER", "2024")
        session.flush()


def test_a_data_source_used_by_a_specification_cannot_be_deleted(session: Session) -> None:
    spec = make_specification(session)
    source = one(
        session, "SELECT data_source_id FROM nutritional_specifications WHERE id = :i", i=spec
    )
    rejected(session, "DELETE FROM data_sources WHERE id = :s", s=source)


def test_a_stage_used_by_a_specification_cannot_be_deleted(session: Session) -> None:
    spec = make_specification(session)
    stage = one(
        session, "SELECT feeding_stage_id FROM nutritional_specifications WHERE id = :i", i=spec
    )
    rejected(session, "DELETE FROM feeding_stages WHERE id = :s", s=stage)


def requirement_sql(minimum: str, target: str, maximum: str) -> str:
    return (
        "INSERT INTO specification_requirements (specification_id, nutrient_id, min_value, "
        f"target_value, max_value) VALUES (:s, :n, {minimum}, {target}, {maximum})"
    )


@pytest.mark.parametrize(
    ("minimum", "target", "maximum"),
    [
        ("20", "NULL", "NULL"),
        ("NULL", "21", "NULL"),
        ("NULL", "NULL", "25"),
        ("20", "21", "25"),
        ("20", "20", "20"),
        ("0", "NULL", "NULL"),
    ],
)
def test_valid_requirement_shapes_are_accepted(
    session: Session, minimum: str, target: str, maximum: str
) -> None:
    spec = make_specification(session)
    session.execute(
        text(requirement_sql(minimum, target, maximum)), {"s": spec, "n": nutrient(session)}
    )


@pytest.mark.parametrize(
    ("minimum", "target", "maximum"),
    [
        ("NULL", "NULL", "NULL"),  # says nothing
        ("-1", "NULL", "NULL"),  # negative
        ("NULL", "-1", "NULL"),
        ("NULL", "NULL", "-1"),
        ("26", "NULL", "25"),  # minimum above maximum
        ("22", "21", "NULL"),  # minimum above target
        ("NULL", "26", "25"),  # target above maximum
    ],
)
def test_invalid_requirement_shapes_are_rejected(
    session: Session, minimum: str, target: str, maximum: str
) -> None:
    spec = make_specification(session)
    rejected(session, requirement_sql(minimum, target, maximum), s=spec, n=nutrient(session))


def test_a_nutrient_has_one_requirement_per_specification(session: Session) -> None:
    spec, n = make_specification(session), nutrient(session)
    session.execute(text(requirement_sql("1", "NULL", "NULL")), {"s": spec, "n": n})
    rejected(session, requirement_sql("2", "NULL", "NULL"), s=spec, n=n)


def test_deleting_a_specification_deletes_its_requirements(session: Session) -> None:
    spec = make_specification(session)
    session.execute(text(requirement_sql("1", "NULL", "NULL")), {"s": spec, "n": nutrient(session)})
    session.execute(text("DELETE FROM nutritional_specifications WHERE id = :s"), {"s": spec})
    assert (
        one(
            session,
            "SELECT count(*) FROM specification_requirements WHERE specification_id = :s",
            s=spec,
        )
        == 0
    )


def test_requirement_values_keep_four_decimals(session: Session) -> None:
    spec = make_specification(session)
    session.execute(
        text(requirement_sql("1.2345", "NULL", "NULL")), {"s": spec, "n": nutrient(session)}
    )
    value = session.execute(
        text("SELECT min_value::text FROM specification_requirements WHERE specification_id = :s"),
        {"s": spec},
    ).scalar_one()
    assert value == "1.2345"


# ---- the saved formulation points at what it was made from ----


def test_a_formulation_may_point_at_a_specification_and_a_stage(session: Session) -> None:
    spec = make_specification(session)
    stage = one(
        session, "SELECT feeding_stage_id FROM nutritional_specifications WHERE id = :i", i=spec
    )
    f = make_formulation(session)
    session.execute(
        text("UPDATE formulations SET specification_id = :s, feeding_stage_id = :t WHERE id = :f"),
        {"s": spec, "t": stage, "f": f},
    )
    rejected(session, "UPDATE formulations SET specification_id = 999999 WHERE id = :f", f=f)


def test_a_specification_used_by_a_formulation_cannot_be_deleted(session: Session) -> None:
    spec = make_specification(session)
    f = make_formulation(session)
    session.execute(
        text("UPDATE formulations SET specification_id = :s WHERE id = :f"), {"s": spec, "f": f}
    )
    rejected(session, "DELETE FROM nutritional_specifications WHERE id = :s", s=spec)


# ---- optimisation runs ----


def run_sql(status: str, formulation: str = "NULL") -> str:
    return (
        "INSERT INTO optimisation_runs (status, batch_size_kg, currency_code, formulation_id, solver, "
        f"input_snapshot, result_snapshot) VALUES ('{status}', 100, 'MWK', {formulation}, 'highs', "
        "CAST('{\"a\": 1}' AS jsonb), CAST('{\"b\": [1, 2]}' AS jsonb)) RETURNING id"
    )


@pytest.mark.parametrize(
    "status",
    ["optimal", "infeasible", "unbounded", "missing_data", "solver_error", "rounding_failed"],
)
def test_each_run_status_is_accepted(session: Session, status: str) -> None:
    session.execute(text(run_sql(status)))


def test_an_unknown_run_status_is_rejected(session: Session) -> None:
    rejected(session, run_sql("done"))


def test_snapshots_come_back_exactly_as_stored(session: Session) -> None:
    run = one(session, run_sql("optimal"))
    row = session.execute(
        text("SELECT input_snapshot, result_snapshot FROM optimisation_runs WHERE id = :r"),
        {"r": run},
    ).one()
    assert (row[0], row[1]) == ({"a": 1}, {"b": [1, 2]})


def test_a_run_needs_an_input_snapshot(session: Session) -> None:
    rejected(
        session,
        "INSERT INTO optimisation_runs (status, batch_size_kg, currency_code, solver, result_snapshot) "
        "VALUES ('optimal', 100, 'MWK', 'highs', CAST('{}' AS jsonb))",
    )


def test_a_run_needs_a_result_snapshot(session: Session) -> None:
    rejected(
        session,
        "INSERT INTO optimisation_runs (status, batch_size_kg, currency_code, solver, input_snapshot) "
        "VALUES ('optimal', 100, 'MWK', 'highs', CAST('{}' AS jsonb))",
    )


def test_deleting_a_formulation_keeps_the_run_that_made_it(session: Session) -> None:
    f = make_formulation(session, method="optimised")
    run = one(session, run_sql("optimal", str(f)))
    session.execute(text("DELETE FROM formulations WHERE id = :f"), {"f": f})
    row = session.execute(
        text("SELECT formulation_id, status FROM optimisation_runs WHERE id = :r"), {"r": run}
    ).one()
    assert tuple(row) == (None, "optimal")


def test_a_run_cannot_point_at_a_missing_formulation(session: Session) -> None:
    rejected(session, run_sql("optimal", "999999"))


# ---- indexes ----


def test_indexes_on_the_later_tables_exist(session: Session) -> None:
    names = set(
        session.execute(
            text(
                "SELECT indexname FROM pg_indexes WHERE tablename IN ('formulations', "
                "'formulation_ingredients', 'nutritional_specifications', 'optimisation_runs')"
            )
        ).scalars()
    )
    assert {
        "uq_formulations_name",
        "ix_formulation_ingredients_ingredient_id",
        "ix_specifications_data_source_id",
        "ix_specifications_feeding_stage_id",
        "uq_specifications_name_version",
        "ix_optimisation_runs_formulation_id",
    } <= names


def test_every_foreign_key_column_has_an_index(session: Session) -> None:
    """A foreign key without an index makes deletes and joins scan the whole table."""
    missing = session.execute(
        text(
            """
            SELECT c.conrelid::regclass::text AS table_name, a.attname AS column_name
            FROM pg_constraint c
            JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1]
            WHERE c.contype = 'f' AND array_length(c.conkey, 1) = 1
              AND NOT EXISTS (
                SELECT 1 FROM pg_index i
                WHERE i.indrelid = c.conrelid AND i.indkey[0] = c.conkey[1]
              )
            ORDER BY 1, 2
            """
        )
    ).all()
    assert [tuple(r) for r in missing] == KNOWN_UNINDEXED_FOREIGN_KEYS


# Found by this test in 10D. Nine point at small fixed reference tables (nutrients, currencies,
# feeding stages, species, ingredient categories) that are almost never deleted from, so the
# missing index costs nothing in practice. Two point at tables that can grow and be deleted from
# (`suppliers`, `data_sources`): deleting one scans the child table. Left as they are pending an
# owner decision (see docs/DEVELOPMENT_PROGRESS.md, 10D). A new unindexed foreign key fails the
# test until it is indexed or added here on purpose.
KNOWN_UNINDEXED_FOREIGN_KEYS: list[tuple[str, str]] = [
    ("formulation_ingredients", "supplier_id"),
    ("formulation_nutrient_results", "nutrient_id"),
    ("formulations", "currency_code"),
    ("formulations", "feeding_stage_id"),
    ("ingredient_nutrient_values", "data_source_id"),
    ("ingredient_nutrient_values", "nutrient_id"),
    ("ingredient_nutrient_values", "species_id"),
    ("ingredients", "category_id"),
    ("optimisation_runs", "currency_code"),
    ("specification_requirements", "nutrient_id"),
    ("supplier_ingredient_prices", "currency_code"),
]


# ---- migrations ----


def test_the_chain_has_one_head_and_no_gaps(alembic_cfg: Config) -> None:
    script = ScriptDirectory.from_config(alembic_cfg)
    assert len(script.get_heads()) == 1
    revisions = list(script.walk_revisions())
    assert len(revisions) == len({r.revision for r in revisions})
    assert sum(1 for r in revisions if r.down_revision is None) == 1


def test_every_migration_can_be_undone_and_redone_one_step_at_a_time(
    engine: Engine, alembic_cfg: Config
) -> None:
    """Walks head to base and back, one revision at a time, and ends with the models matching."""
    script = ScriptDirectory.from_config(alembic_cfg)
    steps = len(list(script.walk_revisions()))
    try:
        for _ in range(steps):
            command.downgrade(alembic_cfg, "-1")
        for _ in range(steps):
            command.upgrade(alembic_cfg, "+1")
    finally:
        command.upgrade(alembic_cfg, "head")
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []
