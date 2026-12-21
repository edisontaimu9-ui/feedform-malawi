# Phase 10 report: quality assurance and deployment

Date: 2026-12-21. Status: **work delivered; awaiting owner review, with the checks under "Remaining" still open.**

## Delivered
| Step | Result |
|---|---|
| 10A | Baseline taken from a fresh clone |
| 10B | Security review: request-size limit, request-id check, security headers, literal search, loopback ports |
| 10B2 | Login, roles, user administration, audit trail |
| 10C | Calculation and optimiser checked against an independent exact oracle |
| 10D | Database constraints, migrations and save/read-back integration |
| 10E | Browser, accessibility and responsive tests; `e2e` CI job |
| 10F | Load script; all timed requests within budget |
| 10G | Backup, restore, rollback and server settings; `scripts/backup.sh` |
| 10H | This report |

Files per step are listed in `DEVELOPMENT_PROGRESS.md`.

## Database changes
- Migration 0007: `users`, `user_sessions`, `audit_events`.
- Migration 0008: indexes on two foreign keys.

## API endpoints added (under `/api/v1`)
- `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`, `POST /auth/change-password`
- `GET, POST /users`; `GET, PATCH /users/{id}`; `POST /users/{id}/reset-password`; `POST /users/{id}/unlock`; `GET, DELETE /users/{id}/sessions`
- `GET /audit-events`
- Existing routes now require sign-in and a role, except health, version and login.

## Test results
- Backend: 1,319 passed (run 2026-12-21); format, lint and type checks clean. Line coverage was 100% of `app/` when last measured (10D/10E).
- Frontend: 252 passed (CI log, 2026-12-21).
- Browser: 154 passed (recorded at 10E).
- Load: see `TESTING.md`, section 10F.

## Known limitations
- Docker images and `docker compose` have not been run by the developer; the backup script was tested with a stand-in.
- Browser tests use Chromium only.
- Load testing: short bursts in a sandbox, not on the server.
- Backups stay on the server unless copied off; container log size is not capped.
- A limit suggested by the infeasibility diagnosis is exact, so whole-gram rounding may need slightly more room.

## Remaining (owner)
1. Confirm the CI run for the latest commit is green.
2. Update the VM; if not yet done, turn on the app's login (`DEPLOYMENT.md`).
3. After sign-in works there, decide whether to remove the Caddy password.
4. Install the nightly backup, test a copy off the VM.
5. Before real use: enter nutrition requirements and ingredient values from reviewed sources and approve a specification. None are pre-loaded.
6. Review Phases 2 to 6, 8, 9 and 10.

## Recommended next
Phase 10 is the last phase in `AGENT.md`. Do the items above, then have a poultry nutrition professional check real formulations before any feeding or sale.
