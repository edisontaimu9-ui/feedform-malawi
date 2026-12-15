# FeedForm Malawi — Architecture

Status: Phase 0 (planning). Nothing below is implemented yet.

## 1. Goals and constraints
- Deterministic, reproducible nutritional maths. No AI model is used in calculation or optimisation.
- Calculation code is independent of the UI, the web framework and the database.
- Broiler (starter / grower / finisher) first; other species and categories added by data, not rewrites.
- Mobile-usable UI. MWK default currency, others possible later.
- Every nutrient value and requirement is traceable to a source.

## 2. System overview
```
React + TS (Vite)  --HTTPS/JSON-->  FastAPI  -->  services  -->  PostgreSQL
                                       |              |
                                       |              +--> domain/ (pure Python: nutrition, pearson, optimisation[SciPy linprog])
                                       +--> reports (ReportLab PDF, openpyxl/CSV)
```

## 3. Backend layering (strict, one-way imports)
| Layer | Path | Responsibility | May import |
|---|---|---|---|
| API | `app/api/v1` | HTTP routing, request/response, status codes | schemas, services |
| Schemas | `app/schemas` | Pydantic validation models | — |
| Services | `app/services` | Use-cases, transactions, orchestration | db, domain, schemas |
| Domain | `app/domain` | Pure calculations and optimiser. No FastAPI, no SQLAlchemy | stdlib, numpy, scipy |
| DB | `app/db` | SQLAlchemy models, session, repositories | — |
| Core | `app/core` | Settings, logging, error types | — |

Rule: `domain/` receives plain dataclasses and returns plain dataclasses. This makes it unit-testable without a database and reusable by the PDF reporter.

## 4. Numeric policy
- DB: `NUMERIC` for nutrient values, prices, quantities (no floats stored).
- Domain: `Decimal` for weighted-average, cost and Pearson maths; floats only inside the LP solve, with results re-evaluated in `Decimal` and validated against constraints (tolerance documented in FORMULATION_METHODOLOGY.md).
- Rounding happens only at presentation; stored/returned results keep full precision plus a display-precision hint.
- Units: ingredient quantities in kg, nutrient values as-fed. Basis is explicit per nutrient (see DATABASE.md).

## 5. Frontend
- React + TypeScript (strict), Vite, React Router, Recharts.
- `api/` typed client (one place for fetch + error mapping); `features/` per domain area (ingredients, specifications, formulation, pearson, optimiser, reports); `components/` shared UI; `pages/` route shells.
- Server state via a data-fetching library (decision deferred to Phase 1; none added until needed).
- No nutritional calculation duplicated in the frontend for authoritative results. Live feedback in manual formulation (Phase 5) calls the backend calculation endpoint; any client-side preview is labelled non-authoritative.
- Status indicators are a fixed shared vocabulary: Meets requirement, Below requirement, Above maximum, Missing data, Estimated value, Laboratory-verified.

## 6. Error handling standard
Single error envelope for all non-2xx responses:
```json
{ "error": { "code": "VALIDATION_ERROR", "message": "Human readable", "details": [ {"field": "ingredients[2].quantity_kg", "issue": "must be > 0"} ], "request_id": "..." } }
```
Codes: `VALIDATION_ERROR` (422), `NOT_FOUND` (404), `CONFLICT` (409), `DOMAIN_RULE_VIOLATION` (422), `INFEASIBLE_FORMULATION` (200 with `status: "infeasible"` in body — it is a valid computation outcome, not a server error), `INTERNAL_ERROR` (500, no internals leaked).
Missing nutrient data is never defaulted to zero: calculations return a `missing_data` list and mark affected nutrients as incomplete.

## 7. Testing strategy (summary; detail in TESTING.md)
- Unit tests for every domain function (normal, rounding, invalid, edge).
- Hand-computed golden cases for weighted averages, Pearson Square and small LPs.
- Integration tests for API + DB (PostgreSQL service container in CI).
- Optimiser property checks: every "optimal" result satisfies all constraints within tolerance; infeasible cases never return a formulation.
- Frontend: component tests + a few end-to-end flows, from Phase 10 (basic tests from Phase 1).

## 8. Configuration, CI and deployment
- Environment-based config via `pydantic-settings`; `.env.example` committed, `.env` ignored.
- GitHub Actions (added in Phase 1): lint, type-check, backend tests with Postgres service, frontend build/test.
- Docker/docker-compose for backend + Postgres + frontend (added in Phase 1; optional for local dev).

## 9. Security baseline (expanded in Phase 10)
Input validation at the API edge, parameterised queries only (ORM), CORS allow-list, no secrets in repo, safe file handling for imports, request-size limits. Authentication/authorisation approach is an open decision (see §10).

## 10. Open decisions requiring approval
1. **Authentication**: AGENT.md requires "authorised users" for editing specifications and has user settings. Proposal: `users` + `roles` tables from Phase 1, simple token auth, single-organisation. Alternative: defer auth, single local user until Phase 10.
2. **Local PostgreSQL**: Postgres is the target. If a developer environment cannot run Postgres, SQLAlchemy models stay portable, but migrations and tests are authoritative on Postgres only.
3. **Version pinning**: dependencies are listed unpinned in Phase 0; versions are pinned after the first verified install in Phase 1.
4. **Seed data policy**: only structural data (nutrient definitions, stages, categories, currencies) is seeded. **No ingredient nutrient values or requirements are seeded without a citation** entered by the user or approved by them.
5. **Ingredient limits vs. specification limits**: inclusion limits live on the ingredient (global default) and may be overridden per formulation/run.
