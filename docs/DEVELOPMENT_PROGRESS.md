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

## Phase 1 — Application foundation: COMPLETE (approved)
**Delivered**
- Backend: FastAPI app factory, environment-based settings (remote PostgreSQL via `DATABASE_URL`, provider URL forms accepted, production guard against placeholder password), single error envelope with request IDs, health/readiness/version/settings endpoints, SQLAlchemy 2 base + naming convention, Alembic with migrations 0001 (schema) and 0002 (structural seed), layered package structure ready for domain code.
- Database: 7 tables (species, production_categories, feeding_stages, currencies, ingredient_categories, nutrients, app_settings); seeded with structure only.
- Frontend: React + TypeScript + Vite app shell (responsive: bottom nav on phones, sidebar on desktop; light/dark), typed API client with error mapping, dashboard with live system status, honest "planned — Phase N" pages for later modules, error boundary.
- Tooling: pinned dependencies, ruff, mypy strict, pytest (+coverage), Vitest, Dockerfiles + docker-compose, GitHub Actions CI, docs/SETUP.md.

**Verified (real PostgreSQL 16):** 45 backend tests, 100% coverage; migrations up/down/up and no model drift; ruff and mypy clean; 10 frontend tests; typecheck and build pass; 0 npm audit findings; live run through the Vite dev proxy.
**Not verified:** Docker builds / docker-compose and the CI workflow (no Docker or Actions runner available).

**Deviations from the Phase 0 plan:** (1) `users` removed from Phase 1; `user_settings` became single-user `app_settings` (auth deferred by decision). (2) Digestible amino-acid definitions not seeded (basis must come from the Ross document). (3) Only reference tables created now; other tables arrive with the features that use them. (4) `psycopg` (no `[binary]` extra) and plain `uvicorn` are used; Docker installs libpq. (5) SciPy/NumPy/ReportLab/openpyxl removed from Phase 1 requirements; added when first used.

**Known limitations:** no ESLint yet (typecheck only); `StarletteDeprecationWarning` from the test client suggests a future `httpx2` migration; default batch size (100 kg) is an application default, not nutritional data.

## Phase 2 — Ingredient database: COMPLETE (pending review)
**Delivered**
- Backend: data sources with provenance rules; ingredients (category, availability, inclusion limits with rationale, quality notes, active/inactive); sourced nutrient values with a single *selected* value per nutrient; completeness against the 13 core nutrients (missing is never zero); suppliers; supplier price records with history; CSV import (dry-run, all-or-nothing) and export; delete safeguards (confirmation + usage registry that later phases extend + deactivate).
- Frontend: ingredient list (search, filters, sort, pagination; cards on phones), create/edit, detail with provenance per value, alternatives and "use this value", add/edit value with inline new data source, prices with history, suppliers page, data sources page, import/export page.
- Database: migration 0003 (5 tables). No data seeded.
- Docs: API, DATABASE, TESTING updated; new IMPORT_FORMAT.md.

**Verified:** see TESTING.md (155 backend / 28 frontend tests, 100% backend coverage, strict typing, real PostgreSQL).
**Not verified:** Docker/CI (still no runner); UI in a real browser.

**Deviations from the plan:** (1) `analysis_date` moved from source to value. (2) CSV import takes a raw `text/csv` body instead of multipart (avoids a new dependency). (3) Permanent delete needs `confirm=true`. (4) Cross-supplier price comparison left to Phase 8 as planned. (5) Seed policy kept: no ingredient data seeded; one clearly marked illustrative CSV row is provided under docs/examples.

**Known limitations / decisions for later phases**
- Only **total** amino acids exist. Digestible amino acids can be added once the Ross 308 document basis is confirmed (Phase 6 groundwork).
- An unset maximum inclusion is stored as NULL ("no limit recorded"); Phase 7 must decide how the optimiser handles ingredients with no recorded maximum.
- The metabolisable-energy system (e.g. AMEn) is not a separate field; it is described by the nutrient definition and the cited source.
- Deleting the selected value leaves that nutrient with no selected value (flagged as missing); no alternative is promoted automatically.
- The value form lists the first 200 data sources.
- Import never updates existing ingredient attributes; export does not carry which value is selected.
- No ESLint yet; no browser-level (end-to-end) tests until Phase 10.

## Phase 3 — Nutritional calculation engine: COMPLETE (pending review)
Stages: **3A** pure engine + unit tests (done) · **3B** service and API (done) · **3C** docs, hardening and phase report (done).

**3A delivered:** `app/domain/nutrition` (models, units, engine): weighted-average composition for any nutrient code, missing-data handling (never zero), contribution reports, verification roll-up, inclusion %, cost (total, per kg, per 50 kg, per 100 kg), display rounding, kcal↔MJ constant. 37 unit tests, 100% coverage of the module; hand-calculated golden cases, rounding, invalid input, scaling and ordering invariants. See FORMULATION_METHODOLOGY.md section 1.
**3A not yet done:** no database access or API (3B); no frontend (analysis UI arrives with Phase 5).

