# FeedForm Malawi — API Design

Status: Phase 1 endpoints implemented; later phases are design only. Base path `/api/v1`. JSON. OpenAPI served by FastAPI at `/docs` (non-production).

## 1. Conventions
- **Versioning**: URL prefix `/api/v1`. Breaking changes → `/api/v2`.
- **Resources**: plural nouns, kebab-case paths, snake_case JSON fields.
- **Methods**: GET read, POST create/action, PUT full replace, PATCH partial, DELETE remove/deactivate.
- **Status codes**: 200, 201 (+`Location`), 204, 400, 404, 409, 422, 500.
- **Pagination**: `?page=1&page_size=50` (max 200); response `{ "items": [...], "page": 1, "page_size": 50, "total": 123 }`.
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

### Phase 2 — ingredients
| Method | Path | Purpose |
|---|---|---|
| GET/POST | `/ingredients` | List+search+filter / create |
| GET/PATCH | `/ingredients/{id}` | Read / edit |
| DELETE | `/ingredients/{id}` | Delete if unused, else 409 with usage info (use deactivate) |
| POST | `/ingredients/{id}/deactivate` | Soft delete |
| GET/POST | `/ingredients/{id}/nutrient-values` | List / add a sourced value |
| PATCH/DELETE | `/ingredients/{id}/nutrient-values/{vid}` | Edit / remove value |
| POST | `/ingredients/{id}/nutrient-values/{vid}/select` | Mark as the value used in calculations |
| GET | `/ingredient-categories` | Categories |
| GET | `/nutrients` | Nutrient definitions |
| GET/POST/PATCH | `/data-sources` | Provenance records |
| POST | `/ingredients/import` | CSV import (dry-run `?validate_only=true`) |
| GET | `/ingredients/export` | CSV export |

### Phase 3–5 — calculation and manual formulation
| Method | Path | Purpose |
|---|---|---|
| POST | `/calculations/nutrient-analysis` | Body: `{ingredients:[{ingredient_id, quantity_kg}], batch_size_kg?}` → composition, cost, per-ingredient contributions, `missing_data` |
| POST | `/calculations/pearson-square` | Two ingredients (or raw concentrations), target, batch → parts, %, kg, validation |
| POST | `/formulations` | Save manual/pearson formulation |
| GET | `/formulations`, `/formulations/{id}` | List / retrieve |
| PATCH/DELETE | `/formulations/{id}` | Edit / archive |
| POST | `/formulations/{id}/evaluate` | Evaluate against a specification |

### Phase 6 — specifications
| Method | Path | Purpose |
|---|---|---|
| GET | `/species`, `/production-categories`, `/feeding-stages` | Reference data |
| GET/POST | `/specifications` | List (filter by stage) / create |
| GET/PATCH | `/specifications/{id}` | Read / edit (role-gated) |
| PUT | `/specifications/{id}/requirements` | Replace requirement set |
| POST | `/specifications/{id}/approve`, `/archive` | Status changes |

### Phase 7 — optimisation
| Method | Path | Purpose |
|---|---|---|
| POST | `/optimisations` | Run LP. Body: stage, specification_id, batch_size_kg, ingredient selection with optional limit overrides and price source. Returns run record |
| GET | `/optimisations/{id}` | Retrieve run (inputs, result, diagnostics) |
| POST | `/optimisations/{id}/save` | Persist an `optimal` run as a formulation |
Result shape: `status` (`optimal|infeasible|unbounded|error`), `formulation` (only when `optimal`), `cost{total, per_kg, per_50kg_bag, per_100kg}`, `composition`, `binding_constraints`, `margins`, `infeasibility_diagnosis`, `warnings`, `solver{name,version,message}`.
`infeasible` is HTTP 200 with a diagnosis, never a formulation.

### Phase 8 — prices, suppliers, comparison
| Method | Path | Purpose |
|---|---|---|
| GET/POST/PATCH | `/suppliers` | Supplier CRUD |
| GET/POST | `/suppliers/{id}/prices`, `/ingredients/{id}/prices` | Price records / history |
| GET | `/ingredients/{id}/price-comparison` | Cross-supplier comparison |
| POST | `/comparisons` | Compare saved formulations/runs (only valid ones) |
| POST | `/sensitivity-analyses` | Price shock, ingredient removal, transport cost scenarios |

### Phase 9 — reports and exports
| Method | Path | Purpose |
|---|---|---|
| POST | `/formulations/{id}/reports` | Generate PDF |
| GET | `/formulations/{id}/reports`, `/reports/{rid}/download` | List / download |
| GET | `/formulations/{id}/export?format=csv|xlsx` | Formulation export |

## 3. Auth (deferred to Phase 10)
Planned: `POST /auth/login`, bearer token, role checks (`admin`, `nutritionist`, `viewer`) on write endpoints, specification edit restricted to authorised roles.
