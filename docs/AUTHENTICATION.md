# FeedForm Malawi — Authentication and roles

Status: design agreed, database built (10B2a), login core built (10B2b), role checks built (10B2c) and user administration with the audit API built (10B2d): every route except the four public ones needs a login and a role, every change needs the client header, a temporary password blocks everything but changing it, each successful change to data is audited, and an administrator can now manage accounts and read the audit trail through the API. The screens (10B2e) are built too, and the deployment files carry the settings through (10B2f). Since 10B2e the web app signs in and sends the header, so it works against this build; **the server runs the new build only after the owner follows the rollout in DEPLOYMENT.md.**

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

## Endpoints (all built: `/auth` in 10B2b, `/users` and `/audit-events` in 10B2d)

| Method | Path | Role |
|---|---|---|
| POST | `/auth/login` | public. Body `username`, `password`. 200 sets the cookie and returns the user; 401 for a wrong name or password; 423 while locked; 429 when one address fails too often |
| POST | `/auth/register` | public. Body `username`, `display_name`, `password`. **201** `{status: "pending", message}`: a request is recorded and **no account is made**. 409 for a name that is taken or already waiting; 422 for a bad name or password; 429 after 5 asks an hour from one address, or when 100 requests are waiting |
| POST | `/auth/logout` | any signed-in user |
| GET | `/auth/me` | any signed-in user (name, role, `must_change_password`) |
| POST | `/auth/change-password` | any signed-in user. Body `current_password`, `new_password`. Ends the other sessions |
| GET, POST | `/users` | admin |
| GET, PATCH | `/users/{id}` | admin. Display name, role, active |
| POST | `/users/{id}/reset-password` | admin. Sets a temporary password and `must_change_password` |
| POST | `/users/{id}/unlock` | admin |
| GET, DELETE | `/users/{id}/sessions` | admin |
| GET | `/account-requests` | admin. Waiting requests by default (`status` = `pending`, `approved`, `rejected`, `all`), oldest first |
| POST | `/account-requests/{id}/approve` | admin. Body `{role}`. Makes the account with that role and the password the person chose (no temporary password) |
| POST | `/account-requests/{id}/reject` | admin. Throws away the stored password hash; the name may ask again |
| GET | `/audit-events` | admin. Paged, newest first, filter by user, event, date |

The last active administrator cannot be deactivated or demoted (409). That covers the person themselves: an administrator who is the last one cannot step down.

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
- **Not yet (later steps):** user and audit endpoints (10B2d), unlock and reset (10B2d), the screens (10B2e).

## What 10B2c built, and the details that the design left open

