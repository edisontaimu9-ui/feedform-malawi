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

## Phase 9 — Reports and exports: COMPLETE (awaiting owner review)
Stages: **9A** report content (API, done) · **9B** PDF renderer (done) · **9C** PDF endpoint (done) · **9D** formulation CSV and Excel export (done) · **9E** optimiser run, comparison and sensitivity exports (done) · **9F** download buttons on the screens (done) · **9G** hardening and phase report (done).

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

**9D delivered:** `GET /formulations/{id}/export?format=csv|xlsx` in `api/v1/formulations.py`, and `backend/app/services/report_export.py`. The 9A report document is turned into a list of tables (Summary, Ingredients, Nutrients, Cost, Specification, Data sources, Ingredient values, Notes) and the same tables are written as one sectioned CSV or as a workbook with one sheet for each. It reads no database and calculates nothing, so the files carry the stored figures of the report. A missing value is an empty cell, never zero. Text is never run as a formula: the CSV gets a leading apostrophe on text that starts with `=`, `+`, `-` or `@` (as the ingredient export does) and the workbook stores every text cell as text. The same report gives the same bytes. Rules in FORMULATION_METHODOLOGY.md section 4e item 10.
- Dependencies: `openpyxl==3.1.5` added to `requirements.txt`; mypy treats `openpyxl` as untyped (`pyproject.toml`). No migration.
- Files: `backend/app/services/report_export.py`, `backend/app/api/v1/formulations.py` (one route), `tests/unit/test_report_export.py`, `tests/integration/test_formulation_export_api.py`.
- Tests: 776 backend (100% line coverage of `app/`, PostgreSQL 16, run in this environment); ruff, format and mypy strict clean. Frontend not touched. Three behaviours (empty cell written as zero, the workbook formula guard, the CSV apostrophe guard) were broken on purpose once to confirm that tests fail.
- Found while testing: `openpyxl` stamps the time of saving into every workbook, so two exports of the same report differed. The workbook is written through `ExcelWriter` instead of `Workbook.save`, with fixed dates and zip timestamps.
- Limitations: the CSV is written as UTF-8 without a byte order mark (as the ingredient export is), so Excel on Windows may show accented letters wrongly when a CSV is double-clicked; open the `.xlsx` or import the CSV as UTF-8. A CSV with sections is for people and spreadsheets, not a flat table for import. Text longer than 32,767 characters in one cell is cut in the workbook, and characters that XML cannot hold are shown as `?`. The filename is the id, not the formulation name. The optimiser run, comparison and sensitivity exports are 9E; no screen button yet (9F).
- Not verified: Docker image build with openpyxl, GitHub CI, how the workbook looks in Excel, LibreOffice or a phone app (it was read back with openpyxl only).

**9E delivered:** three exports in the same two formats as 9D: `GET /optimisations/{id}/export?format=csv|xlsx` (a recorded run), `POST /comparisons/export?format=csv|xlsx` and `POST /sensitivity-analyses/export?format=csv|xlsx` (same bodies as the endpoints they export). Each turns the finished result of its service into tables (`backend/app/services/analysis_export.py`) and writes them through the 9D writers, which were split out of `report_export.py` as `write_csv` and `write_xlsx` (the 9D files are byte-for-byte unchanged). They read no database of their own and calculate nothing, so the files carry the figures of the result. A missing value is an empty cell, never zero; text is never run as a formula; the same result gives the same bytes. Nothing is recorded, so there is no migration. Rules in FORMULATION_METHODOLOGY.md section 4e item 11.
- Files: `backend/app/services/analysis_export.py`, `backend/app/api/downloads.py` (the shared download response), one route each in `api/v1/optimisations.py`, `comparisons.py` and `sensitivity.py`, `report_export.py` (writers split out), `tests/integration/test_analysis_export_api.py`.
- Tests: 797 backend (21 new; 100% line coverage of `app/`, PostgreSQL 16, run in this environment); ruff, format and mypy strict clean. Frontend not touched. Three behaviours (empty cell written as zero, a wrong cost change, an unranked formulation given a rank) were broken on purpose once to confirm that tests fail.
- Limitations: no screen button yet (9F); filenames are the run id, or fixed (`feedform-comparison`, `feedform-sensitivity`), not the formulation names; the sensitivity export solves the analysis again, so it can differ from a screen shown earlier if prices or values changed in between, and it is as slow as the analysis (up to 21 solves); a scenario that has no mix shows its status and reason but not its own diagnosis; a comparison or sensitivity workbook carries the fixed date 1980-01-01 because nothing is recorded; a comparison with 6 formulations is wide (3 columns per formulation in Ingredients, 4 in Nutrients); an exported run is not a report, so a run still has to be saved as a formulation to get the PDF report. The CSV has the same Excel-on-Windows accented-letter limitation as 9D (UTF-8 without a byte order mark).
- Not verified: Docker image build, GitHub CI, how the workbooks look in Excel, LibreOffice or a phone app (read back with openpyxl only); no result has been checked against real ingredient data.

