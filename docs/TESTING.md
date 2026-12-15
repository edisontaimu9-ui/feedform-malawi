# FeedForm Malawi — Testing Strategy

Status: strategy (Phase 0). Tests begin in Phase 1.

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

## Phase 0 result
No code yet; no tests to run. Environment findings recorded in DEVELOPMENT_PROGRESS.md.
