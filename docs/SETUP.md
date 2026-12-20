# FeedForm Malawi — Setup

Requirements: Python 3.11+ (3.12 used in CI), Node 22, PostgreSQL 16. Git.

## Option A — Docker (recommended where available)
```
cp .env.example .env        # optional; compose has local defaults
docker compose up --build
```
UI: http://localhost:8080 · API docs: http://localhost:8000/docs · PostgreSQL: 127.0.0.1:5432.
The backend container runs `alembic upgrade head` on start.

## Option B — Native PostgreSQL
1. Install PostgreSQL 16 with your platform's package manager and start the server.
2. Create a role and two databases (development and tests):
```
psql -d postgres -c "CREATE ROLE feedform LOGIN PASSWORD 'choose-a-password' CREATEDB;"
createdb -O feedform feedform
createdb -O feedform feedform_test
```
3. Configure the app:
```
cp .env.example .env
# edit DATABASE_URL and TEST_DATABASE_URL with your password
```

## Option C — Remote PostgreSQL
Set `DATABASE_URL` to the provider's URL (`postgres://` and `postgresql://` forms are accepted; add `?sslmode=require` if the provider needs TLS). Nothing else changes. Use a **separate** database for `TEST_DATABASE_URL`; the test suite wipes it.

## Backend
```
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
alembic upgrade head            # create schema + seed structural data
uvicorn app.main:app --reload   # http://localhost:8000/docs
```

## Frontend
```
cd frontend
npm ci
npm run dev                     # http://localhost:5173 (proxies /api to :8000)
```
Set `VITE_DEV_API_TARGET` if the API is not on `localhost:8000`.

## Checks
```
cd backend  && ruff check . && ruff format --check . && mypy app tests && pytest --cov=app
cd frontend && npm run typecheck && npm test && npm run build
```
The test suite requires `TEST_DATABASE_URL` to name a database ending in `_test` and refuses to run otherwise.

## Migrations
`alembic revision --autogenerate -m "message"` then review the generated file; `alembic upgrade head`; `alembic downgrade -1`. `alembic check` reports model/migration drift (also enforced by a test).

## Configuration reference
| Variable | Purpose | Default |
|---|---|---|
| APP_ENV | development / test / production (production hides /docs and rejects placeholder DB password) | development |
| DATABASE_URL | PostgreSQL URL | local dev URL |
| SESSION_COOKIE_SECURE | `true`: the sign-in cookie is sent over HTTPS only; `false`: also over plain HTTP; empty: `true` when `APP_ENV=production`, otherwise `false` | empty |
| CLIENT_IP_HEADER | header in which a trusted proxy puts the person's address (Caddy: `X-Forwarded-For`); empty when there is no proxy | empty |
| TEST_DATABASE_URL | disposable test DB | local `feedform_test` |
| CORS_ORIGINS | comma-separated allowed origins | http://localhost:5173 |
| DEFAULT_CURRENCY | initial default currency (must exist in `currencies`) | MWK |
