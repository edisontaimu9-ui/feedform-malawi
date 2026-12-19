# FeedForm Malawi — Authentication and roles

Status: design agreed, database built (10B2a) and login core built (10B2b): sign-in, sign-out, who-am-I, change password, throttling and the first-administrator command work. Role checks, the CSRF header and the audit of data changes follow in 10B2c, user administration in 10B2d, the screens in 10B2e. Until 10B2c is finished no other endpoint asks for a login, so the roles and `must_change_password` are recorded but not yet enforced.

## Why
The application has so far been protected only by the Caddy password in front of it. Anyone with that one password, or any route to the API, can change or delete everything, and nothing records who did what. Login and roles give each person their own account, limit what a role can change, and keep a record of changes.

## Decisions (and why)

| # | Decision | Reason |
|---|---|---|
| 1 | **Session cookie**, not a bearer token. A random 256-bit token in an `HttpOnly`, `SameSite=Strict` cookie (`Secure` over HTTPS), path `/api`. Only its SHA-256 hash is stored. | Caddy's basic auth already uses the `Authorization` header, so a bearer token would clash with it. A server-side session can be revoked at once, needs no token library and cannot be read by page scripts. A copy of the database cannot be used to log in. |
| 2 | **CSRF**: every request that changes data must carry the header `X-FeedForm-Client: 1`, on top of `SameSite=Strict`. | A browser will not add a custom header to a cross-site request unless the CORS allow-list permits it. |
| 3 | **Passwords** hashed with Python's built-in `scrypt` (parameters stored in the hash so they can be raised later and old hashes upgraded at login). Length 12 to 128, no composition rules, refused if equal to the username or on a short list of very common passwords. | No new dependency. Length matters more than character rules. |
| 4 | **Login throttling.** 5 wrong passwords lock that account for 15 minutes; an administrator can unlock it. The reply is the same for a wrong password and an unknown name, and a password is hashed even for an unknown name. | Slows guessing without revealing which names exist. A person could lock someone else out for 15 minutes; accepted for a small user group. |
| 5 | **Session life.** 8 hours idle, 7 days at most. Logging out, changing the password or deactivating the account ends sessions. | Short enough for a shared office computer. |
| 6 | **No default account.** The first administrator is made on purpose with `python -m app.cli create-admin`. Until then every protected route answers 401. | A default password is the most common way in. |
| 7 | **No on/off switch** for login. | An off switch is an insecure code path that someone will leave on. Development and tests use real logins. |
| 8 | **Audit trail** in `audit_events`: logins and failures, logouts, every user change, and every successful change to data (who, method, path, status, request id). Append-only; administrators can read it. | Answers "who changed this price". |
| 9 | **A route that forgets its role is a failing test.** Every route must name the lowest role it needs or be on the short public list. | Stops a future endpoint from being left open by mistake. |

## Roles

| Role | May do |
|---|---|
| `viewer` | Read everything: ingredients, prices, suppliers, specifications, saved formulations, runs, reports and downloads. Use the calculators that store nothing: evaluate, Pearson Square, comparison and what-if analysis. |
| `nutritionist` | Everything a viewer can, and change data: ingredients and their nutrient values, suppliers and prices, data sources, specifications (including approving and archiving them), saved formulations, and optimiser runs; import ingredients from CSV. |
| `admin` | Everything a nutritionist can, and manage users, application settings, sessions and the audit trail. |

A change of mind about who may approve a specification is one line in the permission table in code. Approving a specification is a professional judgement, so the `nutritionist` role is expected to be held only by people able to make it.

Public (no login): `GET /health`, `GET /health/ready`, `GET /meta/version`, `POST /auth/login`.

## Endpoints (as designed; the first four are built, 10B2b)

| Method | Path | Role |
|---|---|---|
| POST | `/auth/login` | public. Body `username`, `password`. 200 sets the cookie and returns the user; 401 for a wrong name or password; 423 while locked; 429 when one address fails too often |
| POST | `/auth/logout` | any signed-in user |
| GET | `/auth/me` | any signed-in user (name, role, `must_change_password`) |
| POST | `/auth/change-password` | any signed-in user. Body `current_password`, `new_password`. Ends the other sessions |
| GET, POST | `/users` | admin (10B2d) |
| GET, PATCH | `/users/{id}` | admin. Display name, role, active |
| POST | `/users/{id}/reset-password` | admin. Sets a temporary password and `must_change_password` |
| POST | `/users/{id}/unlock` | admin |
| GET, DELETE | `/users/{id}/sessions` | admin |
| GET | `/audit-events` | admin. Paged, newest first, filter by user, event, date |

