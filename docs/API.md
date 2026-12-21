# FeedForm Malawi — API Design

Status: Phases 0 to 10 delivered; see DEVELOPMENT_PROGRESS.md for what is current. Some wording below dates from the design stage.

## 1. Conventions
- **Versioning**: URL prefix `/api/v1`. Breaking changes → `/api/v2`.
- **Resources**: plural nouns, kebab-case paths, snake_case JSON fields.
- **Methods**: GET read, POST create/action, PUT full replace, PATCH partial, DELETE remove/deactivate.
- **Status codes**: 200, 201 (+`Location`), 204, 400, 404, 409, 422, 500.
- **Ids**: every id in a path or query is an integer from 1 to 2 147 483 647; anything else is a 422 (8G; before that, a larger id in some paths was a 500).
- **Pagination**: `?page=1&page_size=50` (`page` up to 1 000 000, `page_size` up to 200; larger values are a 422); response `{ "items": [...], "page": 1, "page_size": 50, "total": 123 }`.
- **Filtering/sorting**: `?q=` text search, resource-specific filters, `?sort=name,-price`.
- **Numbers**: nutrient values and quantities as JSON numbers; money as decimal **strings** (`"1250.0000"`) with `currency`.
- **Errors**: single envelope (see ARCHITECTURE.md §6). Includes `request_id`.
- **Idempotency/safety**: calculation endpoints are pure (no writes). Save endpoints are explicit.
- **Missing data**: responses always include `missing_data` and `data_quality` where nutrients are computed.

## 2. Endpoints by phase
### Phase 1 — foundation (IMPLEMENTED)
Responses: `GET /health` → `{"status":"ok"}` · `GET /health/ready` → `{"status":"ready","database":"ok","schema_revision":"0002"}`, or 503 `SERVICE_UNAVAILABLE` (database unreachable, or schema not migrated) · `GET /meta/version` → `{app, version, api_version, environment}` · `GET /settings` → `{default_currency, default_batch_size_kg, decimal_places, include_transport_in_price}` · `PATCH /settings` partial update; unknown keys and out-of-range values → 422 `VALIDATION_ERROR`; unknown currency → 422 `DOMAIN_RULE_VIOLATION`. Every response carries `X-Request-ID`. All error responses use the standard envelope.

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness (app up) |
| GET | `/health/ready` | Readiness (DB reachable) |
| GET | `/meta/version` | App + API version |
| GET/PATCH | `/settings` | Application/user settings |