**9F delivered:** download buttons on four screens, all through one component (`DownloadButtons`) and one fetch function (`requestFile` in `api/client.ts`, which keeps the file name the server gave and turns a refusal into the usual error message).
- Formulation screen: a Report card with Download PDF, CSV and Excel once a saved formulation is open or has just been saved. It is built from the saved version, and the card says to save edits first.
- Optimiser screen: Download CSV and Excel for the run on screen, whatever its result (a run with no mix gets its diagnosis).
- Compare screen: Download CSV and Excel for the formulations that were compared (the ids come from the result on screen, not from the ticks, which clear the result when they change).
- What-if screen: Download CSV and Excel for the analysis on screen. It sends the request that produced that analysis, so it still downloads the analysis shown after the inputs are edited; the card says the file is solved again on the data stored now.
While a file is being prepared the buttons are disabled and one says "Preparing…"; when it is saved the screen says "Downloaded {file name}."; a failure shows the server's message and saves nothing. No backend, database or dependency changes.
- Files: `frontend/src/components/DownloadButtons.tsx`, `src/utils/download.ts`, `src/api/client.ts` (`requestFile`, `filenameFrom`), `src/api/endpoints.ts` (five export calls), one block each in `FormulationPage.tsx`, `OptimiserPage.tsx`, `ComparePage.tsx`, `SensitivityPage.tsx`, and `tests/downloads.test.tsx`.
- Tests: 116 frontend (20 new), 797 backend (unchanged); typecheck and production build clean. Three behaviours (file never saved, wrong format sent, export of the edited form instead of the analysis shown) were broken on purpose once to confirm that tests fail.
- Limitations: the saving step (browser download) is replaced by a stub in tests, so what a phone browser does with the file is not tested; the formulation report cannot be downloaded for a mix that has not been saved, and an optimiser run must be saved before it has a report (its own CSV and Excel export is available); no PDF for a run, comparison or analysis; the What-if download repeats the whole analysis on the server (up to 21 solves) and can be slow; there is no button on the saved list or on the ingredient screens beyond the existing ingredient export.
- Not verified: not exercised in a real browser (headless or phone), so the file save, layout of the new cards and the dark theme are unchecked; Docker; GitHub CI.

**9G delivered:** hardening of Phase 9, with the same method as 5E, 7G and 8G. About 260 awkward requests were sent to the report, PDF, export and download routes: ids that are zero, negative, above the database limit, text, decimal or in exponent form; missing, capitalised, empty, repeated and unknown `format`; every wrong HTTP method; comparison bodies with 0, 1, 7 or repeated ids, strings, booleans, `null`, an array, extra fields, malformed JSON, the wrong content type and no body; 0 to 21 scenarios with `NaN`, `true`, unknown ingredients and unknown nutrient codes; names that start with `=`, `+`, `-`, `@` or a tab, with line breaks, commas and quotes, emoji, right-to-left text, control characters and 150 characters. Then 60-ingredient formulations (six of them compared) and every text field at its longest length were run through all the downloads. No request got a 500 from a bad input. The scale runs and the longest-text runs found these:
- **Fixed, PDF crash (500):** the nutrient table prints "No value for: ..." under a nutrient with the names of the ingredients that have no value. With about 60 long names the cell was taller than a page and ReportLab raised an error, so the report PDF of a large formulation could not be downloaded. The list is now cut to about 400 characters (each name to 60) followed by "and N more (listed in full in the CSV and Excel export)", which does list them all.
- **Fixed, PDF crash (500):** a data source with every text field at its longest (about 2,900 characters of details) made a row taller than a page. Each detail is now clipped (120 characters, the web address 200); the CSV and Excel export carry the full text and address.
- **Fixed, 500 on saving (found while probing, from Phase 5):** a formulation saved with a specification is stored with the label "name (version v)". A 150-character name and a 40-character version make 201 characters, the column holds 200, and the save came back as a database error. A long name is now cut with an ellipsis and the version is always kept whole.
- **Fixed, negative zero:** a figure that is a negative zero was written as `-0` in the CSV and the workbook. A zero is now always `0`.
- **Fixed on the screens:** the "Downloaded ..." message and a download error stayed on screen when a new run, comparison, analysis or formulation replaced the result they belonged to. Each download row is now tied to its result.
- Each fix was reverted once to confirm that its test fails (R1 to R4 on the backend, and each of the four download rows on the frontend). New tests: 13 backend, 4 frontend.
- Checked and found sound: the speed of the exports (60-ingredient PDF about half a second, a 20-scenario what-if export under a second, six large formulations compared in under a tenth of a second), names that start with `=` stored as text in the workbook and with an apostrophe guard in the CSV, control characters in names, the same file bytes for the same result, and refusals that name the field.
- Not changed, noted: `format=csv&format=xlsx` is accepted and the last value wins; control characters in a name are kept in the CSV as typed (they are replaced in the workbook); a name that differs only by leading white space is a duplicate (409), as designed.

