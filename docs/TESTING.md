# FeedForm Malawi — Testing Strategy

Status: Phase 1 suites in place (backend pytest, frontend Vitest).

## Principles
Every important calculation has automated tests; mathematical accuracy over UI polish; no phase is "complete" without its tests passing and reported.

## Layers
| Layer | Tool | Scope |
|---|---|---|
| Domain unit | pytest | Weighted averages, cost, Pearson, LP builder/validator: normal, rounding, invalid, edge (zero quantities, missing data, single ingredient) |
| Golden cases | pytest | Hand-calculated examples recorded with the working in the test docstring |
| Optimiser | pytest | Known small LPs with analytic optimum; infeasible cases with hand-calculated diagnoses (irreducible conflict and suggested changes checked on random problems); every optimal result re-verified against constraints |
| API/integration | pytest + httpx, PostgreSQL | Endpoints, validation, error envelope, migrations up/down |
| Database | pytest | Constraints (CHECK, unique, FK RESTRICT), partial unique indexes |
| Frontend | Vitest + Testing Library | Components, API client error mapping |
| E2E / responsive | Playwright (Phase 10) | Main flows at mobile and desktop widths |
| Static | ruff, mypy, tsc | Lint/type checks in CI |

## CI (Phase 1)
GitHub Actions: backend lint+type+tests with Postgres service; frontend lint+typecheck+test+build.

## Coverage targets
Domain package: ≥ 95% line coverage. Overall: tracked, no regression.

## Safety rule for database tests
The test fixture rebuilds the schema (drops `public`) via Alembic. It refuses to run unless `TEST_DATABASE_URL` names a database ending in `_test`.

## Results
**Phase 1:** 45 backend tests, 10 frontend tests.
**Phase 2:** backend 155 tests, 100% line coverage of `app/`, ruff and mypy (strict) clean; frontend 28 tests, typecheck and production build pass, 0 npm audit findings. Verified against real PostgreSQL 16, including migrations up/down/up, model↔migration drift, and constraint behaviour tested directly in SQL (selected-value uniqueness, open-price uniqueness, CHECKs, functional unique names).
Phase 2 backend areas: ingredient CRUD/search/filter/sort/pagination, delete safeguards (confirmation, usage registry, deactivate), provenance rules for every source type, species scoping, selection semantics, supplier and price history, CSV import (dry-run, all-or-nothing, row errors, limits, unexpected-error rollback) and export (round-trip, formula-injection guard).
Phase 2 frontend areas: missing-data rendering (never zero), provenance badges, status choices limited per source type, delete confirmation by typed name, server error display, import check/import flow.
**Not verified:** Docker image builds and the GitHub Actions workflow (no Docker or runner available); the UI has not been exercised in a real browser (component tests with jsdom only).

## Nutritional calculation engine (Phase 3A)
`backend/tests/unit/test_nutrition_engine.py` — 37 tests, no database needed. Golden cases are computed by hand (CP 18 %, ME 2670 kcal/kg, Ca 3.908 %, cost 20 500 for a 100 kg batch, all invented test data). Also covers: zero vs missing values, incomplete nutrients and costs, zero-quantity ingredients, scaling and input-order invariance, half-up display rounding, currency minor units, verification roll-up, and rejection of negative, non-finite, float, duplicate and empty input.

## Calculation API (Phase 3B)
`backend/tests/integration/test_calculations_api.py` has 34 tests against real PostgreSQL, using invented test data. A hand-worked golden case (70 kg maize plus 30 kg soya: CP 20.1 %, ME 3030 kcal/kg, Ca 0.104 %, cost 71 000, 710 per kg, 35 500 per 50 kg) is checked end to end through the API. Other areas: default 13 core nutrients, missing value reported as incomplete (never zero), recorded zero treated as a real value, selected value only, verification status carried into `data_quality`, species scoping, exact decimal arithmetic, zero-quantity ingredients, the full price rule (cheapest wins, named supplier, no fallback, unavailable, inactive supplier, other currency, transport on and off, transport changing the cheapest supplier, price date boundaries), validation (all problems reported together) and read-only repeatability.
As a check that the tests can fail, the price rule and the missing-value rule were each broken on purpose and the relevant tests failed.