### Phase 2 — ingredients, sources, suppliers, prices (IMPLEMENTED)
| Method | Path | Notes |
|---|---|---|
| GET | `/nutrients`, `/ingredient-categories`, `/currencies` | Reference lists |
| GET | `/ingredients` | `q`, `category_id`, `availability_status`, `status=active\|inactive\|all`, `incomplete=true\|false` (core nutrients), `sort=name\|category\|created\|updated` (prefix `-` to reverse), `page`, `page_size` (≤200). Summary rows show selected CP and ME and `missing_core_count` |
| POST | `/ingredients` | 201 + `Location`; returns detail |
| GET / PATCH | `/ingredients/{id}` | Detail lists every nutrient with `status` `ok` \| `missing` \| `no_selected_value`, the selected value (with source) and alternatives; plus `missing_core_nutrients`, `core_complete` |
| POST | `/ingredients/{id}/deactivate`, `/reactivate` | Soft delete / restore (name must be free) |
| DELETE | `/ingredients/{id}?confirm=true` | Permanent. Without `confirm=true` → 422. 409 if any registered usage (e.g. formulations from Phase 5) exists. Removes its values and prices |
| GET / POST | `/ingredients/{id}/nutrient-values` | POST body: `nutrient_code`, `value`, `data_source_id`, optional `verification_status`, `analysis_date`, `notes`, `select` (true/false; omitted = auto-select if none selected) |
| PATCH / DELETE | `/ingredients/{id}/nutrient-values/{vid}` | Nutrient cannot change. Deleting the selected value does not promote another |
| POST | `/ingredients/{id}/nutrient-values/{vid}/select` | Makes this the value used in calculations (exclusive) |
| GET / POST | `/data-sources` | Filters `q`, `source_type` |
| GET / PATCH / DELETE | `/data-sources/{id}` | Type cannot change and delete is refused (409) while values use it |
| GET / POST | `/suppliers` | `q`, `status` |
| GET / PATCH / DELETE | `/suppliers/{id}` | DELETE refused (409) if it has price records |
| POST | `/suppliers/{id}/deactivate`, `/reactivate` | |
| GET | `/suppliers/{id}/prices` | `history=true` for closed prices |
| GET / POST | `/ingredients/{id}/prices` | POST records a price; an existing open price for that supplier is closed the day before `effective_from` (must be later than the open price's start) |
| PATCH / DELETE | `/prices/{id}` | Corrections only (price, currency, transport, quantities, availability, notes) |
| GET | `/ingredients/export` | `text/csv`; `include_inactive` |
| GET | `/ingredients/import-template` | Header-only CSV |
| POST | `/ingredients/import` | **Raw `text/csv` body** (not multipart), `validate_only=true` for a dry run. 413 above 1 MB. See IMPORT_FORMAT.md |
Money is returned as fixed 4-decimal strings (`"1250.5000"`); input may be a string or number with at most 4 decimals. Not implemented yet: cross-supplier price comparison (Phase 8).

### Phase 3–5 — calculation and manual formulation
| Method | Path | Purpose |
|---|---|---|
| POST | `/calculations/analyse` | **IMPLEMENTED (3B).** Composition, cost, contributions and `missing_data` for stored ingredients. Details below. |
| POST | `/calculations/evaluate` | **IMPLEMENTED (5B).** Body: as `analyse`, plus `batch_kg` and optional `targets` (`{"cp": {"minimum": x, "maximum": y}}`, either limit alone is allowed). Returns the `analyse` response plus `evaluation`: `status` (`batch_mismatch`, `not_assessed`, `fails`, `incomplete_data`, `meets`, in that order of precedence), `batch` (difference = total − batch) and `checks[]` per target (`status`, `value`, limits, `gap`). No requirement is built in. Read-only. |
| POST | `/calculations/pearson-square` | **IMPLEMENTED (4B).** Body: `a` and `b` (each `ingredient_id`, or `value` with optional `name`), `target`, `batch_kg`; optional `nutrient_code` (default `cp`), `species_code` (default `poultry`). Returns parts, %, kg, data source and verification per side, and a notice. Read-only. |
| POST | `/formulations` | **IMPLEMENTED (5D).** Save a manual formulation. Body: as `evaluate`, plus `name` (unique, ignoring case and extra spaces) and optional `description` (blank is stored as none). Recalculated on the server; 422 if quantities do not add up to the batch; 409 if the name is taken |
| GET | `/formulations`, `/formulations/{id}` | **IMPLEMENTED (5D).** List (newest first, paged) / retrieve the stored snapshot |
| PUT / DELETE | `/formulations/{id}` | **IMPLEMENTED (5D).** Replace (recalculates) / delete permanently |
| GET | `/formulations/{id}/report` | **IMPLEMENTED (9A).** The content of a formulation report as JSON (read-only; see Phase 9 below) |

#### `POST /calculations/analyse` (Phase 3B, implemented)
Read-only and repeatable: nothing is saved. Uses each ingredient's *selected* nutrient value and a resolved supplier price (rule in FORMULATION_METHODOLOGY.md section 1).

Request:
```json
{
  "ingredients": [
    {"ingredient_id": 1, "quantity_kg": 70},
    {"ingredient_id": 2, "quantity_kg": 30, "supplier_id": 5}
  ],
  "nutrient_codes": ["cp", "me_poultry"],
  "currency_code": "MWK",
  "include_transport": false,
  "price_date": "2026-06-01",
  "species_code": "poultry"
}
```
Only `ingredients` is required. `supplier_id` per ingredient is optional (default: cheapest effective price). `nutrient_codes` defaults to the 13 core nutrients, returned in the application's nutrient order. `currency_code` defaults to the default currency, `include_transport` to the `include_transport_in_price` setting, `price_date` to today and `species_code` to `poultry`. Quantities may be 0 (ignored) but the batch total must be greater than 0.

Response fields: `price_date`, `currency`, `total_kg`, `ingredients[]` (`inclusion_pct`, `cost`, and `price` showing the supplier, price, transport, effective price, `selection` and a `note` explaining the choice), `nutrients[]` (`status` complete or incomplete, exact `value`, rounded `display_value`, `covered_pct`, `missing_ingredients`, `weakest_verification`, per-ingredient `contributions`), `cost` (`total`, `per_kg`, `per_50kg`, `per_100kg` as decimal strings, null when any ingredient in the batch has no price), `missing_data` (`nutrients[]`, `prices[]`), `data_quality`, `warnings[]` and a `notice`.

A nutrient with a missing value is `incomplete` with `value: null`. It is never calculated as zero. Ids must be 1 to 2147483647; nutrient and species codes are letters, digits and underscores; currency codes are three letters. Errors: 422 `VALIDATION_ERROR` for malformed bodies, 422 `DOMAIN_RULE_VIOLATION` for unknown, inactive or duplicate ingredients, unknown or inactive suppliers, unknown nutrient codes, species or currency, and a zero batch total. All problems in one request are listed together in `details`.


### Phase 6 — specifications (IMPLEMENTED)
| Method | Path | Purpose |
|---|---|---|
| GET | `/feeding-stages` | Starter, grower, finisher (`id`, `code`, `name`, `sort_order`) |
| GET | `/specifications` | Paged list. Filters: `q` (name or breed), `feeding_stage` (code), `status` (`draft`, `approved`, `archived`). Ordered by stage, name, version. Each row has its stage, source, `requirement_count`, `is_user_edited` and `digestible_basis` |
| POST | `/specifications` | Create as a draft. Body: `name`, `version` (default `1`), `feeding_stage_code`, `data_source_id` (**required**), optional `breed_or_strain`, `publication_year` (1900 to 2100), `notes`, and optional starting `requirements` keyed by nutrient code. Name plus version is unique ignoring case and extra spaces (409) |
| GET | `/specifications/{id}` | Detail with requirements in nutrient order |
| PATCH | `/specifications/{id}` | Change any of the fields above, or `status`. Approving needs at least one requirement. An archived specification is read-only (409) except for changing its status. Sending `null` or an empty string clears breed, year and notes |
| DELETE | `/specifications/{id}` | Refused (409) while a saved formulation uses it |
| POST | `/specifications/{id}/copy` | Body: `name`, `version`. A draft copy with the same source and requirements, flagged `is_user_edited` |
| PUT | `/specifications/{id}/requirements/{nutrient_code}` | Add or replace one requirement: `minimum`, `target`, `maximum` (at least one; ordered; not above the unit's ceiling) and `notes`. Values are in the nutrient's own unit |
| DELETE | `/specifications/{id}/requirements/{nutrient_code}` | Remove one (404 if absent). The last requirement of an approved specification stays (422) |

Rules enforced by the server:
- A nutrient with no requirement row has no requirement. Nothing is defaulted or seeded.
- Digestible and total values are different nutrients. A requirement for `lys_dig_sid` is checked only against ingredient values for `lys_dig_sid`, never against `lys_total` or another digestible basis.
- A specification can use only one digestible basis (422 otherwise).
- Changing anything in an approved specification sets `is_user_edited`.
- A data source used by a specification cannot be deleted or change its type.

Using a specification: `POST /calculations/evaluate` and `POST /formulations` accept `specification_id`. Its minimum and maximum limits become the targets; entries in `targets` for the same nutrient override it. Archived specifications are refused (422); drafts and user-estimate sources are allowed with a warning. A requirement that has only a target value is listed in a warning because no limit can be checked. The response carries `specification` (name, version, status, stage, breed, source, year, digestible basis). A saved formulation keeps `specification_id`, a `specification_name` snapshot and `feeding_stage`.

### Phase 7 — optimisation
| Method | Path | Purpose |
|---|---|---|
| POST | `/optimisations` | Run the least-cost solve and record it (201). Body: `batch_kg`, `ingredients[]` (`ingredient_id`, optional `supplier_id`, `min_inclusion_pct`, `max_inclusion_pct`, `available_kg`), `specification_id` and/or `targets`, `currency_code`, `include_transport`, `price_date`, `species_code` |
| GET | `/optimisations` | List runs, newest first |
| GET | `/optimisations/{id}` | One run with its result and warnings |
| POST | `/optimisations/{id}/save` | Save an `optimal` run as a formulation (`name`, `description`) |

- `status`: `optimal`, `infeasible`, `unbounded`, `missing_data`, `solver_error`, `rounding_failed`. All are 201 and recorded; quantities are returned only when `optimal`. `rounding_failed` means rounding to whole grams broke a limit; it does not prove that no whole-gram mix exists.
- At least one nutrient limit is required.
- Limits left out fall back to the ingredient defaults. With no recorded maximum, none is applied and a warning names the ingredient. Ingredients marked unavailable are not used.
- Save returns 409 if the run is already saved, or if prices, nutrient values or limits have changed since it ran.

### Phase 8 — prices, suppliers, comparison
As built (8A): `DELETE /prices/{id}` on a supplier's open price reopens the price it had closed.

As built (8C): `POST /comparisons` with `{"formulation_ids": [..]}` (2 to 6 distinct ids; otherwise 422; an unknown id is 404). Read-only, returns 200, records nothing, and uses the figures saved with each formulation. Response: `formulations[]` (ranked cheapest first, then those not ranked; each with `method`, `adequacy_status`, `specification_name`, `feeding_stage`, `batch_size_kg`, `currency`, `price_date`, `transport_included`, `total_cost`, `cost_per_kg`, `cost_per_50kg`, `cost_per_100kg`, `rank`, `difference_per_kg`, `difference_pct`, `issues[]` with `code` and `message`), `cheapest_formulation_id`, `ingredients[]` and `nutrients[]` (one row per ingredient or nutrient used by any of them, `entries[]` in the order of `formulations`, null where a formulation does not use it), `notes[]` and `notice`. Issue codes: `not_meeting_constraints`, `incomplete_data`, `not_assessed`, `no_cost`, `mixed_currencies`.

As built (8E): `POST /sensitivity-analyses` (read-only, returns 200, records nothing). Body: `base` (an optimiser request, as for `POST /optimisations`) or `run_id` (an earlier run, whose stored request is used; give exactly one), and `scenarios[]` (1 to 20, names unique ignoring case). A scenario has a `name` and at least one of: `price_changes[]` (`ingredient_id`, `change_pct`: a number above -100 and up to 1000, never `true` or `false`; an ingredient with no price is reported as not changed), `unavailable_ingredient_ids[]`, `added_ingredients[]` (same fields as an optimiser ingredient), `include_transport`, `transport_change_pct` (needs transport included), `target_changes` (nutrient code to `minimum` and/or `maximum`; replaces both limits of that nutrient). Response: `base` and `scenarios[]` (each `name`, `changes[]`, `warnings[]`, `result` as in a run, `comparison` and `not_compared_reason`), plus `run_id`, `price_date`, `currency`, `include_transport`, `specification`, `nutrients[]`, `warnings[]`, `notes[]` and `notice`. `comparison` is null unless both the scenario and the base are `optimal`; otherwise it holds `cost_per_kg_change`, `cost_per_kg_change_pct` (null if the base cost is zero), `total_cost_change`, `cost_per_50kg_change`, `cost_per_100kg_change`, `mix_changed` and `ingredients[]` (`key`, `name`, `base_kg`, `scenario_kg`, `change_kg`, `base_pct`, `scenario_pct`, `change_pct_points`, `status`). Differences are scenario minus base. A change to an ingredient that is not in the scenario, an added ingredient that is already in the base, an unknown nutrient or ingredient, or a transport change when prices leave transport out is 422 with the field named as `scenarios[i]...`; an unknown `run_id` is 404.

As built (8B): `GET /ingredients/{id}/price-comparison` (read-only). Query: `currency_code` (default currency), `include_transport` (default: the `include_transport_in_price` setting), `price_date` (today), `quantity_kg` (optional, above 0, up to 3 decimals). Response: `rows[]` ranked cheapest first, then rows ruled out; each row has `supplier`, `price_per_kg`, `transport_cost_per_kg`, `comparison_price_per_kg` (the price ranked on), `delivered_price_per_kg`, `transport_share_pct`, `availability_status`, `min_order_kg`, `available_quantity_kg`, `rank` (null when ruled out), `difference_per_kg` and `difference_pct` against the cheapest ranked row, `total_cost` (only with `quantity_kg`) and `issues[]` (`code`, `message`, `blocking`). Also `cheapest_supplier_id`, the cheapest with and without transport, `transport_changes_cheapest`, `other_currency_prices` (left out, never converted) and `notes[]`. Money is a decimal string. An unknown currency or a quantity of 0 or less is 422; an unknown ingredient is 404.

| Method | Path | Purpose |
|---|---|---|
| GET/POST/PATCH | `/suppliers` | Supplier CRUD |
| GET/POST | `/suppliers/{id}/prices`, `/ingredients/{id}/prices` | Price records / history |
| GET | `/ingredients/{id}/price-comparison` | Cross-supplier comparison |
| POST | `/comparisons` | Compare 2 to 6 saved formulations (an optimised run is compared once saved as a formulation) |
| POST | `/sensitivity-analyses` | What-if scenarios on an optimiser problem: price change, ingredient unavailable or added, transport, nutrient limits (8E) |

### Phase 9 — reports and exports
| Method | Path | Purpose |
|---|---|---|
| GET | `/formulations/{id}/report` | **IMPLEMENTED (9A).** Report document as JSON: everything a PDF report will show |
| GET | `/formulations/{id}/report.pdf` | **IMPLEMENTED (9C).** The report as an A4 PDF download |
| POST | `/formulations/{id}/reports` | Stored reports (not planned: the PDF is built on request) |
| GET | `/formulations/{id}/reports`, `/reports/{rid}/download` | List / download |
| GET | `/formulations/{id}/export?format=csv\|xlsx` | **IMPLEMENTED (9D).** The report as a CSV file or an Excel workbook |
| GET | `/optimisations/{id}/export?format=csv\|xlsx` | **IMPLEMENTED (9E).** A recorded optimiser run as a CSV file or an Excel workbook |
| POST | `/comparisons/export?format=csv\|xlsx` | **IMPLEMENTED (9E).** A comparison of 2 to 6 saved formulations (same body as `/comparisons`) |
| POST | `/sensitivity-analyses/export?format=csv\|xlsx` | **IMPLEMENTED (9E).** A sensitivity analysis (same body as `/sensitivity-analyses`) |

As built (9A): `GET /formulations/{id}/report` returns 200 with a report document, 404 for an unknown id and 422 for an id that is not between 1 and 2147483647. Read-only: it records nothing and changes nothing. Fields: `formulation_id`, `name`, `description`, `method`, `generated_on` (the day the report is built), `saved_at`, `feeding_stage`, `batch_size_kg`, `currency`, `price_date`, `transport_included`; `specification` (null if none; name, version, `saved_as`, status, stage, breed, source title, type and publisher, publication year, edition, digestible basis, `is_user_edited`, `changed_since_saved`); `ingredients[]` (quantity, inclusion %, price per kg, supplier); `nutrients[]` (value, `unit` and `unit_label`, minimum, maximum, `status` and `status_label`, `missing_ingredients`, lowest verification and its label); `adequacy` (`status`, `label`, `statement`, `not_met[]`, `data_missing[]`); `cost` (`status`, total, per kg, per 50 kg, per 100 kg, `missing_price_ingredients`); `data_sources[]` (each source once); `ingredient_sources[]` (each ingredient's selected nutrient values with `source_id`, verification and `changed_since_saved`); `notes[]`; `notice`. Figures are the ones stored when the formulation was saved. Rules in FORMULATION_METHODOLOGY.md section 4e. 

As built (9C): `GET /formulations/{id}/report.pdf` builds the 9A document and renders it with the 9B renderer: 200 `application/pdf` with `Content-Disposition: attachment; filename="feedform-report-{id}.pdf"` and `Cache-Control: no-store`; 404 for an unknown id; 422 for an id that is not between 1 and 2147483647. Read-only; nothing is stored, so there is no migration and no report list.

As built (9D): `GET /formulations/{id}/export?format=csv` or `format=xlsx` builds the 9A document and writes it as a file: 200 with `text/csv; charset=utf-8` or `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`, `Content-Disposition: attachment; filename="feedform-formulation-{id}.csv"` (or `.xlsx`) and `Cache-Control: no-store`. `format` is required; a missing or unknown value (including capitals, such as `CSV`) is 422. 404 for an unknown id; 422 for an id that is not between 1 and 2147483647. Read-only and stateless. The CSV holds the report as sections (a title row, a header row, the rows, a blank row): Summary, Ingredients, Nutrients, Cost, Specification, Data sources, Ingredient values and Notes. The workbook has one worksheet for each section. A section with nothing in it (no specification linked, no sourced values) is left out. Rules in FORMULATION_METHODOLOGY.md section 4e item 10. The export of the ingredient database is the separate `GET /ingredients/export`.

As built (9E): three more exports, each in the same two formats as 9D (`format` is required; a missing or unknown value, including capitals, is 422). 200 with `text/csv; charset=utf-8` or the Excel type, `Content-Disposition: attachment` and `Cache-Control: no-store`; read-only and stateless.
- `GET /optimisations/{id}/export`: the recorded run, as stored (filename `feedform-run-{id}`). 404 for an unknown run; 422 for an id outside 1 to 2147483647. Sections: Summary, Ingredients, Cost, Nutrients (value, limits, margins, whether a limit holds the cost up), Ingredient limits, Missing data, Diagnosis, Nutrient reach, Conflicting limits and Notes. A section with nothing in it is left out, so an infeasible run has a diagnosis and no mix or cost, and a run with missing data lists what is missing.
- `POST /comparisons/export` (filename `feedform-comparison`): the body is the one of `POST /comparisons` and the comparison is made again from the saved formulations, with the same refusals (422 for fewer than 2, more than 6 or repeated ids; 404 for an unknown formulation). Sections: Summary, Formulations (costs, rank, difference from the cheapest, why one is not ranked), Ingredients and Nutrients (one group of columns for each formulation, headed `#id name`) and Notes.
- `POST /sensitivity-analyses/export` (filename `feedform-sensitivity`): the body is the one of `POST /sensitivity-analyses`, and the analysis is solved again on the data stored now (the same re-solve as the analysis itself; nothing is taken from the client). Sections: Summary, Scenarios (the base first, then each scenario with its changes, cost and cost change, and why it was not compared), Mixes, Ingredient changes, Nutrients and Notes.
Nothing is recorded by any of the three. Rules in FORMULATION_METHODOLOGY.md section 4e item 11.

## 3. Auth (Phase 10B2: login core 10B2b, role checks 10B2c, user administration and audit API 10B2d)
Cookie session, three roles (`viewer`, `nutritionist`, `admin`) and an admin-only user and audit API. The reasons for each decision are in [AUTHENTICATION.md](AUTHENTICATION.md). Since 10B2c every endpoint except `GET /health`, `GET /health/ready`, `GET /meta/version` and `POST /auth/login` needs a signed-in person, and most need a role (below).

| Method | Path | Answers |
|---|---|---|
| POST | `/auth/register` | Public. Body `{"username", "display_name", "password"}`. **201** `{status: "pending", message}`: a request for an account is recorded; no account exists until an administrator approves it (`/account-requests`, admin only: `GET`, `POST /{id}/approve` with `{role}`, `POST /{id}/reject`). **409** if the name is taken or waiting, **422** for a bad name or password or any other field (a role cannot be asked for), **429** after 5 asks an hour from one address. |
| POST | `/auth/login` | Body `{"username", "password"}`. **200** the person `{id, username, display_name, role, must_change_password}` and a `feedform_session` cookie (HttpOnly, SameSite=Strict, `Path=/api`, `Secure` in production). **401** `NOT_AUTHENTICATED` for a wrong password, an unknown name or a deactivated account (one message for all three). **423** `ACCOUNT_LOCKED` with `Retry-After` (seconds). **429** `TOO_MANY_ATTEMPTS` with `Retry-After`. **422** for a malformed body. |
| POST | `/auth/logout` | **204**, ends this session and clears the cookie. 401 when not signed in. |
| GET | `/auth/me` | **200** the signed-in person; **401** `NOT_AUTHENTICATED` when there is no valid session. |
| POST | `/auth/change-password` | Body `{"current_password", "new_password"}`. **204**, and every other session of the person is ended. **422** with `details[].field` of `current_password` (wrong; counts towards the lock) or `new_password` (rule broken); **423** while locked; 401 when not signed in. |

New error codes: `NOT_AUTHENTICATED` (401), `FORBIDDEN` (403, the role is too low), `PASSWORD_CHANGE_REQUIRED` (403, a temporary password must be changed first), `CLIENT_HEADER_MISSING` (403), `ACCOUNT_LOCKED` (423), `TOO_MANY_ATTEMPTS` (429). The envelope is unchanged. The first administrator is made with `python -m app.cli create-admin`; there is no endpoint for it and no default account.

### 3a. Access rules (10B2c)
- **Client header.** Every request other than GET, HEAD and OPTIONS (including `POST /auth/login`) must send `X-FeedForm-Client: 1`, otherwise **403** `CLIENT_HEADER_MISSING`. It is checked before the sign-in. A browser adds a custom header to a cross-site request only if the CORS list allows it, which is what stops cross-site forgery. CORS now allows this header and credentials for the origins in `CORS_ORIGINS` (never `*`; the setting refuses it).
- **Roles.** `viewer`: every GET, and the calculators that store nothing: `POST /calculations/*`, `/comparisons` (and `/export`), `/sensitivity-analyses` (and `/export`). `nutritionist`: everything else that creates, changes or deletes data, including `POST /optimisations` and `/optimisations/{id}/save`, CSV import, price, supplier, ingredient, nutrient-value, specification, data-source and formulation changes, and approving or archiving a specification. `admin`: also `PATCH /settings`, the `/users` routes and `GET /audit-events` (section 3b). A role includes those before it. **401** `NOT_AUTHENTICATED` with no valid session; **403** `FORBIDDEN` when the role is too low.
- **Temporary password.** While `must_change_password` is true every route except `GET /auth/me`, `POST /auth/change-password` and `POST /auth/logout` answers **403** `PASSWORD_CHANGE_REQUIRED`.
- A body that is not valid JSON is refused with 422 before the sign-in is looked at; nothing is read or changed by it.

### 3b. Users and the audit trail (10B2d, administrators only)
Lists are paged like the others (`page`, `page_size` up to 200) and return `{items, page, page_size, total}`. A user is `{id, username, display_name, role, is_active, must_change_password, is_locked, locked_until, last_login_at, password_changed_at, created_at, updated_at}`; the password and its hash are never returned. Every request below that changes something needs the client header (3a).

| Method | Path | What it does |
|---|---|---|
| GET | `/users` | Paged, ordered by username. Query: `q` (matches the username or display name, `%` and `_` taken literally), `role` (`viewer`, `nutritionist`, `admin`), `status` (`active`, `inactive`, `all`; default `all`). |
| POST | `/users` | Body `{username, display_name, role, password}`. **201** the new user and a `Location` header. The password is temporary: `must_change_password` is always set. **422** for a bad username, display name, role or password (the rules are those of `change-password`); **409** if the username (any case) is taken. |
| GET | `/users/{id}` | **200** one user; **404**. |
| PATCH | `/users/{id}` | Body with any of `display_name`, `role`, `is_active` (at least one, none null, no other field). **200** the user. Deactivating ends all the person's sign-ins. **409** if it would deactivate or demote the last active administrator. |
| POST | `/users/{id}/reset-password` | Body `{password}`, a new temporary password. **200** the user, with `must_change_password` set, every sign-in ended and any lock lifted. **422** for a password that breaks the rules, or when the person is the caller (use `change-password`). |
| POST | `/users/{id}/unlock` | **200** the user, no longer locked and with the wrong-password count cleared. |
| GET | `/users/{id}/sessions` | **200** a list (newest first, at most 100) of `{id, created_at, last_seen_at, expires_at, revoked_at, user_agent, ip_address, is_active}`. No token is returned. |
| DELETE | `/users/{id}/sessions` | **204**, signs the person out everywhere. |
| GET | `/audit-events` | Newest first. Query: `user_id`, `event` (exact name), `date_from`, `date_to` (UTC days, both included; **422** when `date_from` is after `date_to`). Items are `{id, created_at, user_id, username, event, method, path, status_code, request_id, ip_address, detail}`. There is no way to add, change or delete an event through the API. |

Audit event names: `login`, `login_failed`, `account_locked`, `logout`, `password_changed`, `password_change_failed`, `user_created`, `user_updated`, `password_reset`, `account_unlocked`, `sessions_revoked` and `data_changed`.

## Ask FeedForm (phase 1)
`GET /assistant/health` (viewer): `{"status": ..., "model": ...}`, always 200. Status is one of `ok`, `disabled`, `not_configured`, `unreachable`, `timeout`, `auth_failed`, `server_error`, `invalid_response`, `model_missing`. The model server's address and key are never returned.

## Ask FeedForm (phase 2C)
`POST /assistant/chat` (viewer, needs `X-FeedForm-Client: 1`). Body: `{question, history?}`; the question is 1 to 500 characters, history at most 6 `{role: user|assistant, content}` entries of up to 1500 characters.

**200** `{status, answer, sources, unverified_numbers}`. `status` is `answered` or `no_answer`; `sources` are `{document, heading}` of the passages given to the model; `unverified_numbers` lists figures in the answer that are in neither those passages nor the question.

**429** `ASSISTANT_BUSY` (more than 10 questions in a minute from one person, or 2 model calls already in progress), with `Retry-After`. **503** when switched off or the model or documents cannot be read. Questions and answers are not stored or logged.
