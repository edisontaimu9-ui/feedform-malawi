"""indexes on two foreign keys that point at tables that can grow

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-21 09:00:00

Deleting a supplier looks for saved formulation lines that name it, and deleting a data source looks
for nutrient values that cite it. Without these indexes each of those deletes reads the whole child
table. Found by the 10D test of foreign keys. No data changes.
"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_formulation_ingredients_supplier_id",
        "formulation_ingredients",
        ["supplier_id"],
        unique=False,
    )
    op.create_index(
        "ix_ingredient_nutrient_values_data_source_id",
        "ingredient_nutrient_values",
        ["data_source_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_ingredient_nutrient_values_data_source_id", table_name="ingredient_nutrient_values")
    op.drop_index("ix_formulation_ingredients_supplier_id", table_name="formulation_ingredients")
