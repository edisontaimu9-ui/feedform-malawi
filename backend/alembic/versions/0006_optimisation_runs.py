"""optimisation runs

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-17 12:00:00
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "optimisation_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("batch_size_kg", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("currency_code", sa.String(length=3), nullable=False),
        sa.Column("formulation_id", sa.Integer(), nullable=True),
        sa.Column("solver", sa.String(length=60), nullable=False),
        sa.Column("input_snapshot", postgresql.JSONB(), nullable=False),
        sa.Column("result_snapshot", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('optimal', 'infeasible', 'unbounded', 'missing_data', "
            "'solver_error', 'rounding_failed')",
            name=op.f("ck_optimisation_runs_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["currency_code"],
            ["currencies.code"],
            name=op.f("fk_optimisation_runs_currency_code_currencies"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["formulation_id"],
            ["formulations.id"],
            name=op.f("fk_optimisation_runs_formulation_id_formulations"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_optimisation_runs")),
    )
    op.create_index("ix_optimisation_runs_formulation_id", "optimisation_runs", ["formulation_id"])


def downgrade() -> None:
    op.drop_table("optimisation_runs")
