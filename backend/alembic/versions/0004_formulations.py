"""formulations

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-17 01:59:10.700046
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "formulations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("batch_size_kg", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("method", sa.String(length=20), nullable=False),
        sa.Column("adequacy_status", sa.String(length=20), nullable=False),
        sa.Column("currency_code", sa.String(length=3), nullable=False),
        sa.Column("price_date", sa.Date(), nullable=False),
        sa.Column("transport_included", sa.Boolean(), nullable=False),
        sa.Column("total_cost", sa.Numeric(), nullable=True),
        sa.Column("cost_per_kg", sa.Numeric(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "adequacy_status IN ('meets', 'fails', 'incomplete_data', 'not_assessed')",
            name=op.f("ck_formulations_adequacy_valid"),
        ),
        sa.CheckConstraint(
            "method IN ('manual', 'pearson', 'optimised')",
            name=op.f("ck_formulations_method_valid"),
        ),
        sa.CheckConstraint("batch_size_kg > 0", name=op.f("ck_formulations_batch_positive")),
        sa.ForeignKeyConstraint(
            ["currency_code"],
            ["currencies.code"],
            name=op.f("fk_formulations_currency_code_currencies"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_formulations")),
    )
    op.create_index(
        "uq_formulations_name", "formulations", [sa.literal_column("lower(name)")], unique=True
    )
    op.create_table(
        "formulation_ingredients",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("formulation_id", sa.Integer(), nullable=False),
        sa.Column("ingredient_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("ingredient_name", sa.String(length=150), nullable=False),
        sa.Column("quantity_kg", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("inclusion_pct", sa.Numeric(), nullable=False),
        sa.Column("price_per_kg", sa.Numeric(), nullable=True),
        sa.Column("supplier_id", sa.Integer(), nullable=True),
        sa.Column("supplier_name", sa.String(length=150), nullable=True),
        sa.CheckConstraint(
            "quantity_kg >= 0", name=op.f("ck_formulation_ingredients_quantity_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["formulation_id"],
            ["formulations.id"],
            name=op.f("fk_formulation_ingredients_formulation_id_formulations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ingredient_id"],
            ["ingredients.id"],
            name=op.f("fk_formulation_ingredients_ingredient_id_ingredients"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
            name=op.f("fk_formulation_ingredients_supplier_id_suppliers"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_formulation_ingredients")),
        sa.UniqueConstraint(
            "formulation_id", "ingredient_id", name="uq_formulation_ingredients_pair"
        ),
    )
    op.create_index(
        "ix_formulation_ingredients_ingredient_id",
        "formulation_ingredients",
        ["ingredient_id"],
        unique=False,
    )
    op.create_table(
        "formulation_nutrient_results",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("formulation_id", sa.Integer(), nullable=False),
        sa.Column("nutrient_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("calculated_value", sa.Numeric(), nullable=True),
        sa.Column("requirement_status", sa.String(length=20), nullable=False),
        sa.Column("minimum", sa.Numeric(precision=14, scale=4), nullable=True),
        sa.Column("maximum", sa.Numeric(precision=14, scale=4), nullable=True),
        sa.Column("missing_ingredients", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("lowest_verification_status", sa.String(length=20), nullable=True),
        sa.CheckConstraint(
            "lowest_verification_status IS NULL OR lowest_verification_status IN ('verified', 'unverified', 'estimated')",
            name=op.f("ck_formulation_nutrient_results_verification_valid"),
        ),
        sa.CheckConstraint(
            "requirement_status IN ('meets', 'below_min', 'above_max', 'no_requirement', 'missing_data')",
            name=op.f("ck_formulation_nutrient_results_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["formulation_id"],
            ["formulations.id"],
            name=op.f("fk_formulation_nutrient_results_formulation_id_formulations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["nutrient_id"],
            ["nutrients.id"],
            name=op.f("fk_formulation_nutrient_results_nutrient_id_nutrients"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_formulation_nutrient_results")),
        sa.UniqueConstraint("formulation_id", "nutrient_id", name="uq_formulation_results_pair"),
    )


def downgrade() -> None:
    op.drop_table("formulation_nutrient_results")
    op.drop_index("ix_formulation_ingredients_ingredient_id", table_name="formulation_ingredients")
    op.drop_table("formulation_ingredients")
    op.drop_index("uq_formulations_name", table_name="formulations")
    op.drop_table("formulations")