- **One place for the rules:** `backend/app/api/access.py`. Each route names its lowest role in its decorator, `dependencies=[AS_VIEWER]`, `[AS_NUTRITIONIST]` or `[AS_ADMIN]`; the four public routes name none, and the three `/auth` routes for any signed-in person use the plain sign-in check. A role that the code does not know gets nothing.
- **A route that forgets its role is a failing test (decision 9).** `tests/integration/test_access_10b2c.py` reads the real API from its OpenAPI document and requires every route to be in a table of lowest roles. For each route it then signs in as a viewer, a nutritionist and an administrator and checks that exactly the roles named are let in (403 for the rest), and that a stranger gets 401 on every route that is not public.
- **Who may do what, where the design left a choice:** `GET /settings` is for every role, because the screens need the default currency and decimal places; `PATCH /settings` is for administrators. The calculators (`evaluate`, `analyse`, Pearson Square, comparison, sensitivity and their downloads) are for viewers because they store nothing. `POST /optimisations` is for nutritionists because every run is stored. Approving and archiving a specification are ordinary `PATCH`es and so need the nutritionist role, as designed.
- **Client header (decision 2).** Required on every method except GET, HEAD and OPTIONS, including sign-in and sign-out, and checked before the login, so a request without it is a 403 and not a 401. The value must be exactly `1`. CORS allows the header and credentials for the listed origins; `CORS_ORIGINS` containing `*` is refused at start-up because credentials with a wildcard would let any website use a signed-in person.
- **Temporary password.** A person with `must_change_password` gets 403 `PASSWORD_CHANGE_REQUIRED` from every route that needs a role, before the role is looked at. They can still call `GET /auth/me`, `POST /auth/change-password` and `POST /auth/logout`.
- **Audit of changes (decision 8).** After a request has been answered with a 2xx status, and only if it was a POST, PUT, PATCH or DELETE on a route that needs the nutritionist role or higher, one `data_changed` event is written: who (`user_id`, `username`), `method`, the real `path` (so "who changed price 17" can be answered), `status_code`, `request_id`, `ip_address` and `detail.route`, the route as written in the code (for example `/suppliers/{supplier_id}`, relative to `/api/v1`). Refused, invalid and missing-record requests, reads and the viewer calculators write nothing. The event is committed just after the change, in its own transaction, so a crash between the two could lose an event, and if writing it fails the change still stands and the failure is logged as an error (`Audit trail write failed`), because telling the person that a saved change failed would make them repeat it.
- **Order of checks.** Client header, then sign-in, then must-change-password, then role. A body that is not valid JSON is refused with 422 before the sign-in is looked at (the framework reads the body first); nothing is read or changed by it. A well-formed body with the wrong fields from a stranger is a 401.
- **Tests:** the shared `client` fixture is now an administrator who is signed in and sends the header, so the existing tests still show what each route does. `anon_client` is a stranger, and `client_for_role("viewer")` is a person with that role.

## What 10B2d built, and the details that the design left open

- **Endpoints built:** `GET` and `POST /users`, `GET` and `PATCH /users/{id}`, `POST /users/{id}/reset-password`, `POST /users/{id}/unlock`, `GET` and `DELETE /users/{id}/sessions`, and `GET /audit-events`. All are for administrators only. There is no migration: the 0007 tables are enough.
- **New accounts always start with a temporary password.** `POST /users` takes the username, display name, role and a temporary password chosen by the administrator, and always sets `must_change_password`, so the person must choose their own at first sign-in. The password is checked against the same rules as any other, and is never returned or written to the audit trail. There is no option to create an account without this flag.
- **The administrator chooses the temporary password; the server does not generate one.** That keeps one way of setting a password (the same rules everywhere) and means a password is never sent back in a response. The administrator hands it to the person by a route of their own.
- **`PATCH /users/{id}`** changes the display name, the role or `is_active`; the username never changes (the field is refused). At least one field is needed and none may be null. A role change takes effect on the person's next request, with no need to sign in again, because the role is read from the account on every request. Deactivating ends all the person's sign-ins at once (design decision 5). A change that would change nothing writes no audit event.
- **The last-administrator rule is checked under a lock.** The person and every active administrator are locked together in one query, in a fixed order, so two administrators cannot each remove the other at the same moment. An inactive administrator does not count. The answer is 409 (it depends on the state of other accounts).
- **Reset password** sets a new temporary password, sets `must_change_password`, ends all the person's sign-ins and lifts any lock. An administrator **cannot reset their own password** this way (422): their own account uses `POST /auth/change-password`, which asks for the current password, so a stolen administrator session cannot be used to take over the account silently.
- **Unlock** clears the lock and the count of wrong passwords. On an account that is neither locked nor holding wrong attempts it changes and writes nothing.
- **Sessions:** `GET /users/{id}/sessions` lists the person's most recent 100 sign-ins (newest first) with when and from where, and whether each is still live (`is_active`: not revoked, under 7 days old, used in the last 8 hours). The token and its hash are never returned. `DELETE` signs the person out everywhere (204), including the administrator's own sessions if they point it at themselves.
- **Audit events written by an administrator's actions:** `user_updated` (detail `changes` with `from` and `to` for each field, `by`, and `sessions_revoked` if deactivating ended any), `password_reset` (`by`, `sessions_revoked`), `account_unlocked` (`by`, `was_locked`) and `sessions_revoked` (`by`, `count`; not written when there was nothing to end). `user_created` now also names the administrator in `created_by`. Each event is recorded against the person it concerns, so filtering the trail by that person shows everything done to them. Every one of these requests is also recorded as an ordinary `data_changed` event naming the administrator and the route, because these routes need the administrator role.
- **`GET /audit-events`:** newest first, paged like the other lists. Filters: `user_id`, `event` (exact name, up to 40 characters), `date_from` and `date_to`. Dates are whole **UTC** days and both ends are included; a range that runs backwards is a 422. The trail is read-only: no method other than GET exists on it.
- **Not yet:** the screens (10B2e) and the Docker and deployment settings (10B2f). A person cannot yet be deleted, only deactivated, so their audit history always stays attached to a name.