**3B delivered:** `POST /api/v1/calculations/analyse` (read-only). `calculation_service` loads the selected nutrient value per ingredient (species-aware) and hands plain numbers to the 3A engine. `price_resolution_service` implements the documented price rule (price date, currency, named or cheapest supplier, optional transport, no silent fallback, no price is never zero) and reports which price was used and why. The response carries `missing_data`, `data_quality` (weakest verification, fully verified flag) and a notice that results are not an adequacy assessment. No database changes, no migration.
**3B verified (real PostgreSQL 16):** 220 backend tests pass (28 new), 100% line coverage of `app/`, ruff check and format, and mypy strict clean (app and tests). Two deliberate rule breaks were caught by the new tests.
**3B not done / limitations:** no frontend (analysis UI arrives with Phase 5); inclusion limits, available quantity and minimum order are not checked here (Phases 5, 7 and 8); the lowest-price rule is a documented default, not a recommendation, and Phase 8 adds supplier comparison; prices in a different currency are never converted; Docker and CI still not run in this environment.

**3C delivered:** hardening of `POST /calculations/analyse`: oversized or non-positive ids and NUL characters in nutrient, species or currency codes returned 500; they are now 422 `VALIDATION_ERROR` (6 new tests). Docs and phase report.

**Phase 3 report**
- Implemented: weighted-average composition (CP, ME, Ca, total and available P, amino acids, fat, fibre, moisture), cost, contribution reports, price resolution, missing-data and data-quality reporting.
- Endpoint added: `POST /api/v1/calculations/analyse`. Database changes: none.
- Tests: 226 backend tests pass with 100% line coverage of `app/` (PostgreSQL 16); ruff, format and mypy strict clean; frontend typecheck, tests and build pass.
- Known limitations: no analysis UI (Phase 5); total amino acids only; inclusion and availability limits not enforced (Phases 5, 7); no currency conversion; Docker and CI not verified here.
- Not checked: whether other endpoints accept the same malformed identifiers. Review in Phase 10 at the latest.
- Recommended next: Phase 4, Pearson Square.

## Phase 4 — Pearson Square: COMPLETE (pending review)
Stages: **4A** pure engine + unit tests (done) · **4B** API (done) · **4C** screen (done) · **4D** hardening and phase report (done).

**4A delivered:** `app/domain/pearson`: cross-differences, parts, percentages and batch quantities in exact `Decimal`; quantities rounded to the gram and summing to the batch; unreachable targets and invalid numbers rejected. No API, database or UI changes yet.

**4B delivered:** `POST /api/v1/calculations/pearson-square` for stored or typed-in values. A missing selected value is an error, never zero. No database changes. No UI yet.

**4C delivered:** Pearson Square page: stored or typed-in ingredients, any nutrient (default crude protein), the square diagram, parts, percentages, kg and the single-nutrient notice. A result is cleared as soon as an input changes. The ingredient picker lists the first 200 active ingredients. 2 new frontend tests; layout not yet checked in a real browser.

**4D delivered:** fixed an answer to older inputs appearing when an input was edited during loading (test added); parts labels in the square shortened; concentrations shown to 4 decimals. Page checked in headless Chromium at 360 px, light and dark, with no horizontal overflow.

**Phase 4 report**
- Implemented: Pearson Square engine, `POST /api/v1/calculations/pearson-square`, and the Pearson Square page. Database changes: none.
- Tests: 254 backend tests with 100% line coverage of `app/`, 31 frontend tests; ruff, mypy strict, typecheck and build pass.
- Known limitations: one nutrient and two ingredients only; no cost; results are not saved; the ingredient picker lists the first 200 active ingredients; Pearson sits off-screen in the bottom bar on narrow phones (swipe to reach it); decimal commas are rejected; Docker and CI not verified here.
- Recommended next: Phase 5, multi-ingredient manual formulation.

## Phase 5 — Manual multi-ingredient formulation: COMPLETE (pending review)
Stages: **5A** pure engine (done) · **5B** API (done) · **5C** workspace screen (done) · **5D** save formulations (migration) (done) · **5E** hardening and phase report (done).

**5A delivered:** `app/domain/formulation`: batch total check (tolerance under 1 g), per-nutrient status against caller-supplied min/max (inclusive, exact values) and an overall status. Missing data is never judged. No default requirements (Phase 6). No API, database or UI changes yet.

**5B delivered:** `POST /api/v1/calculations/evaluate` (read-only): the full `analyse` result plus batch-total and target checks. Targets are supplied by the caller, and a nutrient named only in the targets is calculated too. Unknown nutrients and percentages above 100 are rejected. No database changes, no migration, no UI yet (5C).

**5C delivered:** Formulation page: add and remove ingredients, quantities and batch size, optional per-nutrient targets, live analysis (calls `evaluate` 400 ms after typing stops), batch difference, target status, inclusion %, cost and the nutrient table with missing data. A result is cleared as soon as an input changes. 4 new frontend tests; checked in headless Chromium at 360 px, light and dark, against the real backend, with no horizontal overflow. No database changes. Limitations: nothing is saved (5D); the cheapest supplier price is always used (no supplier choice on screen); no charts; the picker lists the first 200 active ingredients; on a phone the result sits below the inputs.

