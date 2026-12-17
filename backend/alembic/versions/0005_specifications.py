"""specifications

Adds nutritional specifications and their requirements, links formulations to a specification,
and adds digestible amino-acid nutrient *definitions* (lysine, methionine, methionine + cystine,
threonine) once per ileal digestibility basis. No requirement or ingredient value is seeded.

The digestibility basis a specification document uses could not be confirmed here, so the three
bases are kept as separate nutrients and are never substituted for one another.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-17 00:21:58.693582
"""
from alembic import op
import sqlalchemy as sa

BASES = [
    ("sid", "digestible_standardised_ileal", "standardised ileal"),
    ("aid", "digestible_apparent_ileal", "apparent ileal"),
    ("tid", "digestible_true_ileal", "true ileal"),
]
AMINO_ACIDS = [("lys", "Lysine"), ("met", "Methionine"), ("metcys", "Methionine + cystine"), ("thr", "Threonine")]
CODES = [f"{a}_dig_{b}" for a, _ in AMINO_ACIDS for b, _, _ in BASES]

nutrients = sa.table(
    "nutrients",
    sa.column("code"), sa.column("name"), sa.column("unit"), sa.column("basis"),
    sa.column("nutrient_group"), sa.column("display_order", sa.Integer),
    sa.column("species_specific", sa.Boolean), sa.column("description"),
)


revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('nutritional_specifications',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=150), nullable=False),
    sa.Column('version', sa.String(length=40), nullable=False),
    sa.Column('feeding_stage_id', sa.Integer(), nullable=False),
    sa.Column('breed_or_strain', sa.String(length=150), nullable=True),
    sa.Column('data_source_id', sa.Integer(), nullable=False),
    sa.Column('publication_year', sa.SmallInteger(), nullable=True),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('is_user_edited', sa.Boolean(), nullable=False),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('draft', 'approved', 'archived')", name=op.f('ck_nutritional_specifications_status_valid')),
    sa.CheckConstraint('publication_year IS NULL OR publication_year BETWEEN 1900 AND 2100', name=op.f('ck_nutritional_specifications_year_plausible')),
    sa.ForeignKeyConstraint(['data_source_id'], ['data_sources.id'], name=op.f('fk_nutritional_specifications_data_source_id_data_sources'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['feeding_stage_id'], ['feeding_stages.id'], name=op.f('fk_nutritional_specifications_feeding_stage_id_feeding_stages'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_nutritional_specifications'))
    )
    op.create_index('ix_specifications_data_source_id', 'nutritional_specifications', ['data_source_id'], unique=False)
    op.create_index('ix_specifications_feeding_stage_id', 'nutritional_specifications', ['feeding_stage_id'], unique=False)
    op.create_index('uq_specifications_name_version', 'nutritional_specifications', [sa.literal_column('lower(name)'), 'version'], unique=True)
    op.create_table('specification_requirements',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('specification_id', sa.Integer(), nullable=False),
    sa.Column('nutrient_id', sa.Integer(), nullable=False),
    sa.Column('min_value', sa.Numeric(precision=14, scale=4), nullable=True),
    sa.Column('target_value', sa.Numeric(precision=14, scale=4), nullable=True),
    sa.Column('max_value', sa.Numeric(precision=14, scale=4), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.CheckConstraint('(min_value IS NULL OR min_value >= 0) AND (target_value IS NULL OR target_value >= 0) AND (max_value IS NULL OR max_value >= 0)', name=op.f('ck_specification_requirements_non_negative')),
    sa.CheckConstraint('(min_value IS NULL OR target_value IS NULL OR min_value <= target_value) AND (target_value IS NULL OR max_value IS NULL OR target_value <= max_value) AND (min_value IS NULL OR max_value IS NULL OR min_value <= max_value)', name=op.f('ck_specification_requirements_ordered')),
    sa.CheckConstraint('min_value IS NOT NULL OR target_value IS NOT NULL OR max_value IS NOT NULL', name=op.f('ck_specification_requirements_has_a_value')),
    sa.ForeignKeyConstraint(['nutrient_id'], ['nutrients.id'], name=op.f('fk_specification_requirements_nutrient_id_nutrients'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['specification_id'], ['nutritional_specifications.id'], name=op.f('fk_specification_requirements_specification_id_nutritional_specifications'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_specification_requirements')),
    sa.UniqueConstraint('specification_id', 'nutrient_id', name='uq_specification_requirements_pair')
    )
    op.add_column('formulations', sa.Column('feeding_stage_id', sa.Integer(), nullable=True))
    op.add_column('formulations', sa.Column('specification_id', sa.Integer(), nullable=True))
    op.add_column('formulations', sa.Column('specification_name', sa.String(length=200), nullable=True))
    op.create_foreign_key(op.f('fk_formulations_specification_id_nutritional_specifications'), 'formulations', 'nutritional_specifications', ['specification_id'], ['id'], ondelete='RESTRICT')
    op.create_foreign_key(op.f('fk_formulations_feeding_stage_id_feeding_stages'), 'formulations', 'feeding_stages', ['feeding_stage_id'], ['id'], ondelete='RESTRICT')
    op.create_index('ix_formulations_specification_id', 'formulations', ['specification_id'], unique=False)
    op.bulk_insert(
        nutrients,
        [
            {
                "code": f"{a}_dig_{b}",
                "name": f"{name} (digestible, {label})",
                "unit": "pct",
                "basis": basis,
                "nutrient_group": "amino_acid",
                "display_order": 50 + i * 3 + j,
                "species_specific": False,
                "description": f"Digestible {name.lower()} on the {label} basis. Never interchangeable "
                "with the total or another digestible basis.",
            }
            for i, (a, name) in enumerate(AMINO_ACIDS)
            for j, (b, basis, label) in enumerate(BASES)
        ],
    )


def downgrade() -> None:
    op.drop_index('ix_formulations_specification_id', table_name='formulations')
    op.drop_constraint(op.f('fk_formulations_feeding_stage_id_feeding_stages'), 'formulations', type_='foreignkey')
    op.drop_constraint(op.f('fk_formulations_specification_id_nutritional_specifications'), 'formulations', type_='foreignkey')
    op.drop_column('formulations', 'specification_name')
    op.drop_column('formulations', 'specification_id')
    op.drop_column('formulations', 'feeding_stage_id')
    op.drop_table('specification_requirements')
    op.drop_index('uq_specifications_name_version', table_name='nutritional_specifications')
    op.drop_index('ix_specifications_feeding_stage_id', table_name='nutritional_specifications')
    op.drop_index('ix_specifications_data_source_id', table_name='nutritional_specifications')
    op.drop_table('nutritional_specifications')
    codes = ", ".join(f"'{c}'" for c in CODES)
    op.execute(
        "DELETE FROM ingredient_nutrient_values WHERE nutrient_id IN "
        f"(SELECT id FROM nutrients WHERE code IN ({codes}))"
    )
    op.execute(f"DELETE FROM nutrients WHERE code IN ({codes})")