## Saved formulations (Phase 5D)
`backend/tests/integration/test_formulations_api.py`: snapshot contents, prices changing after a save, replace and delete, unique names, rejected saves storing nothing, ingredient delete safeguard. The migration drift and downgrade/upgrade tests cover 0004. Totals: 291 backend tests with 100% line coverage of `app/`, 37 frontend tests.

## Formulation screen (Phase 5C)
`frontend/tests/formulation.test.tsx`: request contents, shortfall, missing data and missing price display, no duplicate ingredient, stale results cleared, server error and retry. Frontend total: 35 tests.

## Formulation evaluation API (Phase 5B)
`backend/tests/integration/test_evaluate_api.py` covers met, deficient, excess, missing-data, batch-mismatch and no-target results, plus invalid targets and malformed bodies, using invented test data. Backend total: 280 tests, 100% line coverage of `app/`.

## Formulation hardening (Phase 5E)
Added to `backend/tests/integration/test_formulations_api.py`: absurd `page` values on all four paged endpoints (422, never 500), the last allowed page, blank descriptions, name tidying and case-insensitive uniqueness, the largest batch saving cleanly (cost 49 999 999 999 999.50), ten kinds of rejected save that store nothing, and malformed JSON bodies on `evaluate` and `/formulations`. Each fix was reverted once to confirm its tests fail without it. Totals: 325 backend tests with 100% line coverage of `app/`, 37 frontend tests (unchanged).

## Specifications (Phase 6)
`backend/tests/integration/test_specifications_api.py` (65 tests): create and read, required source, unknown stage, source or nutrient, unit ceilings, ordering of minimum, target and maximum, one digestible basis (on create and when adding later), name and version uniqueness ignoring case, the race on a duplicate name, filters, editing, clearing optional fields, approval rules, the flag on editing after approval, archived read-only, copy, delete protection (by saved formulations and by data sources), direct SQL checks of the database constraints, and use in `evaluate` and saving. The use tests include the safety cases: a digestible requirement is never met from a total value or from another digestible basis, only the specification's own nutrients are checked, explicit targets override it, and archived or unknown specifications are refused. `test_database_schema.py` checks the 12 digestible definitions (one per amino acid and basis) and that no nutritional values or specifications are seeded.
Frontend: `tests/specifications.test.tsx` (16) and four additions to `tests/formulation.test.tsx` cover the list, filters, creating (blocked without stage and source), copying, deleting and its refusal, details, requirements with basis labels, the mixed-basis error, status changes, read-only archived, and the picker on the Formulation page.
Totals: 391 backend tests with 100% line coverage of `app/`, 57 frontend tests. Four safety rules were each switched off once to confirm a test fails without them.

## Optimiser screen (Phase 7F)
Frontend: `tests/optimiser.test.tsx` (14 tests) covers: the page is no longer a placeholder; Run is disabled, with the reason shown, until there is an ingredient and a specification or target; non-numeric inclusion limits are blocked; the request contains only what was filled in (blank limits are left to the recorded defaults); recorded defaults are shown beside the limit boxes; "Add all available ingredients" skips unavailable ones; the optimal result (mix, costs, binding margins, limits reached, warnings); the infeasible explanation uses nutrient names and units and states the single change that would allow a mix; missing data is listed without assuming values; server errors are shown; an optimal run is saved under a name and the server's refusal is shown; a notice appears when inputs change after a run; an earlier run can be reopened. `tests/App.test.tsx` now checks the still-planned Reports module. Frontend total: 71 tests. No backend changes.