## What 10B2e built, and the details that the design left open

- **Nothing shows until somebody has signed in.** `AuthGate` asks `GET /auth/me`. No session: only the sign-in page. A temporary password: only the "Choose your own password" page (with a way to sign out). The server cannot be reached: an error and "Try again", never the sign-in page, so an outage is not mistaken for a sign-out. The server enforces all of it; the gate is what the person sees.
- **The API client** (`src/api/client.ts`) now sends `X-FeedForm-Client: 1` on every request that is not GET, HEAD or OPTIONS (including sign-in, sign-out and file requests that change data) and sends the cookie (`same-origin`, or `include` when `VITE_API_BASE_URL` is a full URL). All fetches go through one helper. A 401 on any call except `/auth/login` and `/auth/me` puts the person back at the sign-in page with "Your session has ended"; a 403 `PASSWORD_CHANGE_REQUIRED` (an administrator reset the password mid-session) shows the change-password page. A wrong password is an ordinary answer, not an ended session.
- **Screens follow the role, and the server stays the guard.** Pages and buttons the role cannot use are left out (`<Can>`, `useCanChange`, `RequireRole`), so nobody is offered a button that ends in a refusal. A viewer sees every list, value and price but no add, edit, deactivate, delete, approve, archive, copy, save or import; the optimiser's Run button is replaced by an explanation (a run is stored, so it needs the nutritionist role), while the calculators (Pearson Square, Formulation, Compare, Sensitivity) stay for everybody. A viewer opening a specification sees its fields greyed out, not a form that cannot be saved. `/ingredients/new`, `/ingredients/import`, `/users`, `/users/{id}` and `/audit` show "No access" to a role that is too low and make no request. The menu shows Users and Audit trail only to administrators.
- **Users** (`/users`): filter by search, role and status; each person's roles and flags (inactive, locked, temporary password) at a glance; a New user form that starts at the least powerful role and says what each role is for. **A person** (`/users/{id}`): rename, change role, deactivate (after a question) and reactivate, unlock, reset password, list the sign-ins with a plain device name ("Chrome on Android") and whether each is live, and sign the person out everywhere. The administrator's own page has no reset form (it points to the account page, as the server also refuses it) and warns before the own role is changed. The server's refusals (last administrator, weak password, name taken) are shown as the server wrote them.
- **Audit trail** (`/audit`): newest first, filtered by person, event and UTC day; each event named in plain words with a one-line description built only from what the server recorded. Nothing on it can be changed. Passwords never reach it.
- **Account** (`/account`): who the person is, and change password (typed twice; the other sign-ins end).
- **Not yet (10B2f):** the Docker and Caddy settings, `SESSION_COOKIE_SECURE`, `CLIENT_IP_HEADER`, and the first administrator on the server. The `/api` proxy in `vite.config.ts` keeps the browser on one origin in development, so the `Path=/api` cookie works there too.

## What 10B2f built, and the details that the design left open