**Phase 9 report**
- Implemented: report content as JSON (9A); PDF report with text extraction tested (9B, 9C); formulation CSV and Excel export (9D); CSV and Excel export of an optimiser run, a comparison and a sensitivity analysis (9E); download buttons on the formulation, optimiser, compare and what-if screens (9F); hardening (9G).
- Database: no migration in Phase 9. Endpoints added: `GET /formulations/{id}/report`, `GET /formulations/{id}/report.pdf`, `GET /formulations/{id}/export`, `GET /optimisations/{id}/export`, `POST /comparisons/export`, `POST /sensitivity-analyses/export`. New dependencies: `reportlab` and `openpyxl` (runtime), `pypdf` (tests only).
- Main files: `backend/app/domain/report/`, `schemas/report.py`, `services/report_service.py`, `report_pdf.py`, `report_export.py`, `analysis_export.py`, `api/downloads.py`, `api/v1/formulations.py`, `optimisations.py`, `comparisons.py`, `sensitivity.py`, `frontend/src/components/DownloadButtons.tsx`, `api/client.ts` (`requestFile`) and their tests.
- Tests: 810 backend (100% line coverage of `app/`, PostgreSQL 16, run in this environment) and 120 frontend pass; ruff, format, mypy strict, typecheck and build are clean.
- Known limitations: no PDF for a run, comparison or analysis (CSV and Excel only); a report is built from the saved formulation, so a mix must be saved first; characters outside the bundled font print as `?` in the PDF; the PDF shortens very long lists and details (the CSV and Excel export do not); the what-if export solves the analysis again and so can differ from an older screen if prices changed; comparison and sensitivity workbooks carry a fixed date because nothing is recorded; the CSV has no byte order mark, so Excel on Windows may mis-read accented letters when double-clicked; the tables scroll sideways on a phone.
- Not verified: Docker; GitHub CI after 9B to 9G; the look of the PDF, the workbooks and the new download cards in a real viewer, browser or phone (text extraction and openpyxl read-back only); no report has been checked against real ingredient data or a reviewed breed specification.
- Before real use: as for Phases 7 and 8. A report only restates what was entered, so prices, nutrient values and the specification must be entered, sourced and reviewed first; the PDF carries the safety notice and is not a substitute for professional review.
- Recommended next: Phase 10, quality assurance, security, performance and deployment documentation (AGENT.md section 6).

## Phase 10 — Quality assurance and deployment: DELIVERED (awaiting owner review)