**5D delivered:** migration 0004 (`formulations`, `formulation_ingredients`, `formulation_nutrient_results`); `GET/POST /formulations`, `GET/PUT/DELETE /formulations/{id}`; save, open, update, save-as-new and delete on the Formulation page. The server recalculates everything on save and stores a snapshot. A mix that does not add up to the batch cannot be saved. An ingredient used in a saved formulation cannot be permanently deleted. Deviations from the design: no feeding stage or specification columns yet (Phase 6 adds them), no archive status (delete is permanent after confirmation), PUT instead of PATCH. Limitations: opening a record recalculates with current data and cheapest prices, and the stored snapshot has no screen of its own yet (Phase 9 reports use it); the list shows the 200 most recent.

**5E delivered:** hardening of the formulation endpoints and of paging. About 70 awkward inputs were tried against `evaluate` and `/formulations` (duplicate and unknown ingredients, unknown or inactive suppliers and ingredients, NaN and exponent quantities, the largest allowed batch, extreme price dates, bad targets, malformed JSON, bad ids). One defect was found: a very large `page` value on any list endpoint returned 500 (`bigint out of range`). `page` is now limited to 1 000 000, so it is a 422 on formulations, ingredients, suppliers and data sources (16 tests). A description of only spaces is now stored as no description (1 test). Also locked in by new tests: name tidying and case-insensitive uniqueness, the largest batch saving cleanly, ten rejected-save cases that store nothing, and malformed bodies on both endpoints. Each fix was reverted once to confirm its tests fail without it. No database changes, no migration, no frontend changes.

**Phase 5 report**
- Implemented: formulation engine (batch total check, targets), `POST /api/v1/calculations/evaluate`, the Formulation page with live analysis, saved formulations (migration 0004, `GET/POST /formulations`, `GET/PUT/DELETE /formulations/{id}`), and hardening of paging.
- Tests: 325 backend tests with 100% line coverage of `app/` (PostgreSQL 16); ruff, format and mypy strict clean; 37 frontend tests, typecheck and production build pass.
- Known limitations: targets are typed in by the user and none are built in (Phase 6); the cheapest supplier price is always used and there is no supplier choice on screen; amino acids are totals only; the ingredient picker lists the first 200 active ingredients; the saved list shows the 200 most recent; opening a saved formulation recalculates with current data and prices, and its stored snapshot has no screen yet (Phase 9); opening another saved formulation replaces the working screen without a warning about unsaved edits; decimal commas are rejected; inclusion limits and available quantity are not checked (Phases 7 and 8); no charts.
- Not verified: Docker and CI (no runner here); the formulation screen was last checked in a real browser at the end of 5C, and 5D and 5E did not add a browser check.
- Not checked: whether every other endpoint rejects malformed input as cleanly as the formulation endpoints. Review in Phase 10 at the latest.
- Recommended next: Phase 6, broiler nutrition requirements.

## Phase 6 — Broiler nutrition requirements: COMPLETE (pending review)

**Delivered:** migration 0005 (`nutritional_specifications`, `specification_requirements`, link columns on `formulations`, 12 digestible amino-acid nutrient definitions); `GET /feeding-stages` and the specification API (list, create, read, edit, status, copy, delete, one-requirement upsert and delete); `specification_id` on `evaluate` and on saving a formulation; a Specifications screen (list, filters, create, edit details, edit requirements, approve, archive, copy, delete); a specification picker on the Formulation page that shows the source, year, stage, breed and digestible basis; saved formulations record the specification they used.

**Rules built in (all covered by tests):**
- Nothing is seeded or defaulted. A specification without a row for a nutrient has no requirement for it. Every specification needs a data source, and the stage, breed, version and publication year are stored with it.
- Digestible and total amino acids are separate nutrients, and each digestible basis (standardised, apparent, true ileal) is separate again. A digestible requirement is only ever checked against ingredient values on the same basis. With only a total value, or a value on another basis, the check reports missing data and is never estimated.
- One specification can use only one digestible basis.
- Approval needs at least one requirement. Archived specifications are read-only and cannot be used for new formulations. Changing an approved specification flags it as edited by the user. A copy is a flagged draft.
- Draft specifications and specifications whose source is a user estimate can be used, with a visible warning. A requirement with only a target value cannot be checked and is listed in a warning.
- A specification used by a saved formulation, or a data source used by a specification, cannot be deleted.

**Decision for the owner:** the digestibility basis used by the Ross 308 documents could not be confirmed here, so all three ileal bases exist as separate nutrients. Check which basis your document states, enter the requirements on that basis, and enter ingredient values on the same basis.

**Verification:** 391 backend tests (325 before) with 100% line coverage of `app/`; ruff, format and mypy strict clean; migration 0005 runs up, down and up again. Each of four safety rules (one basis, archived read-only, used source protected, archived refused in evaluate) was switched off once to confirm a test fails without it. 57 frontend tests (37 before), typecheck and production build pass.

