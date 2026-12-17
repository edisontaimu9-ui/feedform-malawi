# FeedForm Malawi

Poultry feed formulation and least-cost optimisation software, focused on Malawi. Broiler starter, grower and finisher first.

**Status:** Phase 6 complete (nutritional specifications with sources, selectable in the formulation screen). Phase 7 (least-cost optimiser) is in progress: the calculation engine is built (whole-gram least-cost solve, binding constraints and margins, infeasibility diagnosis); the API, saved runs and the optimiser screen are built; hardening and the phase report (7G) come next. No nutritional data is pre-loaded.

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
[Setup](docs/SETUP.md) · [Deployment](docs/DEPLOYMENT.md) · [CSV import format](docs/IMPORT_FORMAT.md) · [Architecture](docs/ARCHITECTURE.md) · [Database](docs/DATABASE.md) · [API](docs/API.md) · [Methodology](docs/FORMULATION_METHODOLOGY.md) · [References](docs/NUTRITIONAL_REFERENCES.md) · [Testing](docs/TESTING.md) · [Progress](docs/DEVELOPMENT_PROGRESS.md)

## Safety notice
A mathematically feasible formulation is not automatically safe or suitable for commercial feeding. Professional review is required before production use.