## Optimiser hardening (Phase 7G)
- Probe of `/optimisations` with malformed, extreme and unknown input (duplicate and unknown ingredients, suppliers, currency, species and specification; non-finite, over-long and contradictory numbers; extreme price dates; bad ids, pages and names; malformed JSON): no 500 responses. The probe script was temporary.
- Fixed: batches near the largest accepted size returned `solver_error` (3 tests). The `rounding_failed` message and screen label claimed more than the method proves (1 test).
- Fixed: a slow run or save could replace a run opened after it (2 tests, both failed before the fix). `tests/helpers.ts` now awaits handlers so that responses can be delayed.
- Speed on a developer container, 100 ingredients and 60 limited nutrients, random data: feasible about 0.03 s, infeasible with diagnosis about 1.6 s. Not a load test.
- Browser: headless Chromium at 360 px against the real backend and PostgreSQL, optimal and infeasible runs, light theme, plus a dark-theme view of the infeasible result: no horizontal overflow, no page errors.
- Totals: 529 backend tests with 100% line coverage of `app/`, 73 frontend tests.

## Formulation export, CSV and Excel (Phase 9D)
`tests/unit/test_report_export.py` (48) builds report documents by hand (`tests/report_docs.py`) and reads the CSV back with `csv` and the workbook back with openpyxl: the sections and sheets in report order and the empty ones left out; ingredients, nutrients, cost, specification, sources, ingredient values and notes with the stored figures; money with two decimals and no thousands separator in the CSV, and numbers (not text) with a two-decimal format in the workbook; a missing value as an empty cell and never zero, an incomplete cost with empty figures and the unpriced ingredient named; text that starts with `=`, `+`, `-`, `@`, a tab or a return neutralised in the CSV (numbers such as -5 left alone) and stored as text in the workbook, checked also in the raw sheet XML (no formula element); quotes, commas and line breaks in names; characters XML cannot hold shown as `?`; the 32,767-character cell limit; frozen bold headers and bounded column widths; workbook properties from the report; the same bytes for the same report (checked across a clock change of more than one second); and a table-by-table check that the CSV and the workbook hold the same figures. `tests/integration/test_formulation_export_api.py` (23) saves a real formulation and checks both downloads (710.00 per kg, 35,500.00 per 50 kg, 71,000.00 per 100 kg, crude protein 20.1 % against a minimum of 20 %), agreement with the JSON report, headers and no-store, that nothing is changed or stored, the saved snapshot after a later price change, a formula-like name, an unpriced ingredient, a missing or unknown `format` (422), 404, bad ids and other methods. Three behaviours (empty cell written as zero, the workbook formula guard, the CSV apostrophe guard) were broken on purpose once to confirm that tests fail. Totals: 776 backend (100% line coverage of `app/`, PostgreSQL 16, run in this environment), ruff, format and mypy strict clean. Frontend not touched. New dependency: openpyxl 3.1.5 (runtime).

## Formulation report PDF (Phase 9B)
`tests/unit/test_report_pdf.py` (33) builds report documents by hand (`tests/report_docs.py`) and reads the text back out of the PDF with pypdf: a valid A4 PDF with metadata and the same bytes for the same report; header facts, 'Page x of y' and the footer on every page; adequacy, limits not met, missing data and notes; ingredient, nutrient, cost, specification and source tables with the stored figures (thousands separators, units, status labels, 'No data', 'No price', 'Unknown'); a value whose source is not listed; optional sections left out when empty; markup, line breaks and characters the font cannot draw in names and notes; very long names; number formatting by hand; a 90-ingredient, 60-nutrient report that runs over several pages with page numbers and repeated table headers. `tests/integration/test_report_pdf_content.py` (2) saves a real formulation, builds its report and checks that the PDF carries the saved figures (710.00 per kg, 35,500.00 per 50 kg, 71,000.00 per 100 kg, crude protein 20.1 % against a minimum of 20 %), and that a failing formulation names its unmet limit. Three behaviours (escaping, thousands separators, showing an unknown cost as 0.00) were broken on purpose once to confirm that tests fail. Pages were also rendered to images and looked at once. Totals: 696 backend (100% line coverage of `app/`, PostgreSQL 16, run in this environment), 96 frontend (not run). ruff, format and mypy strict clean. New dependencies: reportlab 5.0.1 (runtime), pypdf 6.17.0 (tests only).