- **The three settings reach the API.** `docker-compose.yml` passes `APP_ENV` (default `development`, as before), `SESSION_COOKIE_SECURE` and `CLIENT_IP_HEADER` (both empty by default) from the project's `.env`. Local use needs no change. An empty `SESSION_COOKIE_SECURE` now means \"the default for this environment\" (before, an empty value would have been refused as neither true nor false); a value such as `maybe` is still refused.
- **One client address through two proxies.** Behind Caddy the request passes Caddy and then the web container's nginx. nginx used to append Caddy's address to `X-Forwarded-For`, and the API takes the last value, so everybody would have been \"Caddy\": one shared sign-in limit of 20 failures in 15 minutes, and the same address in every audit event. nginx now sends exactly one value: the last address in the incoming `X-Forwarded-For`, or the connecting address when there is none (SSH tunnel). It also sets `X-Real-IP` to the same value and ignores any `X-Real-IP` the caller sent.
- **When the header is safe.** The API trusts the header only when `CLIENT_IP_HEADER` names it, and the value is only as good as the proxy in front. Caddy's default replaces a visitor's own `X-Forwarded-For`. Anyone who can reach the web port directly (not through Caddy) can write that header, which would let them dodge the per-address limit; the per-account lock of 5 failures still holds. So `BIND_ADDR` stays `127.0.0.1`, and Caddy gets no `trusted_proxies`.
- **Rollout and rollback** are in DEPLOYMENT.md: settings in the VM's `.env`, pull and rebuild, `create-admin` through `ssh -t`, then sign in and create accounts. The Caddy password stays as a second layer until the sign-in has been seen on the real server.
- **Not done here:** the Docker images, Caddy and HTTPS were not run (no Docker in the build environment); `Strict-Transport-Security` stays an owner's decision (SECURITY.md).

## Database (migration 0007)
`users`, `user_sessions`, `audit_events`. Full column list in DATABASE.md section 2e. No rows are created by the migration.

## Rollout plan
1. 10B2b to 10B2e build and test it. The deployed copy is unchanged until the whole sub-phase is pushed and rebuilt.
2. After the rebuild, create the first administrator on the server: `ssh -t ... 'cd ~/projects/feedform-malawi && docker compose exec backend python -m app.cli create-admin'` (exact commands in DEPLOYMENT.md, which also lists the three `.env` settings to add first).
3. Sign in, create the other accounts, then decide whether to keep the Caddy password as a second layer or remove it. Both work together: the Caddy password uses the `Authorization` header and the app uses its cookie.

## Not included
Sign-in by e-mail link or a phone number, two-factor codes, password-reset by e-mail (an administrator resets passwords), single sign-on, and per-record ownership (a nutritionist may change any record).

## Asking for an account, approved by an administrator (migration 0009)

- **A request is not an account.** `POST /auth/register` only inserts a row in `account_requests`. The person has no row in `users`, so nothing about a waiting request can sign in, and sign-in gives the same "Username or password is incorrect" it gives for any unknown name.
- **The applicant never chooses the role.** The request has no role field (an extra field is a 422). The administrator picks it on approval; the screen starts at `viewer`. Nobody can become a nutritionist or administrator without an administrator doing it.
- **The password the person chose is kept as a scrypt hash only while the request waits.** Approval copies the hash to the new account with `must_change_password` off (the person already chose their own password, so there is no temporary one to hand over). Approval and rejection both clear the hash from the request; the table refuses a decided request that still holds one, and a waiting request without one.
- **Limits, because the form is public:** 5 asks an hour from one address (a refused ask, such as a taken name, counts, so probing names is limited too; counted from the audit trail like the sign-in limit), and no new requests while 100 are waiting. A name that is taken or already waiting gets 409 "That username is not available": unlike sign-in this does tell a stranger that the name exists, which is the price of letting people pick a name; the limit above bounds how fast it can be used for that. One waiting request per name is enforced by a partial unique index; a rejected name may ask again.
- **Audit events:** `account_requested`, `account_request_refused` (detail `reason`), `account_approved` (detail `role`, `by`, `account_request_id`) and `account_rejected`. The password is never written to the trail.
- **Screens:** "Request an account" on the sign-in page (with a repeated password); "Account requests" above the user list for administrators, with a role box and Approve / Reject (rejection asks first). The section is hidden when nobody is waiting.
- **Not included:** e-mail or other notice to the person (they are told on screen that an administrator must approve, and the administrator tells them), reasons for rejection, and expiry of old waiting requests.
