"""account requests: people ask for an account and an administrator decides

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-21 11:00:00

Nobody is created here. A request is not an account: the person cannot sign in until an
administrator approves it (see AUTHENTICATION.md).
"""

from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "account_requests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("username", sa.String(length=60), nullable=False),
        sa.Column("display_name", sa.String(length=100), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=10), server_default="pending", nullable=False),
        sa.Column(
            "requested_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by_id", sa.Integer(), nullable=True),
        sa.Column("decided_role", sa.String(length=20), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name=op.f("ck_account_requests_status_valid"),
        ),
        sa.CheckConstraint(
            "char_length(username) BETWEEN 3 AND 60",
            name=op.f("ck_account_requests_username_length"),
        ),
        sa.CheckConstraint(
            "username = lower(username)", name=op.f("ck_account_requests_username_lowercase")
        ),
        sa.CheckConstraint(
            "char_length(display_name) BETWEEN 1 AND 100",
            name=op.f("ck_account_requests_display_name_length"),
        ),
        sa.CheckConstraint(
            "decided_role IS NULL OR decided_role IN ('viewer', 'nutritionist', 'admin')",
            name=op.f("ck_account_requests_decided_role_valid"),
        ),
        sa.CheckConstraint(
            "(status = 'pending') = (password_hash IS NOT NULL)",
            name=op.f("ck_account_requests_hash_only_while_pending"),
        ),
        sa.CheckConstraint(
            "(status = 'pending') = (decided_at IS NULL)",
            name=op.f("ck_account_requests_decided_when_not_pending"),
        ),
        sa.ForeignKeyConstraint(
            ["decided_by_id"],
            ["users.id"],
            name=op.f("fk_account_requests_decided_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_account_requests")),
    )
    op.create_index(
        "uq_account_requests_pending_username",
        "account_requests",
        ["username"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_index(
        "ix_account_requests_status_requested_at", "account_requests", ["status", "requested_at"]
    )
    op.create_index("ix_account_requests_decided_by_id", "account_requests", ["decided_by_id"])


def downgrade() -> None:
    op.drop_table("account_requests")