Steps: 10A baseline · 10B security review · **10B2 login and roles (a to f, added after 10B at the owner's request)** · 10C mathematical validation · 10D database and integration · 10E browser and responsive tests · 10F performance · 10G deployment documentation · 10H phase report.

**10A delivered (baseline, no code changes):** the whole project was cloned fresh, installed and run from nothing in a clean container (Python 3.12.3, Node 22, PostgreSQL 16.13 from apt) to learn what is really true before changing anything.
- Backend: 810 passed, 1 warning, about 53 s; 100% line coverage of `app/` (5,324 statements); `ruff check`, `ruff format --check` (134 files), `mypy app tests` (133 files, strict) clean; `pip-audit` on `requirements.txt`: no known vulnerabilities.
- Frontend: `npm ci`, typecheck, 120 tests in 14 files, production build (about 383 kB JS, 114 kB gzip) all pass; `npm audit`: 0 vulnerabilities.
- The numbers match the Phase 9 report, so nothing has drifted since it was written.
- Findings (nothing broken; to handle in the step named):
  - Docker is not available here, so the images and `docker-compose.yml` are still unbuilt (10G).
  - The GitHub Actions workflow could not be run here. Read against what was run: its backend commands (`ruff`, `ruff format --check`, `mypy app tests`, `pytest --cov=app`) and frontend commands (`npm ci`, typecheck, test, build) are the ones that pass here (10G).
  - Test warning: Starlette says that using `httpx` with its test client is deprecated and suggests `httpx2`. Harmless today; would break the tests if a later Starlette removes it (10G, decide whether to change).
  - The status lines at the top of `docs/API.md`, `ARCHITECTURE.md`, `DATABASE.md`, `TESTING.md` and `FORMULATION_METHODOLOGY.md` still describe Phases 0 to 3 and say later work is design only. They are out of date (10G).
  - `README.md` said Phase 9 was in progress; corrected in this step.
- Not verified: Docker, the CI runner, a real browser (10E and 10G).
- Environment note: tests need `TEST_DATABASE_URL` to name a database ending in `_test`; here `feedform_test` on a local PostgreSQL 16.

**10B delivered (security review):** the code was read for security and a production-mode copy was probed with 20 awkward requests. Details and the remaining items are in `docs/SECURITY.md`.
- Found and fixed:
  - **No request-size limit.** A 5 MB and a 50 MB body were read and parsed in full (memory risk); the CSV import checked its 1 MB limit only after reading the body. New `BodyLimitMiddleware` (`app/core/security.py`): 413 in the error envelope, for a declared length and for chunked bodies, limit `MAX_REQUEST_BYTES` (default 1,500,000).
  - **`X-Request-ID` copied unchecked** (10 KB tested) into response headers and error bodies. Now 1 to 64 plain characters or replaced.
  - **No security headers** and a `server: uvicorn` banner. Added `SecurityHeadersMiddleware`, `--no-server-header`, and nginx headers plus a Content-Security-Policy; nginx limit 2 MB with a JSON 413.
  - **`%` and `_` acted as wildcards** in the ingredient, supplier, data-source and specification searches (`app/services/search.py`). Not an injection (parameters were already bound).
  - **Compose published ports on `0.0.0.0` by default.** Now `127.0.0.1` (`.env.example` too). The live server already used loopback.
- Checked and sound: docs off in production, CORS allow-list, SQL-like and path-traversal input, no secrets in the tree or history, no raw-HTML sinks in the frontend, errors without tracebacks, `.gitignore`.
- Decision needed: no application login or roles (the deployed copy relies on Caddy basic auth); see SECURITY.md open item 1.
- Files: `backend/app/core/security.py`, `core/config.py` (`max_request_bytes`), `main.py`, `services/search.py`, the four search services (`ingredient_service.py`, `supplier_service.py`, `data_source_service.py`, `specification_service.py`), `backend/Dockerfile`, `frontend/nginx.conf`, `docker-compose.yml`, `.env.example`, `docs/SECURITY.md`, `tests/integration/test_security_10b.py`.
- Tests: 45 new, 855 backend in all with 100% line coverage of `app/`, 120 frontend unchanged (request ids, headers on success, 404, 405, 422 and CORS preflight, size limit declared, chunked, at the limit, import limits, nothing stored after a refusal, literal search in four lists). Each of the four fixes was removed once to confirm its tests fail (4, 7, 1 and 8 failures).
- Verified with real nginx 1.24 (installed here, not Docker) in front of the real API and the production frontend build: `nginx -t`, static headers, deep-link fallback, API headers, 1.8 MB body answered by the API, 2.5 MB body answered by nginx in JSON, 50 MB chunked body refused by the API.
- Database: none. Endpoints: none added. New setting: `MAX_REQUEST_BYTES`.
- Limitations: the Content-Security-Policy was not exercised in a browser (10E); the Docker images were not built; no load or rate-limit testing (10F).

## Phase 10 — 10B2: login and roles (added at the owner's request after 10B)
Steps: **10B2a** design and database (done) · **10B2b** login core (done) (password hashing, sessions, login, logout, change password, throttling, first-admin command) · **10B2c** role checks on every route, client header, audit of changes, route-coverage test (done) · **10B2d** user administration and audit API (done) · **10B2e** frontend (sign-in, role-aware screens, users and audit pages) (done) · **10B2f** deployment settings, rollout steps and close (done; the rollout itself is the owner's). 10C (mathematical validation) follows.

**10B2a delivered (design and database, no behaviour change):** the choices (cookie session, CSRF header, built-in scrypt, 5-failure lockout, session lifetimes, roles and what each may do, no default account, audit trail) are written in `docs/AUTHENTICATION.md`. Migration 0007 adds `users`, `user_sessions` and `audit_events` (columns in DATABASE.md 2e); models in `backend/app/db/models/auth.py`. No user is created and no endpoint changed, so the application behaves exactly as before.
- Files: `backend/app/db/models/auth.py`, `models/__init__.py`, `alembic/versions/0007_users_sessions_audit.py`, `tests/integration/test_auth_schema.py`, `test_system_endpoints.py` (expected revision 0007), `docs/AUTHENTICATION.md`, `DATABASE.md`, `API.md`, `SECURITY.md`, `README.md`.
- Tests: 37 new (892 backend in all, 100% line coverage of `app/`; frontend 120 unchanged), in SQL: every role accepted and unknown or wrongly-cased ones refused; username length, lower case and uniqueness; display-name length; negative failed-login count; missing hash or role; sessions hold a hash and no token column; token hash must be 64 lower-case hex (7 bad forms); hash unique; expiry after creation; session needs a user; deleting a user deletes their sessions; audit events survive their user with the name kept; indexes. The existing model-versus-migration check and the downgrade/upgrade roundtrip pass with 0007. Four constraints were removed from the migration one at a time and each time tests failed (6, 6, 1 and 1).
- Limitations: nothing is enforced yet; the password-hash format and the lists of common passwords are defined in 10B2b.

**10B2b delivered (login core; the rest of the API is still open, so the application behaves as before apart from the new `/auth` endpoints):** password hashing and rules, sessions, login, logout, who-am-I, change password, throttling, the audit events for them, and `python -m app.cli create-admin`. The decisions are in `docs/AUTHENTICATION.md` ("What 10B2b built").
- Files: `backend/app/core/passwords.py`, `core/config.py` (`SESSION_COOKIE_SECURE`, `CLIENT_IP_HEADER`), `core/errors.py` (401, 403, 423, 429 and response headers), `services/auth_service.py`, `services/audit_service.py`, `schemas/auth.py`, `api/deps.py` (current person, client address), `api/v1/auth.py`, `api/v1/router.py`, `app/cli.py`; tests `unit/test_passwords.py`, `unit/test_config.py`, `integration/test_login_10b2b.py`, `integration/test_cli_10b2b.py`, `tests/auth_helpers.py`, `tests/conftest.py`; docs `AUTHENTICATION.md`, `API.md`, `TESTING.md`, `SECURITY.md`, `README.md`.
- Tests: 114 new (1,006 backend in all, 100% line coverage of `app/`; frontend 120 unchanged). Details in `docs/TESTING.md`.
- Found by the tests: a user name containing a NUL character made PostgreSQL refuse the query and the login answered 500; a name that is not a well-formed username is now an unknown name without a database lookup.
- Database: none (uses the 0007 tables). Dependencies: none added.
- Limitations: no route checks the role yet and a person with `must_change_password` is not yet held to changing it (10B2c); no CSRF header yet (SameSite=Strict covers browsers meanwhile); the cookie settings for a separate dev server on another origin (CORS credentials) are not done; `docker-compose.yml` does not pass `SESSION_COOKIE_SECURE` or `CLIENT_IP_HEADER` through (10B2f); the first administrator command was run against a local PostgreSQL, not inside the Docker image (Docker is not available here).

**10B2c delivered (role checks on every route; the web screens do not sign in yet, so nothing is deployed):** every API route except `GET /health`, `GET /health/ready`, `GET /meta/version` and `POST /auth/login` needs a signed-in person, and most need a role; every request that changes data must send `X-FeedForm-Client: 1`; a person with a temporary password can only change it, see who they are and sign out; each successful change to data writes one `data_changed` event. The decisions are in `docs/AUTHENTICATION.md` ("What 10B2c built").
- Files: `backend/app/api/access.py` (new), the twelve router files in `app/api/v1/` (one `dependencies=[...]` per route), `app/main.py` (client-header dependency on the whole API, CORS header and credentials, audit after the response), `core/config.py` (`*` refused as a CORS origin), `core/errors.py` (`PASSWORD_CHANGE_REQUIRED`, `CLIENT_HEADER_MISSING`), `db/session.py` (`open_session`), `services/audit_service.py` (`data_changed`); tests `integration/test_access_10b2c.py` (new), `tests/conftest.py`, `tests/auth_helpers.py`, `integration/test_login_10b2b.py`; docs `AUTHENTICATION.md`, `API.md`, `SECURITY.md`, `TESTING.md`, `README.md`.
- Tests: 121 new (1,127 backend in all, 100% line coverage of `app/`; frontend 120 unchanged). Six rules were broken in turn to confirm that tests fail.
- Decisions made on the way: `GET /settings` for all roles and `PATCH /settings` for administrators; viewers may use the calculators that store nothing; the client header is also required on sign-in and sign-out and is checked first (403, not 401).
- Database: none. Dependencies: none added. Settings: none added.
- Limitations: the audit event is committed just after the change in its own transaction (a crash between the two could lose one; a failed write is logged, not shown); the existing web screens do not send the header or sign in until 10B2e, so the web app cannot be used against this build; `docker-compose.yml` still does not pass `SESSION_COOKIE_SECURE` or `CLIENT_IP_HEADER` (10B2f); the Docker images were not built here.

**10B2d delivered (user administration and audit API; the web screens still do not sign in, so nothing is deployed):** an administrator can list, create, change, deactivate, reset the password of and unlock accounts, list and end a person's sign-ins, and read the audit trail, all through the API. The decisions are in `docs/AUTHENTICATION.md` ("What 10B2d built").
- Files: `backend/app/api/v1/users.py` and `api/v1/audit_events.py` (new), `api/v1/router.py`, `schemas/user.py` (new), `services/user_service.py` (new), `services/auth_service.py` (display-name cleaning shared, `create_user` docstring), `services/audit_service.py` (four event names); tests `integration/test_users_10b2d.py` (new), `integration/test_access_10b2c.py` (nine route rows); docs `AUTHENTICATION.md`, `API.md`, `SECURITY.md`, `TESTING.md`, `README.md`.
- Tests: 66 new (1,193 backend in all, 100% line coverage of `app/`; frontend 120 unchanged). Three rules were broken in turn to confirm that tests fail.
- Decisions made on the way: a new account always has a temporary password chosen by the administrator (no generated passwords, none returned); an administrator cannot reset their own password through the administrator route; the last-administrator refusal is a 409 and is checked under a lock; audit dates are whole UTC days, both ends included; accounts are deactivated, not deleted, so the audit history keeps its names.
- Database: none (uses the 0007 tables). Dependencies: none added. Settings: none added.
- Limitations: the screens do not exist yet (10B2e); the web app cannot be used against this build; the race between two simultaneous administrator changes is guarded by a row lock that the single-connection test setup cannot exercise; `docker-compose.yml` still does not pass `SESSION_COOKIE_SECURE` or `CLIENT_IP_HEADER` (10B2f); the Docker images were not built here.

**10B2e delivered (sign-in, role-aware screens, Users and Audit trail pages; the web app now works against the login build, but nothing is deployed until 10B2f):** nothing shows until somebody signs in; a temporary password shows only the page that changes it; every screen leaves out what the person's role cannot do; administrators get Users, a page per person (edit, deactivate, reset password, unlock, sign-ins) and an Audit trail; everybody gets an Account page. The decisions are in `docs/AUTHENTICATION.md` ("What 10B2e built").
- Files: `frontend/src/auth/` (`AuthContext.tsx`, `AuthGate.tsx`, `roles.ts`), `src/api/client.ts` (client header, cookie, session events, one fetch helper), `api/endpoints.ts`, `types/api.ts`, `components/Can.tsx`, `Layout.tsx`, `Field.tsx`, `features/auth/`, `features/users/`, `features/audit/`, `utils/device.ts`, `utils/format.ts`, `App.tsx`, `main.tsx`, `navigation.ts`, `styles.css`, and role-aware changes to the ingredient, supplier, data-source, specification, formulation and optimiser screens; tests `signin`, `roles`, `users`, `audit`, `auth-helpers` (new), `client`, `helpers` and the six existing screen tests (now signed in); docs `AUTHENTICATION.md`, `SECURITY.md`, `TESTING.md`, `README.md`.
- Tests: 132 new (252 frontend in all; backend 1,193 unchanged). Five rules were broken in turn to confirm that tests fail, and the production build was driven in a real browser against the real backend (27 checks).
- Decisions made on the way: the server being unreachable is shown as an error, not as a sign-out; a viewer's specification fields are greyed out; the optimiser Run button is replaced by an explanation for a viewer; a new user starts as a viewer; the top bar drops its tagline on a phone.
- Database: none. Dependencies: none added. Settings: none added.
- Limitations: the Docker images, nginx and Caddy were not run; `Secure` cookies over HTTPS and browsers other than Chromium were not tried; `docker-compose.yml` still does not pass `SESSION_COOKIE_SECURE` or `CLIENT_IP_HEADER` (10B2f); the screens hide what a role cannot do but the server is the only guard.

**10B2f delivered (deployment settings, rollout steps; closes 10B2. Nothing is deployed until the owner runs the rollout in `docs/DEPLOYMENT.md`):** the three login settings now reach the API from the compose file, an empty `SESSION_COOKIE_SECURE` means the default, and the web container's nginx sends the API one real client address. Behind Caddy the old nginx made every person look like Caddy, so the per-address sign-in limit would have been shared by everybody and every audit event would have carried the same address.
- Files: `docker-compose.yml`, `frontend/nginx.conf`, `.env.example`, `backend/app/core/config.py` (blank `SESSION_COOKIE_SECURE`); tests `unit/test_deployment_10b2f.py` (new), `unit/test_config.py`; docs `DEPLOYMENT.md` (first-time login rollout, rollback, troubleshooting), `AUTHENTICATION.md`, `SECURITY.md`, `SETUP.md`, `TESTING.md`, `README.md`.
- Tests: 8 new (backend 1,201 passed, 100% coverage; frontend 252 unchanged). Three fixes broken in turn to confirm the tests fail. Also run by hand against real nginx 1.24 and the real API in production mode (details in `docs/TESTING.md`).
- Decisions made on the way: the Caddy password stays as a second layer until sign-in has been seen on the server; the address header is trusted only while Caddy is the sole way in (`BIND_ADDR=127.0.0.1`, no `trusted_proxies`); nginx takes the last address of the incoming header and falls back to the connecting address (SSH tunnel); `APP_ENV` still defaults to `development` locally, a server sets `production` in its `.env`.
- Database: none. Dependencies: none added. Settings: none new (the existing two are now passed by compose).
- Limitations: the Docker images and `docker compose` were not run; Caddy, HTTPS and `Secure` cookies on the real server and in a browser were not tried; anyone who can reach the web port directly can write `X-Forwarded-For` and dodge the per-address limit (the per-account lock still holds).

## Phase 10 — 10C: mathematical validation

**10C delivered (tests only; no application code changed):** the calculation and optimisation engines are checked against an independent exact-arithmetic oracle that shares no code with them, and the figures are followed through the database, API, saved record, report, CSV, Excel and PDF.
- Files: `backend/tests/unit/test_math_validation_10c.py` (28 tests), `backend/tests/integration/test_math_validation_10c_api.py` (6 tests); docs `TESTING.md`.
- Tests: 34 new (backend 1,235 passed, 100% line coverage of `app/`; frontend 252 unchanged). Seven deliberate faults in the engines were each caught (see `docs/TESTING.md`).
- Found by the tests (no engine fault): **a limit suggested by the infeasibility diagnosis is the exact boundary, where only one continuous mix exists. Following it exactly gives "optimal" in about 55% of cases; the rest end as `rounding_failed` or `solver_error` (the whole-gram step cannot be met on a single point). A result is never wrong or invented in either case.** The suggestion text says "would allow a mix", which is true of the continuous problem only. A fix needs an owner decision (see Limitations).
- Database: none. Dependencies: none added. Settings: none.
- Follow-up (owner asked for the best option): the diagnosis explanation and the optimiser screen now add one sentence whenever a single-limit change is suggested: "These values are the exact limits. Quantities are made in whole grams, so a mix may need a little more room than shown." (`ROOM_NOTE` in `diagnosis.py`; `OptimiserResult.tsx`.) A margin on the suggested values was not added: it cannot guarantee a whole-gram mix (twice the rounding margin still failed in about 14% of cases) and would make every suggestion wrong in a different way. Tests: 1 new backend test, 1 frontend assertion (backend 1,236 passed, frontend 252 passed, 100% coverage).
- Limitations: oracle sizes are small (2 to 5 ingredients, 1 to 2 limited nutrients); real formulations with many nutrient limits are covered by the engine's own exact re-check, not by the oracle.

## Phase 10 — 10D: database and integration

**10D delivered (tests and docs only; no application code, schema or dependency changed):**
- Files: `backend/tests/integration/test_database_10d.py` (76 tests), `backend/tests/integration/test_integration_10d_api.py` (7 tests); docs `TESTING.md`.
- Tests: 83 new (backend 1,319 passed, 100% line coverage of `app/`; frontend 252 unchanged). Five deliberate faults in the migrations were each caught (see `docs/TESTING.md`).
- Checked: the constraints and delete behaviour of formulations, specifications and optimisation runs directly in SQL; the migration chain walked one revision at a time down and up; and, with every request on its own committed session, that a saved formulation is read back identically by another client, its report matches it, a rejected save leaves no rows behind, a deleted formulation keeps its run, a deleted supplier keeps its saved name, and paging shows each record once.
- Found by the tests (nothing wrong today): **eleven foreign keys have no index.** Nine point at small fixed reference tables (no real cost). Two point at tables that can grow: `formulation_ingredients.supplier_id` and `ingredient_nutrient_values.data_source_id`; deleting a supplier or data source scans those tables. **Owner decision:** add the two indexes in a new migration (recommended, small and safe), or leave as is. The test lists the eleven so a new one cannot appear unnoticed.
- Database: none. Dependencies: none added. Settings: none.
- Limitations: test-sized data only (10F); no concurrent writers; Docker and the CI runner still unverified (10G).
- Recommended next: 10E, browser and responsive tests.
- **Update after 10D:** the owner approved indexing the two growing foreign keys; migration 0008 (`backend/alembic/versions/0008_foreign_key_indexes.py`) adds them. See 10E.

## Phase 10 — 10E: browser and responsive tests

**10E delivered (tests, CI, three small CSS fixes, and the 10D indexes):**
- Files: new `e2e/` folder (Playwright config, `server.mjs`, `global-setup.ts`, `seed_users.py`, `support.ts`, five spec files, its own `package.json` and lock file); `.github/workflows/ci.yml` (new `e2e` job); `frontend/src/styles.css` (three fixes below); `backend/alembic/versions/0008_foreign_key_indexes.py`, `backend/app/db/models/formulation.py`, `backend/app/db/models/ingredient.py`, `backend/tests/integration/test_database_10d.py` and `test_system_endpoints.py` (the two indexes); docs `TESTING.md`, `SECURITY.md`.
- Tests: 154 browser tests, all passing on a fresh database (also 38 of them through real nginx 1.24 with `nginx.conf`). Backend 1,319 passed, 100% line coverage of `app/`; frontend 252 unchanged; ruff, mypy, typecheck clean.
- Checked in a real browser: the Content-Security-Policy under real conditions (nothing blocked that the app needs; the browser does block inline script, inline style and outside requests); sign-in, sign-out and the three roles; the formulation and optimiser jobs end to end with downloads; every page at phone, tablet and desktop width; accessibility (axe, WCAG 2.2 AA) in light and dark with no violations; keyboard use.
- Found and fixed: the top bar pushed the page sideways at 320 pixels; the page grid column grew to fit wide content; long values in the audit table could not wrap on a phone. All CSS only, no behaviour change.
- Database: migration 0008 adds two indexes (`ix_formulation_ingredients_supplier_id`, `ix_ingredient_nutrient_values_data_source_id`); no data changes; runs by itself with the usual rebuild. The schema revision shown by the system endpoint is now 0008.
- Dependencies: none added to the app. The `e2e` folder has its own (`@playwright/test`, `@axe-core/playwright`, TypeScript), used only for testing.
- Limitations: Chromium only; a narrow window stands in for a phone; the `e2e` CI job has not yet run on GitHub; Docker images unbuilt (10G); no load testing (10F).
- Recommended next: 10F, performance and load.

## Phase 10 — 10F: performance and load

**10F delivered (one script and docs; no application code, schema or dependency changed):**
- Files: `backend/perf/load_test.py`, `docs/TESTING.md`, this file.
- Result: every timed request within budget, no errors (figures in `docs/TESTING.md`).
- Seen: with one worker, listing 100 ingredients manages about 19 requests a second, so 10 at once wait about 0.5 to 0.7 s. Acceptable for a small team.
- Limitations: measured in a sandbox, not on the server or in Docker; short bursts only (no soak test); 200 ingredients; not in CI.
- Recommended next: 10G, deployment documentation.

## Phase 10 — 10G: deployment documentation

**10G delivered (docs and one script; no application code, schema or dependency changed):**
- Files: `scripts/backup.sh`, `docs/DEPLOYMENT.md`, this file.
- Added: backup (manual and nightly), restore, rollback, server settings, disk space.
- Checked: the dump and restore commands against a local PostgreSQL, with a stand-in for `docker compose`.
- Limitations: not run with Docker or on the VM; the nightly job is not installed (owner's step); no automatic off-machine copy; container log size is not capped.
- Recommended next: 10H, phase report.

## Phase 10 — 10H: phase report

**10H delivered (docs only):** `docs/PHASE_10_REPORT.md`; outdated status lines corrected in `README.md` and five documents.

## Ask FeedForm — phase 1: model connection (built; real connection NOT yet tested)
- Built: `app/assistant/client.py`, `GET /assistant/health`, five settings (off by default), compose and `.env.example` entries; `httpx` is now a runtime dependency. No chat, documentation search or screens. Database: none.
- Tested against a fake model server only. The phase is not complete until `GET /assistant/health` returns `ok` from the server.

## Ask FeedForm: phase 2A: user guide (docs only)
- Added: `docs/USER_GUIDE.md`, written from the screens (`frontend/src/features/*`) and `FORMULATION_METHODOLOGY.md`. Phase 2 split into 2A to 2E in `ASK_FEEDFORM_PLAN.md` section 10.
- Not changed: application code, tests, database.
- Limitations: checked by reading the code, not by clicking through the running app. The Reports menu entry is still a placeholder although report downloads exist on the Formulation page.
- Recommended next: 2B, keyword retrieval over the guide and methodology.

## Ask FeedForm: phase 2B: documentation search (built; not yet used by the app)
- Added: `backend/app/assistant/retrieval.py` (passages by heading, BM25-style keyword ranking in memory) and `tests/unit/test_assistant_retrieval.py` with a fixed question set.
- Indexed: `USER_GUIDE.md` and `FORMULATION_METHODOLOGY.md` only. No model call, endpoint, dependency or database change.
- Limitations: keywords only, so synonyms can miss; the right section is within the first four results, not always first. The container cannot read `docs/` yet (2C).
- Recommended next: 2C, the chat endpoint for guide questions.

## Ask FeedForm: phase 2C: chat endpoint for guide questions (built; real model NOT tested)
- Added: `POST /assistant/chat` (viewer), `assistant/{service,prompts,limits}.py`, `tests/integration/test_assistant_chat_phase2c.py`. `docker-compose.yml` mounts `docs/` read-only. Database: none.
- Limits: 10 questions a minute per person, 2 model calls at once; held in memory, so they assume one API process.
- One intent (guide) only: no separate intent call. A question the search cannot match is refused without calling the model, and the model replies `NO_ANSWER` when the passages do not answer it. Intent choice comes with phases 3 and 4.
- Limitations: tested against a fake model server only; Docker mount not run. The number check flags figures, it cannot tell whether a figure is used correctly.
- Recommended next: 2D, chat screen.

## Ask FeedForm: phase 2D: chat screen (built; real model NOT tested)
- Added: `frontend/src/features/assistant/AssistantPage.tsx`, menu item for every role, `tests/assistant.test.tsx`; `/assistant` added to the browser tests' routes. User guide has an Ask FeedForm section. Database and API: unchanged.
- History is held on the screen only (leaving the page clears it); the last 3 answered exchanges are sent with a question.
- Limitations: browser tests run with the assistant switched off, so a conversation is covered by component tests only.
- Recommended next: 2E, the real model on the server.

## Reports page (frontend)
- Added: `frontend/src/features/reports/ReportsPage.tsx` at `/reports`: choose a saved formulation, then download its PDF report, CSV or Excel workbook (existing endpoints and `DownloadButtons`). The Reports menu entry no longer has a phase, so it is no longer shown as "planned"; the dashboard lists Reports under available modules and hides the "not built yet" list when nothing is planned. `tests/reports.test.tsx` added; the old placeholder test in `tests/App.test.tsx` replaced. `docs/USER_GUIDE.md` updated.
- Not changed: backend, database, API, calculation and optimiser engines.
- Tests: typecheck clean; 264 frontend tests pass.
- Limitations: the page lists the 200 most recent saved formulations, as the other pages do. Not checked in a real browser or on a phone.

## Account requests: ask for an account, administrator approves (built; not yet run on the server)
- Added: migration 0009 (`account_requests`), `POST /auth/register` (public), `GET /account-requests`, `POST /account-requests/{id}/approve` and `/reject` (admin), `services/account_request_service.py`, audit events `account_requested`, `account_request_refused`, `account_approved`, `account_rejected`. Frontend: "Request an account" on the sign-in page, "Account requests" on the Users page, audit labels. Docs: AUTHENTICATION.md, API.md, DATABASE.md, USER_GUIDE.md.
- Decisions: a request is not an account (no row in `users` until approved); the applicant cannot ask for a role; the administrator picks it (starts at viewer); the person's chosen password is kept as a hash only while waiting; limits of 5 asks an hour per address and 100 waiting; a taken name is reported as not available (this reveals that the name exists, bounded by the limit).
- Tests: `tests/integration/test_account_requests.py`, `frontend/tests/account-requests.test.tsx`; the access test's route table and the schema revision (now 0009) updated.
- Not changed: login, sessions, roles, calculation and optimiser engines.
- Limitations: no notice to the applicant when they are approved; no expiry of old requests; no reason for a rejection. Not checked in a real browser or on the server.
- Rollout: the backend image must be rebuilt (new migration, runs on start).
