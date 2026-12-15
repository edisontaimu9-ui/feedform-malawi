"""seed structural reference data

Seeds ONLY structure: species, broiler category and stages, MWK, ingredient categories and
nutrient *definitions*. No ingredient nutrient values, prices or requirements are seeded.
Digestible amino-acid definitions are deliberately absent: their digestibility basis must be
taken from the cited specification document first (Ross 308 documents, Phase 6).

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

species = sa.table("species", sa.column("id", sa.Integer), sa.column("code"), sa.column("name"))
categories = sa.table(
    "production_categories",
    sa.column("id", sa.Integer), sa.column("species_id", sa.Integer),
    sa.column("code"), sa.column("name"),
)
stages = sa.table(
    "feeding_stages",
    sa.column("production_category_id", sa.Integer), sa.column("code"),
    sa.column("name"), sa.column("sort_order", sa.Integer),
)
currencies = sa.table(
    "currencies",
    sa.column("code"), sa.column("name"), sa.column("symbol"), sa.column("minor_units", sa.Integer),
)
ingredient_categories = sa.table(
    "ingredient_categories", sa.column("code"), sa.column("name"), sa.column("sort_order", sa.Integer)
)
nutrients = sa.table(
    "nutrients",
    sa.column("code"), sa.column("name"), sa.column("unit"), sa.column("basis"),
    sa.column("nutrient_group"), sa.column("display_order", sa.Integer),
    sa.column("species_specific", sa.Boolean), sa.column("description"),
)

INGREDIENT_CATEGORIES = [
    ("energy_source", "Energy source"),
    ("protein_source", "Protein source"),
    ("oil_fat", "Oil / fat"),
    ("mineral_source", "Mineral source"),
    ("amino_acid_supplement", "Amino acid supplement"),
    ("vitamin_mineral_premix", "Vitamin / mineral premix"),
    ("other_additive", "Other additive"),
]

# (code, name, unit, basis, group, order, species_specific, description)
NUTRIENTS = [
    ("me_poultry", "Metabolisable energy (poultry)", "kcal_per_kg", "not_applicable", "energy", 10, True,
     "Metabolisable energy for poultry. The system of expression (e.g. AMEn) follows the source document."),
    ("moisture", "Moisture", "pct", "not_applicable", "proximate", 20, False, None),
    ("cp", "Crude protein", "pct", "not_applicable", "proximate", 21, False, None),
    ("fat", "Crude fat (ether extract)", "pct", "not_applicable", "proximate", 22, False, None),
    ("fibre_crude", "Crude fibre", "pct", "not_applicable", "proximate", 23, False, None),
    ("ash", "Ash", "pct", "not_applicable", "proximate", 24, False, None),
    ("ca", "Calcium", "pct", "total", "mineral", 30, False, None),
    ("p_total", "Phosphorus (total)", "pct", "total", "mineral", 31, False, None),
    ("p_avail", "Phosphorus (available)", "pct", "available", "mineral", 32, False,
     "Available phosphorus; the exact definition (e.g. non-phytate) follows the source document."),
    ("na", "Sodium", "pct", "total", "mineral", 33, False, None),
    ("cl", "Chloride", "pct", "total", "mineral", 34, False, None),
    ("k", "Potassium", "pct", "total", "mineral", 35, False, None),
    ("mg", "Magnesium", "pct", "total", "mineral", 36, False, None),
    ("lys_total", "Lysine (total)", "pct", "total", "amino_acid", 40, False, None),
    ("met_total", "Methionine (total)", "pct", "total", "amino_acid", 41, False, None),
    ("cys_total", "Cystine (total)", "pct", "total", "amino_acid", 42, False, None),
    ("metcys_total", "Methionine + cystine (total)", "pct", "total", "amino_acid", 43, False,
     "Combined methionine and cystine value as reported by the source."),
    ("thr_total", "Threonine (total)", "pct", "total", "amino_acid", 44, False, None),
    ("trp_total", "Tryptophan (total)", "pct", "total", "amino_acid", 45, False, None),
    ("arg_total", "Arginine (total)", "pct", "total", "amino_acid", 46, False, None),
    ("ile_total", "Isoleucine (total)", "pct", "total", "amino_acid", 47, False, None),
    ("val_total", "Valine (total)", "pct", "total", "amino_acid", 48, False, None),
]


def upgrade() -> None:
    op.bulk_insert(species, [{"code": "poultry", "name": "Poultry"}])
    conn = op.get_bind()
    species_id = conn.execute(sa.select(species.c.id).where(species.c.code == "poultry")).scalar_one()
    op.bulk_insert(categories, [{"species_id": species_id, "code": "broiler", "name": "Broiler"}])
    category_id = conn.execute(
        sa.select(categories.c.id).where(categories.c.code == "broiler")
    ).scalar_one()
    op.bulk_insert(
        stages,
        [
            {"production_category_id": category_id, "code": code, "name": name, "sort_order": i}
            for i, (code, name) in enumerate(
                [("starter", "Starter"), ("grower", "Grower"), ("finisher", "Finisher")], start=1
            )
        ],
    )
    op.bulk_insert(
        currencies,
        [{"code": "MWK", "name": "Malawian kwacha", "symbol": "MK", "minor_units": 2}],
    )
    op.bulk_insert(
        ingredient_categories,
        [{"code": c, "name": n, "sort_order": i} for i, (c, n) in enumerate(INGREDIENT_CATEGORIES, start=1)],
    )
    op.bulk_insert(
        nutrients,
        [
            {"code": c, "name": n, "unit": u, "basis": b, "nutrient_group": g,
             "display_order": o, "species_specific": s, "description": d}
            for (c, n, u, b, g, o, s, d) in NUTRIENTS
        ],
    )


def downgrade() -> None:
    op.execute("DELETE FROM nutrients")
    op.execute("DELETE FROM ingredient_categories")
    op.execute("DELETE FROM currencies")
    op.execute("DELETE FROM feeding_stages")
    op.execute("DELETE FROM production_categories")
    op.execute("DELETE FROM species")
