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

## Phase 1 results
Backend: 45 tests, 100% line coverage of `app/`, ruff + mypy (strict) clean. Covers config/URL normalisation, error envelope, request IDs, health/readiness (incl. database-down and unmigrated-database paths), settings validation/persistence, seed contents, constraints, model↔migration drift, and migration downgrade/upgrade round-trip against real PostgreSQL 16.
Frontend: 10 tests (API client error mapping, dashboard status, planned-module pages, not-found, safety notice); typecheck and production build pass; `npm audit` reports 0 vulnerabilities.
Not verified in Phase 1: Docker image builds and the GitHub Actions workflow (no Docker or GitHub runner available in the build environment).