**Phase 6 report**
- Known limitations: no sign-in yet, so "authorised users" cannot be enforced until Phase 10 (anyone who can reach the app can edit); `target` values are stored and shown but only minimum and maximum are checked; no ratio constraints (Ca:avP) yet; only digestible lysine, methionine, methionine + cystine and threonine have digestible definitions (others can be added by migration); a specification belongs to one stage and a breed is free text; the stage filter assumes the single broiler category; the saved formulation list shows the specification name as saved, not its current name; opening a saved formulation shows limits that differ from its specification as your own targets.
- Not verified: Docker and CI; the new screens were not opened in a real browser (the test environment has no browser), only exercised through component tests and API tests.
- Not done on purpose: no Ross 308 values were entered, because they must come from the reviewed document and not from memory.
- Recommended next: Phase 7, least-cost optimisation. It needs at least one approved specification and ingredient values on the matching basis before it can produce a meaningful result.

## Phase 7 — Least-cost optimisation: COMPLETE (approved 2026-12-17)
Stages: **7A** pure LP engine (done) · **7B** gram rounding, strict check, cost per kg / 50 kg / 100 kg (done) · **7C** binding constraints and margins (done) · **7D** infeasibility diagnosis (done) · **7E** API and saved runs (done) · **7F** optimiser screen (done) · **7G** hardening and phase report (done).

**7A delivered:** `app/domain/optimisation`: `optimise_least_cost(batch_kg, ingredients, targets)` using `scipy.optimize.linprog` (HiGHS). Minimises cost subject to the batch total, nutrient minimum/maximum limits, per-ingredient inclusion limits (% of batch) and available quantity. Rules: a missing price or nutrient value is never treated as zero (an ingredient that could be used and lacks one gives status `missing_data` and nothing is solved); ingredients are sorted by key so input order does not change the answer; the solver works on fractions of the batch so batch size does not affect it; its answer is re-checked with exact Decimal arithmetic and is never returned as `optimal` if a constraint fails (`solver_error`). Statuses: `optimal`, `infeasible`, `unbounded`, `missing_data`, `solver_error`. Invalid input raises `CalculationError`. Adds `numpy` and `scipy` to `requirements.txt` and a mypy override for untyped `scipy`. No API, database or UI changes.
- Limitations in 7A: no binding constraints or margins (7C); infeasible results do not yet say which limit is responsible (7D); ratio constraints (Ca:avP) not supported; `target` values are not used.
- Tests: 40 new unit tests, 100% line coverage of the new package, including an independent brute-force grid check of a three-ingredient optimum, hand-calculated two-ingredient case, input-order independence and forced solver failures. ruff, format and mypy strict clean.

**7B delivered:** quantities are whole grams and add up to the batch exactly (the batch must now be a whole number of grams). Rounding floors each quantity within its limits and gives the missing grams to the largest remainders (ties: lowest key). Every limit is then re-checked with exact arithmetic and no tolerance (inclusive limits). If rounding breaks a limit, the problem is solved again with each nutrient limit moved inward by the most rounding can shift it plus a small solver margin; the result then has `tightened_for_rounding = true` and may cost marginally more. If no valid whole-gram mix exists the status is `rounding_failed` (no mix is returned). Result adds `cost_per_50kg` and `cost_per_100kg` (exact, unrounded money; display rounding is for the UI). No API, database or UI changes.
- Tests: 94 optimiser unit tests (100% line coverage of the package; includes 40 seeded random problems checking whole grams, exact totals and every limit) and 169 unit tests overall (`test_session` needs libpq and was not run here). A separate sweep of 400 random problems gave only optimal (45 of them tightened) or infeasible, never `solver_error` or `rounding_failed`. ruff, format and mypy strict clean.
- Limitations: `target` values and ratio constraints are still unused; the strict check covers batch total, inclusion limits and nutrient limits only.

**7C delivered:** an optimal result now carries `nutrient_margins` (per limited nutrient: final value, limits, distance to each limit, and whether each limit is binding) and `ingredient_limits` (ingredients held at a minimum inclusion, maximum inclusion or available quantity). A limit is binding when the solver's own answer sits on it, so it is what stops the cost falling further; margins are exact distances on the final whole-gram mix and are never negative. When the tightened solve was used, binding is judged against the limits that solve was given. Not reported: ingredients that cannot be used, a lower limit of zero, an upper limit equal to the whole batch. Nothing is reported unless the result is optimal. No API, database or UI changes.
- Tests: 103 optimiser unit tests, 100% line coverage of the package. A sweep of 500 random problems (358 optimal) checked that every optimal mix has at least (ingredients - 1) active constraints counting binding nutrient limits and ingredients at bounds, as a linear programme's solution must; none failed. ruff, format and mypy strict (`mypy app tests`) clean.
- Limitations: no shadow prices (cost of tightening a limit by one unit); that belongs to the sensitivity work in Phase 8.

