# FeedForm Malawi — Database Design

Status: Phases 0 to 10 delivered; see DEVELOPMENT_PROGRESS.md for what is current. Some wording below dates from the design stage.

## 1. Entity-relationship overview
```
species 1─* production_categories 1─* feeding_stages
nutrients (code, unit, basis)
data_sources
ingredient_categories 1─* ingredients
ingredients 1─* ingredient_nutrient_values *─1 nutrients
                                           *─1 data_sources
suppliers 1─* supplier_ingredient_prices *─1 ingredients
currencies 1─* supplier_ingredient_prices
nutritional_specifications *─1 feeding_stages, *─1 data_sources
nutritional_specifications 1─* specification_requirements *─1 nutrients
formulations *─1 nutritional_specifications, *─1 feeding_stages
formulations 1─* formulation_ingredients *─1 ingredients
formulations 1─* formulation_nutrient_results *─1 nutrients
formulations 1─* optimisation_runs
formulations 1─* formulation_reports
(deferred to Phase 10) users 1─* user_settings
```

## 2. Tables

### Reference / structure
**species** — `code` (unique, e.g. `poultry`), `name`.
**production_categories** — `species_id` FK, `code` (e.g. `broiler`), `name`; unique(species_id, code).
**feeding_stages** — `production_category_id` FK, `code` (`starter|grower|finisher`), `name`, `sort_order`, optional `typical_start_day`/`typical_end_day` (nullable, only if sourced); unique(production_category_id, code). Layers/ruminants later = new rows.
**currencies** — `code` PK (ISO 4217, `MWK` default), `name`, `symbol`, `minor_units`.
**ingredient_categories** — `code`, `name`, `sort_order`. Seeded: energy_source, protein_source, oil_fat, mineral_source, amino_acid_supplement, vitamin_mineral_premix, other_additive.

### Nutrient definitions
**nutrients** — `code` (unique, e.g. `cp`, `me_poultry`, `ca`, `p_total`, `p_avail`, `lys_total`, `lys_dig`, `met_dig`, `metcys_dig`, `thr_dig`, `trp_total`, `fibre_crude`, `fat`, `moisture`, `na`), `name`, `unit` (`pct`, `kcal_per_kg`, `mj_per_kg`, `mg_per_kg`, `iu_per_kg`), `basis` enum (`not_applicable`, `total`, `digestible_true_ileal`, `digestible_standardised_ileal`, `digestible_apparent_ileal`, `available`), `nutrient_group`, `display_order`, `species_specific` bool.
Design point: digestible and total forms of an amino acid are **separate nutrient rows**. A specification requirement for `lys_dig` can only be evaluated against ingredient values for `lys_dig`; there is no code path that substitutes total for digestible. Missing → flagged, not estimated.

### Provenance
**data_sources** — `source_type` enum (`laboratory`, `published_reference`, `supplier_provided`, `user_estimate`), `title`, `publisher`, `publication_year`, `edition`, `url`, `citation_text`, `lab_name`, `sample_reference`, `analysis_date`, `notes`.
Verification status of a value is derived from its source type plus an explicit `verification_status` enum on the value row (`verified`, `unverified`, `estimated`).

### Ingredients
**ingredients** — `category_id` FK, `name` (unique among active), `description`, `availability_status` enum (`available`, `limited`, `unavailable`), `default_min_inclusion_pct`, `default_max_inclusion_pct` (CHECK 0 ≤ min ≤ max ≤ 100), `max_inclusion_rationale` (text: safety/ANF/aflatoxin note), `quality_notes`, `is_active`.
**ingredient_nutrient_values** — `ingredient_id`, `nutrient_id`, `species_id` (NULL = species-independent; set for species-specific values such as ME), `value` NUMERIC(12,4) CHECK ≥ 0, `data_source_id` FK NOT NULL, `verification_status`, `analysis_date`, `is_selected` bool, `notes`.
- Multiple competing values per nutrient allowed (different sources); exactly one `is_selected` per (ingredient, nutrient, species) via partial unique index. The optimiser/calculator uses the selected value and reports its source.
- Moisture is stored like any nutrient; values are as-fed unless the nutrient basis says otherwise.

### Suppliers and prices
**suppliers** — `name`, `contact_person`, `phone`, `email`, `address`, `district`, `notes`, `is_active`.
**supplier_ingredient_prices** — `supplier_id`, `ingredient_id`, `price_per_kg` NUMERIC(14,4) CHECK > 0, `currency_code` FK, `transport_cost_per_kg` (default 0), `min_order_kg`, `available_quantity_kg` (nullable), `availability_status`, `effective_from` date, `effective_to` date NULL, `notes`. A price change closes the previous row and inserts a new one (history preserved). Partial unique index: one open row per (supplier, ingredient).
Ingredient "current price" used in formulation = chosen supplier price (+ transport if included), resolved by a documented rule in Phase 8; before then, a single manual price entry via the same table.