## Formulation report content (Phase 9A)
`tests/unit/test_report_engine.py` (25): bag and batch costs by hand (including 1.0001 per kg, which only half-up rounding takes to 50.01) and agreement with the comparison engine's costs for five values, weakest verification, labels and units, each adequacy wording (a `meets` statement never says complete or safe; unmet limits named with figures; data gaps listed only for nutrients with a limit; lists tied to their own status), every note and their order. `tests/integration/test_formulation_report_api.py` (29): the report restates the saved record (ingredients, 13 nutrients, labels, units, hand-calculated cost 710 per kg, 35 500.00 per 50 kg, 71 000.00 per 100 kg); fails, incomplete and not-assessed adequacy; a snapshot after a price change; building a report changes nothing; `generated_on`; the notice; an unpriced ingredient; specification details, a draft, an edited approved specification, a specification changed after saving, none linked; sources listed once and linked to values, a laboratory source with its verification, values changed after saving, an ingredient with no values; 404, bad ids and other methods. Each of three behaviours (half-up rounding, the specification change flag, the wording of `meets`) was broken on purpose once to confirm that tests fail. Totals: 661 backend (100% line coverage of `app/`, PostgreSQL 16, run in this environment), 96 frontend (not run). ruff, format and mypy strict clean.

## Sensitivity analysis (Phase 8E)
`tests/unit/test_sensitivity.py` (13): price change arithmetic and refusals, a missing price never filled in, unavailable ingredient, hand-calculated cost rise (soya share stays 11/37), a cheaper protein entering while soya leaves (552.381 against 708.108 per kg), an unused ingredient changing nothing, only two optimal results compared, different batches and incomplete results refused, percentage left out for a zero base cost. `tests/integration/test_sensitivity_api.py` (27): price rise, unavailable ingredient (infeasible, diagnosed, not compared), added ingredients (cheaper source and a dearer one), transport in and out and a change in transport cost, a moved nutrient limit, missing data for a new nutrient or an unpriced ingredient, a base that is not optimal, a saved run as the base with the warning when stored data has changed, nothing recorded, validation of the request and of each scenario with the field named, and forced calculation errors. Totals: 601 backend (100% line coverage of `app/`, PostgreSQL 16), 83 frontend. ruff, format and mypy strict clean. No screen yet (8F).

## Comparison screen (Phase 8D)
`frontend/tests/compare.test.tsx` (4): two formulations needed, ids sent, ranking, reasons, notes and both tables shown; the result is cleared when the choice changes and a late answer for the old choice is ignored; at most six can be chosen; fewer than two saved is explained. Totals: 561 backend, 83 frontend; typecheck and build clean. Not checked in a real browser.

## Formulation comparison (Phase 8C)
`tests/unit/test_formulation_comparison.py` (ranking, per-kg differences and bag costs, ties, input-order independence, each non-meeting status never ranked, unknown cost, mixed currencies, warning notes) and `tests/integration/test_comparisons_api.py` (6: ranking across batch sizes with the ingredient and nutrient tables, a cheaper failing formulation never cheapest, missing price, mixed currencies, transport basis note, validation and 404). Totals: 561 backend (100% line coverage of `app/`), 79 frontend. ruff, format and mypy strict clean on PostgreSQL 16. No screen yet (8D).

## Supplier comparison (Phase 8B)
`tests/unit/test_price_comparison.py` (hand-calculated ranks, differences, transport share, ties, input-order independence, ruled-out rows, quantity limits, rounding) and five API tests in `test_suppliers_prices_api.py` (ranking and transport effect, quantity totals and limits, other currency and date, inactive supplier and validation, transport default from settings). `frontend/tests/supplier-comparison.test.tsx` (3): ranking and reasons shown, transport and quantity sent to the server, invalid quantity not sent. Totals: 546 backend (100% line coverage of `app/`), 79 frontend. ruff, format, mypy strict, typecheck and build clean. Checked on PostgreSQL 16. Not checked in a real browser.

## Price history (Phase 8A)
`frontend/tests/prices.test.tsx` (3): periods by date, past prices and changes, fixing a mistake. One backend test covers reopening a price on delete. Totals: 530 backend, 76 frontend.
