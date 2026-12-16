"""ingredients provenance suppliers prices

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-15 23:57:50.368200
"""
from alembic import op
import sqlalchemy as sa


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('data_sources',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('source_type', sa.String(length=30), nullable=False),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('publisher', sa.String(length=200), nullable=True),
    sa.Column('publication_year', sa.SmallInteger(), nullable=True),
    sa.Column('edition', sa.String(length=100), nullable=True),
    sa.Column('url', sa.Text(), nullable=True),
    sa.Column('citation_text', sa.Text(), nullable=True),
    sa.Column('lab_name', sa.String(length=200), nullable=True),
    sa.Column('sample_reference', sa.String(length=200), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("source_type <> 'laboratory' OR lab_name IS NOT NULL", name=op.f('ck_data_sources_laboratory_needs_lab_name')),
    sa.CheckConstraint("source_type <> 'published_reference' OR publication_year IS NOT NULL", name=op.f('ck_data_sources_published_needs_year')),
    sa.CheckConstraint("source_type IN ('laboratory', 'published_reference', 'supplier_provided', 'user_estimate')", name=op.f('ck_data_sources_source_type_valid')),
    sa.CheckConstraint('publication_year IS NULL OR publication_year BETWEEN 1900 AND 2100', name=op.f('ck_data_sources_year_plausible')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_data_sources'))
    )
    op.create_table('suppliers',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=150), nullable=False),
    sa.Column('contact_person', sa.String(length=150), nullable=True),
    sa.Column('phone', sa.String(length=50), nullable=True),
    sa.Column('email', sa.String(length=200), nullable=True),
    sa.Column('address', sa.Text(), nullable=True),
    sa.Column('district', sa.String(length=100), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_suppliers'))
    )
    op.create_index('uq_suppliers_active_name', 'suppliers', [sa.literal_column('lower(name)')], unique=True, postgresql_where=sa.text('is_active'))
    op.create_table('ingredients',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('category_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=150), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('availability_status', sa.String(length=20), nullable=False),
    sa.Column('default_min_inclusion_pct', sa.Numeric(precision=6, scale=3), nullable=True),
    sa.Column('default_max_inclusion_pct', sa.Numeric(precision=6, scale=3), nullable=True),
    sa.Column('max_inclusion_rationale', sa.Text(), nullable=True),
    sa.Column('quality_notes', sa.Text(), nullable=True),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("availability_status IN ('available', 'limited', 'unavailable')", name=op.f('ck_ingredients_availability_valid')),
    sa.CheckConstraint('default_max_inclusion_pct IS NULL OR default_max_inclusion_pct BETWEEN 0 AND 100', name=op.f('ck_ingredients_max_inclusion_range')),
    sa.CheckConstraint('default_min_inclusion_pct IS NULL OR default_max_inclusion_pct IS NULL OR default_min_inclusion_pct <= default_max_inclusion_pct', name=op.f('ck_ingredients_inclusion_ordered')),
    sa.CheckConstraint('default_min_inclusion_pct IS NULL OR default_min_inclusion_pct BETWEEN 0 AND 100', name=op.f('ck_ingredients_min_inclusion_range')),
    sa.ForeignKeyConstraint(['category_id'], ['ingredient_categories.id'], name=op.f('fk_ingredients_category_id_ingredient_categories'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ingredients'))
    )
    op.create_index('uq_ingredients_active_name', 'ingredients', [sa.literal_column('lower(name)')], unique=True, postgresql_where=sa.text('is_active'))
    op.create_table('ingredient_nutrient_values',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('ingredient_id', sa.Integer(), nullable=False),
    sa.Column('nutrient_id', sa.Integer(), nullable=False),
    sa.Column('species_id', sa.Integer(), nullable=True),
    sa.Column('value', sa.Numeric(precision=12, scale=4), nullable=False),
    sa.Column('data_source_id', sa.Integer(), nullable=False),
    sa.Column('verification_status', sa.String(length=20), nullable=False),
    sa.Column('analysis_date', sa.Date(), nullable=True),
    sa.Column('is_selected', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("verification_status IN ('verified', 'unverified', 'estimated')", name=op.f('ck_ingredient_nutrient_values_status_valid')),
    sa.CheckConstraint('value >= 0', name=op.f('ck_ingredient_nutrient_values_value_non_negative')),
    sa.ForeignKeyConstraint(['data_source_id'], ['data_sources.id'], name=op.f('fk_ingredient_nutrient_values_data_source_id_data_sources'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['ingredient_id'], ['ingredients.id'], name=op.f('fk_ingredient_nutrient_values_ingredient_id_ingredients'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['nutrient_id'], ['nutrients.id'], name=op.f('fk_ingredient_nutrient_values_nutrient_id_nutrients'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['species_id'], ['species.id'], name=op.f('fk_ingredient_nutrient_values_species_id_species'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ingredient_nutrient_values'))
    )
    op.create_index('ix_ingredient_nutrient_values_ingredient_nutrient', 'ingredient_nutrient_values', ['ingredient_id', 'nutrient_id'], unique=False)
    op.create_index('uq_ingredient_nutrient_values_selected_any_species', 'ingredient_nutrient_values', ['ingredient_id', 'nutrient_id'], unique=True, postgresql_where=sa.text('is_selected AND species_id IS NULL'))
    op.create_index('uq_ingredient_nutrient_values_selected_species', 'ingredient_nutrient_values', ['ingredient_id', 'nutrient_id', 'species_id'], unique=True, postgresql_where=sa.text('is_selected AND species_id IS NOT NULL'))
    op.create_index('uq_ingredient_nutrient_values_source_any_species', 'ingredient_nutrient_values', ['ingredient_id', 'nutrient_id', 'data_source_id'], unique=True, postgresql_where=sa.text('species_id IS NULL'))
    op.create_index('uq_ingredient_nutrient_values_source_species', 'ingredient_nutrient_values', ['ingredient_id', 'nutrient_id', 'species_id', 'data_source_id'], unique=True, postgresql_where=sa.text('species_id IS NOT NULL'))
    op.create_table('supplier_ingredient_prices',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('supplier_id', sa.Integer(), nullable=False),
    sa.Column('ingredient_id', sa.Integer(), nullable=False),
    sa.Column('price_per_kg', sa.Numeric(precision=14, scale=4), nullable=False),
    sa.Column('currency_code', sa.String(length=3), nullable=False),
    sa.Column('transport_cost_per_kg', sa.Numeric(precision=14, scale=4), server_default=sa.text('0'), nullable=False),
    sa.Column('min_order_kg', sa.Numeric(precision=14, scale=3), nullable=True),
    sa.Column('available_quantity_kg', sa.Numeric(precision=14, scale=3), nullable=True),
    sa.Column('availability_status', sa.String(length=20), nullable=False),
    sa.Column('effective_from', sa.Date(), nullable=False),
    sa.Column('effective_to', sa.Date(), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("availability_status IN ('available', 'limited', 'unavailable')", name=op.f('ck_supplier_ingredient_prices_availability_valid')),
    sa.CheckConstraint('available_quantity_kg IS NULL OR available_quantity_kg >= 0', name=op.f('ck_supplier_ingredient_prices_available_non_negative')),
    sa.CheckConstraint('effective_to IS NULL OR effective_to >= effective_from', name=op.f('ck_supplier_ingredient_prices_dates_ordered')),
    sa.CheckConstraint('min_order_kg IS NULL OR min_order_kg >= 0', name=op.f('ck_supplier_ingredient_prices_min_order_non_negative')),
    sa.CheckConstraint('price_per_kg > 0', name=op.f('ck_supplier_ingredient_prices_price_positive')),
    sa.CheckConstraint('transport_cost_per_kg >= 0', name=op.f('ck_supplier_ingredient_prices_transport_non_negative')),
    sa.ForeignKeyConstraint(['currency_code'], ['currencies.code'], name=op.f('fk_supplier_ingredient_prices_currency_code_currencies'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['ingredient_id'], ['ingredients.id'], name=op.f('fk_supplier_ingredient_prices_ingredient_id_ingredients'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['supplier_id'], ['suppliers.id'], name=op.f('fk_supplier_ingredient_prices_supplier_id_suppliers'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_supplier_ingredient_prices'))
    )
    op.create_index('ix_supplier_ingredient_prices_ingredient_effective_to', 'supplier_ingredient_prices', ['ingredient_id', 'effective_to'], unique=False)
    op.create_index('uq_supplier_ingredient_prices_open', 'supplier_ingredient_prices', ['supplier_id', 'ingredient_id'], unique=True, postgresql_where=sa.text('effective_to IS NULL'))


def downgrade() -> None:
    op.drop_index('uq_supplier_ingredient_prices_open', table_name='supplier_ingredient_prices', postgresql_where=sa.text('effective_to IS NULL'))
    op.drop_index('ix_supplier_ingredient_prices_ingredient_effective_to', table_name='supplier_ingredient_prices')
    op.drop_table('supplier_ingredient_prices')
    op.drop_index('uq_ingredient_nutrient_values_source_species', table_name='ingredient_nutrient_values', postgresql_where=sa.text('species_id IS NOT NULL'))
    op.drop_index('uq_ingredient_nutrient_values_source_any_species', table_name='ingredient_nutrient_values', postgresql_where=sa.text('species_id IS NULL'))
    op.drop_index('uq_ingredient_nutrient_values_selected_species', table_name='ingredient_nutrient_values', postgresql_where=sa.text('is_selected AND species_id IS NOT NULL'))
    op.drop_index('uq_ingredient_nutrient_values_selected_any_species', table_name='ingredient_nutrient_values', postgresql_where=sa.text('is_selected AND species_id IS NULL'))
    op.drop_index('ix_ingredient_nutrient_values_ingredient_nutrient', table_name='ingredient_nutrient_values')
    op.drop_table('ingredient_nutrient_values')
    op.drop_index('uq_ingredients_active_name', table_name='ingredients', postgresql_where=sa.text('is_active'))
    op.drop_table('ingredients')
    op.drop_index('uq_suppliers_active_name', table_name='suppliers', postgresql_where=sa.text('is_active'))
    op.drop_table('suppliers')
    op.drop_table('data_sources')