### Specifications
**nutritional_specifications** — `name`, `feeding_stage_id` FK, `breed_or_strain` (nullable), `data_source_id` FK NOT NULL, `publication_year`, `version`, `status` enum (`draft`, `approved`, `archived`), `is_user_edited` bool, `notes`. unique(name, version).
**specification_requirements** — `specification_id`, `nutrient_id`, `min_value`, `target_value`, `max_value` (all nullable, at least one non-null, CHECK min ≤ target ≤ max where present), `notes`. unique(specification_id, nutrient_id). Absent row = no requirement (never an invented default).
Also supports ratio constraints later (e.g. Ca:avP) via a `specification_ratios` table added in Phase 6 if needed (decision then).

### Formulations
**formulations** — `name`, `description`, `feeding_stage_id`, `specification_id` (nullable for manual drafts), `batch_size_kg` CHECK > 0, `method` enum (`manual`, `pearson`, `optimised`), `status` enum (`draft`, `saved`, `archived`), `currency_code`, `total_cost`, `cost_per_kg`, `adequacy_status` enum (`meets`, `fails`, `incomplete_data`, `not_evaluated`), `created_by`.
**formulation_ingredients** — `formulation_id`, `ingredient_id`, `quantity_kg` CHECK ≥ 0, `inclusion_pct`, `price_per_kg_snapshot`, `supplier_id` (nullable), `min_inclusion_pct_used`, `max_inclusion_pct_used`. Price and limits are **snapshots** so old formulations stay reproducible when prices change. unique(formulation_id, ingredient_id).
**formulation_nutrient_results** — `formulation_id`, `nutrient_id`, `calculated_value`, `requirement_status` enum (`meets`, `below_min`, `above_max`, `no_requirement`, `missing_data`), `missing_ingredient_ids` (int[]), `lowest_verification_status`. Computed snapshot, stored so reports match what the user saw.

### Optimisation and reporting
**optimisation_runs** — `formulation_id` (nullable until saved), `status` enum (`optimal`, `infeasible`, `unbounded`, `error`), `solver_name`, `solver_version`, `solver_message`, `objective_value`, `input_snapshot` JSONB (ingredients, values, prices, limits, spec; full reproducibility), `result_snapshot` JSONB (quantities, duals/binding constraints, margins), `infeasibility_diagnosis` JSONB, `duration_ms`, `created_at`. JSONB is deliberate here: an immutable audit snapshot, not queried field-by-field.
**formulation_reports** — `formulation_id`, `format` (`pdf`), `file_path`/`storage_key`, `file_sha256`, `generated_at`, `generated_by`, `calculation_version`.

### Users and settings
**Phase 1 as built:** `app_settings` (`key` unique, `value` text; typed and validated in `settings_service`). Keys: `default_currency` (must exist in `currencies`), `default_batch_size_kg` (application default, 0 < x ≤ 1,000,000), `decimal_places` (0–6), `include_transport_in_price`. Defaults apply when no row exists. `users` and per-user settings are deferred to Phase 10 (nullable `user_id` will be added then).

Original design for Phase 10:
**users** — `email` (unique), `display_name`, `password_hash`, `role` enum (`admin`, `nutritionist`, `viewer`), `is_active`. (Exact auth approach pending approval — ARCHITECTURE.md §10.1.)
**user_settings** — `user_id`, `key`, `value` (text, typed by key registry in code); unique(user_id, key). Initial keys: `default_currency` (MWK), `default_batch_size_kg`, `decimal_places`, `include_transport_in_price`.

## 2a. Implemented in Phase 1 (migrations 0001–0002)
Tables: `species`, `production_categories`, `feeding_stages`, `currencies`, `ingredient_categories`, `nutrients`, `app_settings`. Constraint names follow a fixed naming convention. CHECKs: nutrient `unit`/`basis`/`group` vocabularies, stage day range. FKs are `ON DELETE RESTRICT`.
Seed (0002), structure only: species `poultry`; category `broiler`; stages `starter`, `grower`, `finisher` (typical days left NULL — to be filled only from a cited source); currency `MWK`; 7 ingredient categories; 22 nutrient definitions (energy, proximate, minerals, 9 total amino acids). No values, prices or requirements. Digestible amino-acid definitions are deferred until the Ross 308 document basis is confirmed.
Migration 0006 adds `optimisation_runs` (`status`, `batch_size_kg`, `currency_code`, `formulation_id`, `solver`, `input_snapshot`, `result_snapshot`, `created_at`). Not yet built: reports. (Formulations arrived in Phase 5 and specifications in Phase 6, see 2c and 2d.)