**7D delivered:** an `infeasible` result now carries `diagnosis` (`app/domain/optimisation/diagnosis.py`), worked out only after the solver has said no mix exists. It reports: (1) a batch check, exact: the minimum inclusions add up to more than the batch (`minimums_exceed_batch`) or the maximum inclusions and available quantities add up to less than it (`cannot_fill_batch`); (2) for every limited nutrient, the lowest and highest value any mix can reach with the ingredient limits alone, and whether the nutrient's minimum or maximum lies outside that range; (3) one conflict: a set of limits that cannot all be met together but that becomes possible when any one of them is dropped (a deletion filter over nutrient minimums and maximums, ingredient minimum inclusions, maximum inclusions and available quantities; ingredient limits are tried first, then nutrient limits in code order, so the result does not depend on input order); (4) for each limit in the conflict, the value it would have to move to for a mix to exist with every other limit unchanged (nutrient limits to 4 decimals, ingredient limits to the gram), or `None` when changing that limit alone is not enough. Each suggested value is checked by re-solving with it applied and is withheld if the check fails. `explanation` gives the same findings as plain sentences. If the solver gives an unexpected answer at any step, `diagnosis` is `None` and the message says the reason could not be worked out. No API, database or UI changes.
- Tests: 22 diagnosis unit tests (125 optimiser unit tests overall, 100% line coverage of the package), including hand-calculated cases (CP 12.7 reachable, soya cap 56.757 kg, CP minimum 13.625, ME minimum 3062.1621), the tie between a maximum inclusion and an available quantity, two independent conflicts, input-order independence, forced solver failures, and a seeded sweep of 300 random problems checking that the conflict is irreducible (infeasible with every other limit removed, feasible when any one of its limits is also removed) and that every suggested value removes the infeasibility when applied alone. A separate sweep of 4,000 random problems (2,407 infeasible, every one diagnosed) found no violations.
- Limitations: the conflict is one irreducible set, not every conflict; a problem can contain several, and then no single change is enough (reported). When a maximum inclusion and an available quantity are equal, neither alone can be relaxed to any effect, so no single-change value is offered for them. Suggested values are verified to the solver's feasibility tolerance (about one part in ten million) and on the continuous problem, the basis on which infeasibility was decided; a suggested limit can still need whole-gram tightening (7B) when it is then used. `rounding_failed` results are not diagnosed. Nutrient limits are named by code; display names and units belong to the API and screen (7E, 7F).

**7E delivered:** migration 0006 (`optimisation_runs`); `GET/POST /optimisations`, `GET /optimisations/{id}`, `POST /optimisations/{id}/save`. Every completed run is recorded with its inputs and result. Saving is refused if the data has changed since the run. An ingredient with no recorded maximum inclusion is not capped, and a warning says so. Deviations from the design: no feeding-stage field in the request (it comes from the specification), no run duration or separate diagnosis column. No UI yet (7F).

**7F delivered:** the Optimiser screen (`frontend/src/features/optimiser`), replacing the "Planned" placeholder at `/optimiser`. Inputs: batch size, a nutritional specification (optional), the user's own targets (override the specification for the same nutrient), and the ingredients to choose from, each with optional minimum %, maximum % and available kg (a blank box leaves the ingredient's recorded default; the defaults are shown beside the box, and an ingredient with no recorded maximum is shown as "none recorded"). "Add all available ingredients" skips those marked unavailable. The optimiser runs only when the user presses Run (every run is recorded by the server, so it does not recalculate while typing), and the button stays disabled, with the reason shown, until there is a batch size, an ingredient, and a specification or target. Results: for an optimal run, the whole-gram mix with inclusion % and cost, total, per kg, per 50 kg bag and per 100 kg, nutrient margins with binding limits marked, ingredient limits reached, warnings and the safety notice. For an infeasible run, nutrient names and units (the engine reports codes) with the batch problem, limits that cannot be reached, the conflicting limits, and the single change that would allow a mix (or that changing it alone is not enough). Missing data is listed item by item and nothing is assumed. Other statuses show the engine's message. An optimal run can be saved as a formulation under a name; saving is offered only for an optimal run not already saved, and the server's refusal (data changed since the run) is shown as it is. The ten most recent runs can be reopened for viewing. If the inputs are changed after a run, the screen says the result is for the earlier inputs. Amounts are shown from the server's exact strings. No backend, database or dependency changes. 14 new frontend tests.
- Limitations in 7F: a reopened run is shown but does not refill the input form; the supplier, currency, price date and transport options of the API are not exposed (the server defaults apply); runs cannot be deleted or compared (Phase 8).

**7G delivered:** hardening of the optimiser. No 500 responses were found in the API probe. Fixed: very large batches returned `solver_error`; the `rounding_failed` wording claimed that no whole-gram mix existed; a late run or save response could replace a run opened afterwards. No database, API shape or dependency changes. Details in TESTING.md.

**Phase 7 report**
- Implemented: least-cost linear programme with whole-gram quantities and exact re-check, costs per kg, 50 kg and 100 kg, binding constraints and margins, infeasibility diagnosis, recorded runs, saving an optimal run as a formulation, and the Optimiser screen.
- Database: migration 0006 (`optimisation_runs`). Endpoints: `GET/POST /optimisations`, `GET /optimisations/{id}`, `POST /optimisations/{id}/save`. New dependencies: numpy, scipy.
- Main files: `backend/app/domain/optimisation/`, `services/optimisation_service.py`, `api/v1/optimisations.py`, `schemas/optimisation.py`, `db/models/optimisation.py`, `frontend/src/features/optimiser/` and their tests.
- Tests: 529 backend (100% line coverage of `app/`, PostgreSQL 16) and 73 frontend pass; ruff, format, mypy strict, typecheck and build are clean.
- Known limitations: no ratio constraints (Ca:avP); `target` values are not used; no shadow prices; one conflict set is reported, not all; `rounding_failed` is not diagnosed and can occur on very small batches although a valid mix exists; the screen does not expose supplier, currency, price date or transport options; a reopened run does not refill the form; runs cannot be deleted or compared; no sign-in (Phase 10).
- Not verified: Docker (CI on GitHub passed after 7G, as reported by the owner); no results from real ingredient data or a reviewed breed specification.
- Before real use: enter sourced ingredient values and an approved specification, then check one optimised mix by hand or with a poultry nutritionist.
- Recommended next: Phase 8, formulation comparison and price management.

