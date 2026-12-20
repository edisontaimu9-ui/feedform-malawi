# FeedForm Malawi

Poultry feed formulation and least-cost optimisation software, focused on Malawi. Broiler starter, grower and finisher first.

**Status:** Phases 0 to 9 complete (Phases 8 and 9 await owner review). Phase 10 (quality assurance and deployment) is in progress: 10A (test baseline) and 10B (security review) are done; 10B2 (login and roles) is under way, with its design, tables, login core (10B2b), the role checks on every API route (10B2c), the user-administration and audit API (10B2d), the screens for them (10B2e: sign-in page, role-aware screens, Users and Audit trail pages) and the deployment settings (10B2f) done; the server still runs the older copy until the owner follows the rollout in docs/DEPLOYMENT.md; mathematical validation, database and integration, browser and responsive tests, performance and deployment documentation follow. No nutritional data is pre-loaded.

## Planned capabilities
Ingredient database with sourced nutrient data and supplier prices · nutritional specifications · Pearson Square · multi-ingredient manual formulation · least-cost linear-programming optimiser · formulation comparison and sensitivity analysis · PDF/CSV/Excel reports. Default currency: MWK.

## Stack
React + TypeScript · FastAPI + Pydantic · PostgreSQL + SQLAlchemy + Alembic · SciPy `linprog` · ReportLab.
All nutritional calculations are deterministic; no AI model is used in calculation or optimisation.

## Repository layout
```
backend/    FastAPI app (api, schemas, services, domain, db, core), Alembic, tests
frontend/   React + TypeScript app
docs/       Architecture, database, API, methodology, references, testing, progress
AGENT.md    Development instructions and phase plan
```

## Getting started
See [docs/SETUP.md](docs/SETUP.md) (Docker, native or remote PostgreSQL).

## Documentation
[Setup](docs/SETUP.md) · [Deployment](docs/DEPLOYMENT.md) · [CSV import format](docs/IMPORT_FORMAT.md) · [Architecture](docs/ARCHITECTURE.md) · [Database](docs/DATABASE.md) · [API](docs/API.md) · [Methodology](docs/FORMULATION_METHODOLOGY.md) · [References](docs/NUTRITIONAL_REFERENCES.md) · [Testing](docs/TESTING.md) · [Security](docs/SECURITY.md) · [Authentication](docs/AUTHENTICATION.md) · [Progress](docs/DEVELOPMENT_PROGRESS.md)

## Safety notice
A mathematically feasible formulation is not automatically safe or suitable for commercial feeding. Professional review is required before production use.