## 2b. Implemented in Phase 2 (migration 0003)
Tables: `data_sources`, `ingredients`, `ingredient_nutrient_values`, `suppliers`, `supplier_ingredient_prices`. As built, with differences from the original design:
- `data_sources`: `analysis_date` lives on the **value** row, not the source (one report can cover several dates). CHECKs: laboratory ⇒ `lab_name`; published reference ⇒ `publication_year`; year 1900–2100.
- `ingredients`: inclusion limits are nullable; **NULL means "no limit recorded", not "unlimited"** (the Phase 7 optimiser must treat an unset maximum explicitly). Unique active name, case-insensitive (functional partial index).
- `ingredient_nutrient_values`: partial unique indexes enforce (a) at most one *selected* value per ingredient/nutrient/species scope and (b) one value per source per nutrient/scope; value ≥ 0; status vocabulary. Rules that need two tables (estimate ⇒ `estimated`, supplier ⇒ `unverified`, laboratory ⇒ analysis date, physical ceilings per unit) are enforced in the service layer and tested. Deleting an ingredient cascades to its values and prices; sources, nutrients and species are `RESTRICT`.
- `supplier_ingredient_prices`: one open row (no `effective_to`) per supplier and ingredient; price > 0; transport ≥ 0; dates ordered. Prices are `NUMERIC(14,4)`.
- No trigram search index: name search uses `ILIKE` (portable to hosted PostgreSQL without extensions).

## 2c. Implemented in Phase 5 (migration 0004)
Tables: `formulations`, `formulation_ingredients`, `formulation_nutrient_results`. As built in 0004: no `status` or `created_by` yet (`feeding_stage_id` and `specification_id` came with 0005, see 2d); `price_date` and `transport_included` record how the cost was priced; ingredient and supplier names are stored with the snapshot; inclusion limits used are added with the optimiser; targets are stored as `minimum`/`maximum` on each result row; `missing_ingredients` is a JSON list of names. Names are unique ignoring case. Ingredients and nutrients in use are `RESTRICT`; a deleted supplier leaves its name (`SET NULL`).

## 2d. Implemented in Phase 6 (migration 0005)
Tables: `nutritional_specifications` (unique on lower(name) and version; `data_source_id` NOT NULL, FKs RESTRICT), `specification_requirements` (unique per specification and nutrient; CHECKs: at least one value, non-negative, minimum <= target <= maximum; removed with their specification). `formulations` gains nullable `feeding_stage_id`, `specification_id` (RESTRICT, indexed) and a `specification_name` snapshot.
Nutrient definitions added (12, no values): digestible lysine, methionine, methionine + cystine and threonine, each once per ileal basis, coded `<aa>_dig_sid` (standardised), `_aid` (apparent), `_tid` (true). The basis the Ross document uses could not be confirmed here, so none was assumed: the owner enters requirements and ingredient values on the basis the document states.
Not built: `specification_ratios` (Ca:avP), still deferred to the phase that needs it.

## 2e. Implemented in Phase 10 (migration 0007)
`users` (`username` lower-case and unique, 3 to 60 characters; `display_name`; `password_hash` (scrypt, never returned by the API); `role` in `viewer`, `nutritionist`, `admin`; `is_active`; `must_change_password`; `failed_login_count` (never negative); `locked_until`; `last_login_at`; `password_changed_at`; timestamps), `user_sessions` (`user_id` FK cascade; `token_hash` unique, 64 lower-case hex characters: the SHA-256 of the cookie token, which is never stored; `expires_at` after `created_at`; `last_seen_at`; `revoked_at`; `user_agent`; `ip_address`; indexes on `user_id` and `expires_at`) and `audit_events` (append-only; `user_id` FK set null, with the `username` kept; `event`; `method`; `path`; `status_code`; `request_id`; `ip_address`; `detail` JSONB; indexes on `created_at` and `user_id`). No user is seeded. Design in AUTHENTICATION.md. Migration 0009 adds `account_requests` (`username` lower-case, `display_name`, `password_hash` only while `status` is `pending`, `status` in `pending`, `approved`, `rejected`, `requested_at`, `ip_address`, `decided_at`, `decided_by_id` FK set null and indexed, `decided_role`; one waiting request per username by a partial unique index). `app_settings` stays global (an administrator edits it); the planned per-user `user_id` column is not added.

## 3. Constraints and indexes (planned)
- FKs with `ON DELETE RESTRICT` for anything referenced by saved formulations (ingredients, nutrients, specifications); deleting an in-use ingredient is blocked → deactivate instead (implements "delete with safeguards").
- Unique: nutrient code, ingredient active name, spec (name, version).
- Partial unique: selected nutrient value; open supplier price.
- Indexes: `ingredient_nutrient_values(ingredient_id, nutrient_id)`, `supplier_ingredient_prices(ingredient_id, effective_to)`, `formulation_ingredients(formulation_id)`, `formulations(feeding_stage_id, created_at)`, `optimisation_runs(formulation_id)`, trigram/ILIKE index on ingredient name for search.
- CHECKs for non-negative values, 0–100 percentages, min ≤ max.

## 4. Future expansion
New species/category/stage = new rows in `species`, `production_categories`, `feeding_stages`; species-specific nutrients use `nutrients.species_specific` and `ingredient_nutrient_values.species_id`. No schema change needed to add layers, turkeys, pigs or ruminants (ruminant-specific nutrients, e.g. NDF, = new `nutrients` rows).