## Phase 8 — Price management and comparison: COMPLETE (awaiting owner review)
Stages: **8A** price history (done) · **8B** supplier comparison (done) · **8C** formulation comparison (API, done) · **8D** comparison screen (done) · **8E** sensitivity analysis (API, done) · **8F** sensitivity screen (done) · **8G** hardening and phase report (done).

**8A delivered:** the price panel on an ingredient labels each price Current, Upcoming or Past by date (before, a future price showed as Current and today's as Past), shows the change from the same supplier's previous price, shows quantity available, and lets a mistake be fixed in place (the API already allowed it; the screen did not). Deleting a supplier's newest price now reopens the one it had closed, so the supplier is not left without a current price. No database or dependency changes.
- Tests: 530 backend (100% line coverage of `app/`), 76 frontend; checked in headless Chromium at 360 px.
- Limitations: once an upcoming price exists, a new price must start after it (delete the upcoming one first); deleting a past price leaves a gap in the history; the percentage change compares the price only, not transport.

**8B delivered:** `GET /ingredients/{id}/price-comparison` and a "Compare suppliers" section under the supplier prices on the ingredient page. Prices in effect on the date, in one currency, are ranked on price (plus transport if chosen). Inactive suppliers, unavailable prices and, when a quantity is entered, prices whose minimum order or available quantity rule it out are listed with the reason and not ranked. Shows difference from the cheapest (per kg and %), transport share, total for a quantity, supplier phone, and whether transport changes the cheapest supplier. Rules in FORMULATION_METHODOLOGY.md section 4b. No database or dependency changes.
- Tests: 546 backend (100% line coverage of `app/`), 79 frontend.
- Limitations: one ingredient at a time (comparing a whole formulation's cost across suppliers is 8C); a price with no recorded available quantity is not ruled out when a quantity is entered (shown as a note); the screen shows amounts to 2 decimals; not checked in a real browser.

**8C delivered:** `POST /comparisons` compares 2 to 6 saved formulations (an optimised run is compared once it has been saved as one). Ranked on cost per kg among formulations that meet their constraints and have a complete cost; the others are listed with the reason and never ranked. Shows cost per kg, 50 kg and 100 kg, difference from the cheapest, ingredient inclusion and nutrient values side by side, and notes where specifications, stages, price dates, transport basis, currencies or batch sizes differ. Rules in FORMULATION_METHODOLOGY.md section 4c. No database or dependency changes; no screen yet (8D).
- Tests: 561 backend (100% line coverage of `app/`), 79 frontend.
- Limitations: compares saved figures only, so it does not re-price a formulation or try other prices, specifications or batch sizes (that is sensitivity analysis, 8E); unsaved optimisation runs cannot be compared; at most 6 formulations; no currency conversion.

**8D delivered:** the Compare screen (`/compare`, in the menu). Tick 2 to 6 saved formulations and press Compare. Shows cost per kg, 50 kg and 100 kg, rank and difference from the cheapest, the reason beside any formulation that is not ranked, the server's notes (different specifications, stages, price dates, transport, currencies or batch sizes), then ingredient inclusion % and nutrient values with their status side by side. The result is cleared as soon as the choice changes, and a late answer for an earlier choice is ignored. All figures come from the server. No backend, database or dependency changes.
- Tests: 561 backend, 83 frontend (4 new).
- Limitations: formulations only (an optimiser result must be saved first); the tables scroll sideways on a phone; amounts are shown to 2 decimals; not checked in a real browser.

**8E delivered:** `POST /sensitivity-analyses`. The base problem (a full optimiser request, or the id of an earlier run) is solved again by the ordinary optimiser once for the base and once per scenario (1 to 20). A scenario changes one or more of: prices (`price_changes`, percent), ingredients made unavailable, candidate ingredients added, whether prices include transport, the transport cost (`transport_change_pct`), and nutrient limits (`target_changes`, which replace both limits of a nutrient). This answers the plan's four questions: a soybean meal price rise, fish meal becoming unavailable, whether another protein source lowers cost, and how transport cost affects the price. Each scenario returns its full result, its changes as plain sentences, warnings that apply only to it and, when both it and the base are optimal, a comparison: change in cost per kg (and %), per 50 kg and per 100 kg, and per ingredient the quantity and inclusion in each mix with a status (`entered`, `left`, `changed`, `unchanged`). A scenario with no valid formulation (infeasible, missing data and so on) is shown with its diagnosis and the reason it was not compared. Nothing is recorded. Rules in FORMULATION_METHODOLOGY.md section 4d. No database or dependency changes. `optimisation_service._prepare` became the public `prepare` and now also returns transport cost per kg; behaviour is unchanged.
- Tests: 601 backend (100% line coverage of `app/`), 83 frontend. 13 unit tests (hand-calculated price rise, entering and leaving ingredients, unused ingredient, refusal cases) and 27 API tests (every scenario type with hand-calculated costs, base from a saved run, warning when stored data changed since that run, validation, nothing recorded).
- Limitations: no screen yet (8F). A price change keeps the supplier chosen for the base prices; it does not switch suppliers. Each scenario is a single re-solve: there is no automatic price sweep, break-even price or shadow price (use a `target_changes` scenario to see what moving one limit costs). Whole-gram rounding can move a cost by a few thousandths even when a change should have no effect. A limit cannot be removed by a scenario, only replaced. Scenarios cannot change the batch size, and currencies are not converted.
- Not verified: Docker and CI on GitHub; not exercised in a browser (API only).

**8F delivered:** the Sensitivity screen (`/sensitivity`, in the menu as "What if"). Choose an earlier optimiser run as the base (the optimiser result also links here with the run already chosen), then build 1 to 20 scenarios. Each scenario can change prices (percent, per ingredient), make ingredients unavailable, add ingredients that were not in the run (with optional limits), include or leave out transport, change transport cost (percent) and replace the limits of a nutrient. This covers the plan's four questions. The result shows the base mix, then per scenario the changes in plain sentences, its warnings, the cost change per kg (and %), per 50 kg bag, per 100 kg and for the batch (as "more", "less" or "no change"), and a table of ingredients whose quantity changed. A scenario with no valid formulation shows the reason it was not compared and the diagnosis. The server's warnings, notes and notice are shown. The form refuses, with the reason, an unnamed or duplicate scenario, a scenario that changes nothing, a percentage outside -100 to 1000, non-numeric limits, and a transport cost change with transport left out; the server still checks everything. After any edit the result is marked out of date. Frontend only: no API, database or dependency changes.
- Tests: 601 backend (unchanged), 94 frontend (11 new: request body, validation messages, added ingredients, cost more/less/no change, ingredient table, non-compared scenario, out-of-date notice, server refusal, run from the address, base run with no mix). Typecheck and build are clean.
- Limitations: the base must be an earlier run (a new problem cannot be typed in here); the screen does not show whether the base run included transport until the analysis has run; no automatic price sweep, break-even price or shadow price; amounts are shown to 2 or 3 decimals; the tables scroll sideways on a phone; not checked in a real browser.
- Not verified: Docker and CI on GitHub; not exercised in a browser.

**8G delivered:** hardening of Phase 8, with the same method as 5E and 7G: about 80 awkward inputs were tried against `/sensitivity-analyses`, `/comparisons` and `/ingredients/{id}/price-comparison` (oversized, zero and negative ids, duplicates, `NaN` and `Infinity`, exponent notation, `true` and `false` as numbers, blank and over-long names, unknown nutrient codes, minimum above maximum, 21 scenarios, malformed JSON, an array body, extra fields), then every route of the API was called with an id above the database limit.
- **Fixed, found by the id sweep:** 28 routes (ingredients, nutrient values, prices, suppliers, data sources, and the ingredient list's `category_id` filter) took a plain integer id, so an id of 2147483648 or more reached the database and came back as a 500. They now use the bounded id type already used elsewhere, so the answer is 422 like every other oversized id. (The earlier hardening stages covered paging and the newer routes only.)
- **Fixed in sensitivity analysis:** `true` or `false` as a percentage was accepted as +1% or +0% (now 422, naming the field); a price change on an ingredient with no recorded price was reported as "Price of X changed by +20%" although nothing changed, and is now reported as not applied (the price stays missing, as the rules say).
- **Fixed on the screen:** a run named in the address but older than the 50 listed showed a blank base run (it now shows as chosen); changing the base run kept ingredient picks that belonged to the old run (they are now cleared; names, transport and limits are kept); result lists no longer rely on text as a list key.
- Each backend fix was reverted once to confirm its new test fails without it (5 tests do). New tests: 6 backend, 2 frontend.
- Checked and found sound: all other probes gave 200 or a 4xx that names the field, including 20 scenarios at +1000% and -99.99%, a transport cost that would make a price negative, and a scenario list with names that differ only in case.
- Not changed, noted: a scenario that adds an ingredient with no recorded maximum repeats the base ingredients' names in its "no maximum inclusion" warning (accurate, but longer than needed); some cost changes in the API arrive as `0E-7` rather than `0` (a valid decimal string, shown correctly by the screen).

**Phase 8 report**
- Implemented: price history with Current/Upcoming/Past labels and in-place correction (8A); supplier comparison per ingredient, with transport and minimum quantity (8B); comparison of 2 to 6 saved formulations, ranked only among those that meet their constraints (8C, 8D); sensitivity analysis of an optimiser run, with scenarios for price changes, ingredients unavailable or added, transport and nutrient limits (8E, 8F); hardening (8G).
- Database: no migration after 0006 in Phase 8. Endpoints added: `GET /ingredients/{id}/price-comparison`, `POST /comparisons`, `POST /sensitivity-analyses`. No new dependencies.
- Main files: `backend/app/domain/pricing/`, `domain/comparison/`, `domain/sensitivity/`, `services/price_comparison_service.py`, `comparison_service.py`, `sensitivity_service.py`, `api/v1/comparisons.py`, `sensitivity.py`, `frontend/src/features/compare/`, `features/sensitivity/` and their tests.
- Tests: 607 backend (100% line coverage of `app/`, PostgreSQL 16, run in this environment) and 96 frontend pass; ruff, format, mypy strict, typecheck and build are clean.
- Known limitations: comparison covers saved formulations only; sensitivity starts from an earlier run and re-solves once per scenario (no price sweep, break-even or shadow price); a price change keeps the supplier chosen for the base; no currency conversion; tables scroll sideways on a phone; amounts are shown to 2 or 3 decimals; whole-gram rounding can move a cost by a few thousandths.
- Not verified: Docker; GitHub CI after 8D to 8G; none of the Phase 8 screens has been checked in a real browser; no result has been checked against real ingredient data.
- Before real use: as for Phase 7. Prices and nutrient values must be entered and sourced before any comparison or sensitivity result means anything.
- Recommended next: Phase 9, reports and exports (PDF, CSV, Excel).

## Phase 9 — Reports and exports: IN PROGRESS
Stages: **9A** report content (API, done) · **9B** PDF renderer (done) · **9C** PDF endpoint (done) · **9D** formulation CSV and Excel export · **9E** optimiser run, comparison and sensitivity exports · **9F** download buttons on the screens · **9G** hardening and phase report.

**9A delivered:** `GET /formulations/{id}/report`, the content of a formulation report as JSON, built from the saved record and nothing else. It has the formulation name, date built, stage, batch size, ingredients with quantity, inclusion % and price, nutrient composition against the limits it was checked with (with units and status labels), the adequacy status in plain words (which unmet limits, which missing data), total cost and cost per kg, per 50 kg and per 100 kg, the specification (source, year, breed, status), each ingredient's nutrient values with their data source and verification status, and notes about anything that weakens the report. Rules in FORMULATION_METHODOLOGY.md section 4e. No database or dependency changes. `calculation_service._load_selected_values` became the public `load_selected_values` (used by the report and the Pearson service); behaviour is unchanged.
- Files: `backend/app/domain/report/`, `schemas/report.py`, `services/report_service.py`, `api/v1/formulations.py` (one route), `tests/unit/test_report_engine.py`, `tests/integration/test_formulation_report_api.py`.
- Tests: 661 backend (100% line coverage of `app/`, PostgreSQL 16, run in this environment); ruff, format and mypy strict clean. Frontend not touched.
- Limitations: the report is JSON only (the PDF is 9B and 9C); no per-ingredient cost line; a saved formulation does not record its species, so poultry is assumed when listing sources; a value deleted after saving is not detected; the specification's target values are not shown (only the minimum and maximum the formulation was checked against are saved); an optimiser run must be saved as a formulation before it has a report (9E).
- Not verified: Docker and GitHub CI; no result has been checked against real ingredient data.

**9B delivered:** `render_pdf(report_document) -> bytes` in `backend/app/services/report_pdf.py`. An A4 PDF with the report date, formulation name, 'Page x of y' and a professional-review reminder on every page, then: facts and specification line, nutritional adequacy (limits not met, missing data), notes and limitations, ingredients with quantity, inclusion %, price and supplier, nutritional composition against the limits (with units, status and the weakest data basis, and the ingredients with no value), cost per batch, kg, 50 kg and 100 kg, specification details, data sources and each ingredient's nutrient values with source, verification and 'changed after saving', and the safety notice. Rules in FORMULATION_METHODOLOGY.md section 4e item 9. It reads no database and is not yet reachable from the API (9C).
- Dependencies: `reportlab==5.0.1` added to `requirements.txt` (the Dockerfile installs it from there); `pypdf==6.17.0` added to `requirements-dev.txt` for tests. mypy treats `reportlab` as untyped.
- Files: `backend/app/services/report_pdf.py`, `tests/report_docs.py`, `tests/unit/test_report_pdf.py`, `tests/integration/test_report_pdf_content.py`.
- Tests: 696 backend (100% line coverage of `app/`, PostgreSQL 16, run in this environment); ruff, format and mypy strict clean. Frontend not touched. Two pages of a sample report were rendered to images and checked by eye; a layout problem found that way (a wrapped column header) was fixed.
- Limitations: characters outside the bundled font print as ?; no logo or charts; no per-ingredient cost line; text extraction was tested, but not how the PDF looks in every viewer; very long tables continue across pages with the header repeated but rows are not kept together.
- Not verified: Docker image build with ReportLab, GitHub CI, a phone PDF viewer.

**9C delivered:** `GET /formulations/{id}/report.pdf` in `api/v1/formulations.py`: builds the 9A report and returns `render_pdf` of it as a download (`feedform-report-{id}.pdf`, `no-store`). Stateless: no table, no migration, no stored copy. Deviation from the API plan: no `POST .../reports`, no report list or `/reports/{rid}/download`, because the same saved record always gives the same figures.
- Files: `backend/app/api/v1/formulations.py`, `tests/integration/test_formulation_report_pdf_api.py`.
- Limitations: the filename is the id, not the formulation name; no screen button yet (9F).
