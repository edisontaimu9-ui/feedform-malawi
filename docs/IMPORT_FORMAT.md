# Ingredient CSV format

Use **Ingredients → Import / export** (or `POST /api/v1/ingredients/import`). Download the blank template from the same page (`GET /ingredients/import-template`); its header always matches the nutrients defined in the database.

## Rules
- UTF-8, comma-separated, up to 1 MB and 2,000 rows. A BOM and Windows line endings are accepted. Header names are case-insensitive.
- **One row per ingredient and data source.** Put several rows with the same ingredient name to record values from different sources.
- Required column: `name`, `category_code` (`energy_source`, `protein_source`, `oil_fat`, `mineral_source`, `amino_acid_supplement`, `vitamin_mineral_premix`, `other_additive`).
- Optional ingredient columns: `description`, `availability_status` (`available`/`limited`/`unavailable`, default `available`), `min_inclusion_pct`, `max_inclusion_pct`, `max_inclusion_rationale`, `quality_notes`.
- Source columns (required on any row that has nutrient values): `data_source_type` (`laboratory`, `published_reference`, `supplier_provided`, `user_estimate`) and `data_source_title`. Optional: `data_source_publisher`, `data_source_year`, `data_source_edition`, `data_source_url`, `lab_name`, `sample_reference`, `analysis_date` (`YYYY-MM-DD`), `verification_status`.
  - `laboratory` needs `lab_name` and `analysis_date`; `published_reference` needs `data_source_year`.
  - Status rules: laboratory / published reference may be `verified` or `unverified`; supplier-provided only `unverified`; user estimates only `estimated`. Blank uses the default for the type.
- Nutrient columns are the nutrient codes (e.g. `cp`, `me_poultry`, `ca`). Values are as-fed, in the nutrient's unit (% or kcal/kg). **A blank cell means "no value" and is never read as zero.** Write `0` for a measured zero.
- Decimal point only (no thousands separators). Percent nutrients must be 0–100.

## What happens on import
- All-or-nothing: if any row has a problem, nothing is saved and every problem is listed with its row and column. Use **Check file** (`validate_only=true`) first.
- An ingredient is matched by name (case-insensitive, active ingredients). Existing ingredients are **not modified**; only the sourced values are added. A new value becomes the one used in calculations only if that nutrient had none yet; otherwise it is kept as an alternative.
- Re-importing the same file is refused because those source/nutrient values already exist.
- Unknown column names are rejected so a typo can never silently drop data.

## Export
One row per ingredient and source (including that source's status and analysis date). Which value is used in calculations is not exported. Text starting with `=`, `+`, `-` or `@` is prefixed with `'` so spreadsheets do not run it as a formula.

`docs/examples/ingredients-illustrative-example.csv` is a single clearly marked **illustrative, not real data** row for trying the import flow. Delete it afterwards.