The last active administrator cannot be deactivated or demoted. A person cannot remove their own admin role if they are the last one.

## What 10B2b built, and the details that the design left open

- **Endpoints built:** `POST /auth/login`, `POST /auth/logout` (204), `GET /auth/me`, `POST /auth/change-password` (204). The cookie is named `feedform_session`, lasts 7 days (`Max-Age`) and is sent only to paths under `/api`.
- **First administrator:** `python -m app.cli create-admin [--username U] [--display-name N]` asks for the password twice without showing it. It can be run again to make another administrator, which is the way back in if every administrator password is lost. On the server: `docker compose exec backend python -m app.cli create-admin` (add `-it` if the terminal does not prompt).
- **Usernames:** 3 to 60 characters: lower-case letters, digits, `.`, `_`, `-`, starting with a letter or digit. Typed names are trimmed and lower-cased, so `  Amina ` signs in as `amina`. A name that does not fit this pattern is treated as unknown without asking the database.
- **Passwords:** 12 to 128 characters, not the username (any case), not on a built-in list of about 40 very common passwords of 12 or more characters. Text is Unicode-normalised (NFKC) before hashing so a password typed on another keyboard still matches. scrypt with N=2^15, r=8, p=3 (32 MiB, about 0.28 s a login here); a stored hash with other parameters still works and is rewritten with today's at the next login. A stored hash with absurd parameters is never run.
- **Lockout:** the 5th wrong password locks the account for 15 minutes and that attempt is answered 423; the counter then starts again from zero. A right password resets it. Deactivated accounts get the ordinary 401 and are not counted. While locked, even the right password is refused (423 with `Retry-After`).
- **A wrong current password at change-password** counts towards the same lock (so a stolen session cannot be used to guess the password) and is a 422 on `current_password`. A new password that breaks the rules is a 422 on `new_password` and is not counted as a guess.
- **One address failing too often:** 20 failed logins from one address in 15 minutes and that address gets 429 (with `Retry-After`) for the rest of the window, whatever name and password it sends. The count is read from the audit trail, so it survives a restart and needs no extra table. Behind a proxy every request seems to come from the proxy; set `CLIENT_IP_HEADER=X-Forwarded-For` (Caddy) and the **last** value in that header is used, because it is the one the trusted proxy added.
- **Cookie flag:** `Secure` is set in production. `SESSION_COOKIE_SECURE=false` turns it off for a production server reached over plain HTTP; `true` turns it on elsewhere.
- **Sessions:** a session is valid while it is not revoked, is under 7 days old, was used in the last 8 hours, and its person is active. Use is written at most once a minute. At login the person's sessions that expired or were revoked more than 30 days ago are deleted.
- **Audit events written so far:** `login`, `login_failed` (detail `reason`: `unknown_user`, `wrong_password`, `inactive`), `account_locked`, `logout`, `password_changed`, `password_change_failed`, `user_created`. An unknown name is written down only if it is a well-formed username, so a password pasted into the name box is not logged. Requests refused with 423 or 429 are not logged, so a flood of attempts cannot flood the trail.
- **Not yet (later steps):** role checks and the CSRF header on every route (10B2c), the cross-origin cookie settings that a separate development server needs (10B2c/e), blocking a person with `must_change_password` from everything except changing it (10B2c), user and audit endpoints (10B2d), unlock and reset (10B2d).

## Database (migration 0007)
`users`, `user_sessions`, `audit_events`. Full column list in DATABASE.md section 2e. No rows are created by the migration.

## Rollout plan
1. 10B2b to 10B2e build and test it. The deployed copy is unchanged until the whole sub-phase is pushed and rebuilt.
2. After the rebuild, create the first administrator on the server: `docker compose exec backend python -m app.cli create-admin`.
3. Sign in, create the other accounts, then decide whether to keep the Caddy password as a second layer or remove it. Both work together: the Caddy password uses the `Authorization` header and the app uses its cookie.

## Not included
Sign-in by e-mail link or a phone number, two-factor codes, password-reset by e-mail (an administrator resets passwords), single sign-on, and per-record ownership (a nutritionist may change any record).
