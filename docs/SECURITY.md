# FeedForm Malawi — Security

Status: Phase 10B review done. This is a review of the code and of a running copy, not a penetration test by an outside party.

## What protects the application today

| Layer | Protection |
|---|---|
| Network | Docker ports are bound to `127.0.0.1` by default (`BIND_ADDR`). The live server is reached only through Caddy. |
| Transport and login | Caddy gives HTTPS and one HTTP basic-auth login (see DEPLOYMENT.md). **The app has no login of its own**, so this password is the only protection. Anyone who can reach the API directly, or who has the password, can read, change and delete everything. |
| Input | Every request body and parameter is checked by Pydantic; database access is through the ORM with bound parameters (no SQL is built from user text). |
| Output | Errors use one envelope and never show a traceback. API docs are off when `APP_ENV=production`. Spreadsheet and CSV exports stop text from being run as a formula. The React app has no raw-HTML sinks. |
| Secrets | None are in the repository or its history. `.env` is ignored; a production start is refused while the database URL still holds the placeholder password. |
| Dependencies | `pip-audit` and `npm audit` found nothing (10A). |

## Phase 10B changes

- **Request-size limit.** Before, a 50 MB request body was read and parsed in full. Now the API refuses a body over 1.5 MB (`MAX_REQUEST_BYTES`, default 1,500,000) with a 413 in the usual error envelope, whether the size is declared or the body arrives in chunks. The CSV import keeps its own 1 MB message for files between 1.0 and 1.5 MB. nginx stops anything above 2 MB and answers in the same envelope.
- **Security headers** on every API response, including errors and CORS preflights: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`. nginx sends the same on the web pages plus a Content-Security-Policy (scripts, styles and connections from the app's own origin only).
- **Request ids.** A client-supplied `X-Request-ID` is kept only if it is 1 to 64 letters, digits, `.`, `_` or `-`. Before, any text of any length was copied into response headers and error bodies.
- **Search boxes** treat `%` and `_` as the characters typed. Before, `%` matched everything and `_` any single character. This was a correctness fault, not an injection: values were already bound parameters.
- **Server banner** (`server: uvicorn`, nginx version) removed.
- **Compose** publishes ports on `127.0.0.1` unless `BIND_ADDR` says otherwise (it was `0.0.0.0`). The live server already set `127.0.0.1`.

## Checked and found sound

Documentation hidden in production; CORS refuses an origin that is not listed and answers a listed one; SQL-looking and path-traversal text in search and URLs is harmless; no secret in the tree or the git history; a nothing-stored guarantee after a refused request; no unsafe browser storage or HTML injection in the frontend.

## Open items

1. **Application login and roles (built, 10B2; waits for the owner's rollout).** The design is in AUTHENTICATION.md, the tables exist (migration 0007) and the login core is built (10B2b: scrypt passwords, cookie sessions, 5-failure lock, per-address limit, audit of logins). Since 10B2c **every API route except the four public ones asks for a login and a role**, every request that changes data must carry the `X-FeedForm-Client` header, a person with a temporary password can do nothing but change it, and each successful change to data is written to the audit trail. Since 10B2d an administrator can manage accounts (create with a temporary password, change role, deactivate, reset a password, unlock, end sign-ins) and read the audit trail through the API; the last active administrator cannot be removed, an administrator cannot reset their own password through the administrator route, and every such action is audited. Since 10B2e the web app has a sign-in page, forced change of a temporary password, role-aware screens, and Users and Audit trail pages (a viewer is not offered what the server would refuse, and the server refuses it anyway). Since 10B2f the deployment files carry the login settings through: `docker-compose.yml` passes `APP_ENV`, `SESSION_COOKIE_SECURE` and `CLIENT_IP_HEADER` to the API, and the web container's nginx now forwards one client address (before, it appended its neighbour's address to `X-Forwarded-For`, so behind Caddy every person would have shared one sign-in limit). The step-by-step rollout and the first administrator are in DEPLOYMENT.md. **Until the owner runs that rollout the deployed copy is unchanged and Caddy's password is its only protection; afterwards it is a second layer.** The address header is trusted only while Caddy is the sole way in (see DEPLOYMENT.md).
2. **HTTPS-only header.** Caddy does not send `Strict-Transport-Security` unless told to. Add `header Strict-Transport-Security "max-age=31536000"` inside the site block once HTTPS is known to work (this is hard to undo, so it is left to the owner).
3. **Password guessing.** Caddy basic auth has no lockout. Use a long random password (the DEPLOYMENT.md command makes one). A rate limit needs a Caddy plugin or a firewall rule.
4. **Default development passwords.** `docker-compose.yml` falls back to `feedform_dev` for the database when `POSTGRES_PASSWORD` is not set. Set it in `.env` on any server. The production guard only catches `change-me`.
5. **Content-Security-Policy in a browser (checked in 10E).** The app was loaded in a real browser under exactly the policy in `frontend/nginx.conf` (and once through real nginx): every page loads with no policy violation, console error or refused request, an injected inline script and a style attribute written into the page do not take effect, and a request to another site is blocked. The browser run used Chromium only; Firefox and Safari were not tried.
6. **Personal details in DEPLOYMENT.md.** It holds the owner's e-mail address and login name. Keep the repository private, or remove them.
7. Rate limiting, audit logging of who changed what, and backups of the `.env` are not in place.

## Reporting a problem

Tell the project owner directly; do not open a public issue for a vulnerability.
