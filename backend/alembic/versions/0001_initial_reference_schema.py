"""initial reference schema

Revision ID: 0001
Revises: 
Create Date: 2026-12-15 23:40:21.459250
"""
from alembic import op
import sqlalchemy as sa


revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('app_settings',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('key', sa.String(length=80), nullable=False),
    sa.Column('value', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_app_settings')),
    sa.UniqueConstraint('key', name=op.f('uq_app_settings_key'))
    )
    op.create_table('currencies',
    sa.Column('code', sa.String(length=3), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('symbol', sa.String(length=10), nullable=False),
    sa.Column('minor_units', sa.SmallInteger(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('code', name=op.f('pk_currencies'))
    )
    op.create_table('ingredient_categories',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=40), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('sort_order', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ingredient_categories')),
    sa.UniqueConstraint('code', name=op.f('uq_ingredient_categories_code'))
    )
    op.create_table('nutrients',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=40), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('unit', sa.String(length=20), nullable=False),
    sa.Column('basis', sa.String(length=40), nullable=False),
    sa.Column('nutrient_group', sa.String(length=20), nullable=False),
    sa.Column('display_order', sa.Integer(), nullable=False),
    sa.Column('species_specific', sa.Boolean(), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("basis IN ('not_applicable', 'total', 'digestible_true_ileal', 'digestible_standardised_ileal', 'digestible_apparent_ileal', 'available')", name=op.f('ck_nutrients_basis_valid')),
    sa.CheckConstraint("nutrient_group IN ('energy', 'proximate', 'mineral', 'amino_acid', 'vitamin', 'other')", name=op.f('ck_nutrients_group_valid')),
    sa.CheckConstraint("unit IN ('pct', 'kcal_per_kg', 'mj_per_kg', 'mg_per_kg', 'iu_per_kg')", name=op.f('ck_nutrients_unit_valid')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_nutrients')),
    sa.UniqueConstraint('code', name=op.f('uq_nutrients_code'))
    )
    op.create_table('species',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=40), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_species')),
    sa.UniqueConstraint('code', name=op.f('uq_species_code'))
    )
    op.create_table('production_categories',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('species_id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=40), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['species_id'], ['species.id'], name=op.f('fk_production_categories_species_id_species'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_production_categories')),
    sa.UniqueConstraint('species_id', 'code', name='uq_production_categories_species_id_code')
    )
    op.create_table('feeding_stages',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('production_category_id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=40), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('sort_order', sa.Integer(), nullable=False),
    sa.Column('typical_start_day', sa.Integer(), nullable=True),
    sa.Column('typical_end_day', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('typical_start_day IS NULL OR typical_end_day IS NULL OR typical_start_day <= typical_end_day', name=op.f('ck_feeding_stages_day_range_ordered')),
    sa.CheckConstraint('typical_start_day IS NULL OR typical_start_day >= 0', name=op.f('ck_feeding_stages_start_day_non_negative')),
    sa.ForeignKeyConstraint(['production_category_id'], ['production_categories.id'], name=op.f('fk_feeding_stages_production_category_id_production_categories'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_feeding_stages')),
    sa.UniqueConstraint('production_category_id', 'code', name='uq_feeding_stages_production_category_id_code')
    )


def downgrade() -> None:
    op.drop_table('feeding_stages')
    op.drop_table('production_categories')
    op.drop_table('species')
    op.drop_table('nutrients')
    op.drop_table('ingredient_categories')
    op.drop_table('currencies')
    op.drop_table('app_settings')
