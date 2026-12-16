# FeedForm Malawi — Testing Strategy

Status: Phase 1 suites in place (backend pytest, frontend Vitest).

## Principles
Every important calculation has automated tests; mathematical accuracy over UI polish; no phase is "complete" without its tests passing and reported.

## Layers
| Layer | Tool | Scope |
|---|---|---|
| Domain unit | pytest | Weighted averages, cost, Pearson, LP builder/validator: normal, rounding, invalid, edge (zero quantities, missing data, single ingredient) |
| Golden cases | pytest | Hand-calculated examples recorded with the working in the test docstring |
| Optimiser | pytest | Known small LPs with analytic optimum; infeasible cases; every optimal result re-verified against constraints |
| API/integration | pytest + httpx, PostgreSQL | Endpoints, validation, error envelope, migrations up/down |
| Database | pytest | Constraints (CHECK, unique, FK RESTRICT), partial unique indexes |
| Frontend | Vitest + Testing Library | Components, API client error mapping |
| E2E / responsive | Playwright (Phase 10) | Main flows at mobile and desktop widths |
| Static | ruff, mypy, tsc | Lint/type checks in CI |

## CI (Phase 1)
GitHub Actions: backend lint+type+tests with Postgres service; frontend lint+typecheck+test+build.

## Coverage targets
Domain package: ≥ 95% line coverage. Overall: tracked, no regression.

## Safety rule for database tests
The test fixture rebuilds the schema (drops `public`) via Alembic. It refuses to run unless `TEST_DATABASE_URL` names a database ending in `_test`.

## Results
**Phase 1:** 45 backend tests, 10 frontend tests.
**Phase 2:** backend 155 tests, 100% line coverage of `app/`, ruff and mypy (strict) clean; frontend 28 tests, typecheck and production build pass, 0 npm audit findings. Verified against real PostgreSQL 16, including migrations up/down/up, model↔migration drift, and constraint behaviour tested directly in SQL (selected-value uniqueness, open-price uniqueness, CHECKs, functional unique names).
Phase 2 backend areas: ingredient CRUD/search/filter/sort/pagination, delete safeguards (confirmation, usage registry, deactivate), provenance rules for every source type, species scoping, selection semantics, supplier and price history, CSV import (dry-run, all-or-nothing, row errors, limits, unexpected-error rollback) and export (round-trip, formula-injection guard).
Phase 2 frontend areas: missing-data rendering (never zero), provenance badges, status choices limited per source type, delete confirmation by typed name, server error display, import check/import flow.
**Not verified:** Docker image builds and the GitHub Actions workflow (no Docker or runner available); the UI has not been exercised in a real browser (component tests with jsdom only).

## Nutritional calculation engine (Phase 3A)
`backend/tests/unit/test_nutrition_engine.py` — 37 tests, no database needed. Golden cases are computed by hand (CP 18 %, ME 2670 kcal/kg, Ca 3.908 %, cost 20 500 for a 100 kg batch, all invented test data). Also covers: zero vs missing values, incomplete nutrients and costs, zero-quantity ingredients, scaling and input-order invariance, half-up display rounding, currency minor units, verification roll-up, and rejection of negative, non-finite, float, duplicate and empty input.
