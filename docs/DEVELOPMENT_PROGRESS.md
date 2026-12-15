# Development Progress

## Roadmap
| Phase | Scope | Depends on | Exit criteria |
|---|---|---|---|
| 0 | Planning, architecture, docs, skeleton | — | Docs + structure reviewed and approved |
| 1 | App foundation: FastAPI, config, DB connection, migrations, health, React shell, CI, Docker | 0 + decisions §10 | Frontend+backend run, DB connects, tests pass |
| 2 | Ingredient database with provenance, suppliers (basic price), import/export | 1 | CRUD, search, safeguards, provenance tests |
| 3 | Nutritional calculation engine | 2 | Golden + edge tests, ≥95% domain coverage |
| 4 | Pearson Square | 3 | Validated square incl. impossible targets |
| 5 | Manual multi-ingredient formulation + live analysis | 3, 4 | Totals = batch; adequacy logic tested |
| 6 | Broiler specifications (sourced, editable) | 2 | Specs with sources; basis-consistent |
| 7 | Least-cost LP optimiser | 3, 5, 6 | Optimal results re-verified; infeasible handled |
| 8 | Prices, suppliers, comparison, sensitivity | 7 | Comparisons only on valid formulations |
| 9 | PDF/CSV/Excel reports | 7 | Reports match calculated results |
| 10 | QA, security, performance, deployment docs | all | Full verification list in AGENT.md §6 |

Note: Phase 6 data (requirements) must be supplied/verified by the owner before Phase 7 produces meaningful results.

## Phase 0 — Project planning and architecture: COMPLETE (approved)
See completion report in the chat hand-off; summary:
- Environment inspected (Python 3.12.3, Node 22, git 2.43; SciPy 1.18.1, NumPy 2.5.4, ReportLab present; FastAPI, SQLAlchemy, Alembic, pytest, PostgreSQL, Docker not installed in the inspection environment).
- Created: directory skeleton, `.gitignore`, `.env.example`, `backend/requirements*.txt` (unpinned), README, and docs: ARCHITECTURE, DATABASE, API, FORMULATION_METHODOLOGY, NUTRITIONAL_REFERENCES, TESTING.
- No application code, no database, no migrations, no nutritional data.
- Decisions resolved at approval: ARCHITECTURE.md §10.

## Task log
- Phase 0: all deliverables created.

## Phase 1 — Application foundation: COMPLETE (pending review)
**Delivered**
- Backend: FastAPI app factory, environment-based settings (remote PostgreSQL via `DATABASE_URL`, provider URL forms accepted, production guard against placeholder password), single error envelope with request IDs, health/readiness/version/settings endpoints, SQLAlchemy 2 base + naming convention, Alembic with migrations 0001 (schema) and 0002 (structural seed), layered package structure ready for domain code.
- Database: 7 tables (species, production_categories, feeding_stages, currencies, ingredient_categories, nutrients, app_settings); seeded with structure only.
- Frontend: React + TypeScript + Vite app shell (responsive: bottom nav on phones, sidebar on desktop; light/dark), typed API client with error mapping, dashboard with live system status, honest "planned — Phase N" pages for later modules, error boundary.
- Tooling: pinned dependencies, ruff, mypy strict, pytest (+coverage), Vitest, Dockerfiles + docker-compose, GitHub Actions CI, docs/SETUP.md.

**Verified (real PostgreSQL 16):** 45 backend tests, 100% coverage; migrations up/down/up and no model drift; ruff and mypy clean; 10 frontend tests; typecheck and build pass; 0 npm audit findings; live run through the Vite dev proxy.
**Not verified:** Docker builds / docker-compose and the CI workflow (no Docker or Actions runner available).

**Deviations from the Phase 0 plan:** (1) `users` removed from Phase 1; `user_settings` became single-user `app_settings` (auth deferred by decision). (2) Digestible amino-acid definitions not seeded (basis must come from the Ross document). (3) Only reference tables created now; other tables arrive with the features that use them. (4) `psycopg` (no `[binary]` extra) and plain `uvicorn` are used; Docker installs libpq. (5) SciPy/NumPy/ReportLab/openpyxl removed from Phase 1 requirements; added when first used.

**Known limitations:** no ESLint yet (typecheck only); `StarletteDeprecationWarning` from the test client suggests a future `httpx2` migration; default batch size (100 kg) is an application default, not nutritional data.

**Next:** Phase 2 (ingredient database) — only after Phase 1 review and approval.
