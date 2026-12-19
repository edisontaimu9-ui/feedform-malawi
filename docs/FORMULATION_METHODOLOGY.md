# FeedForm Malawi — Formulation Methodology

Status: section 1 implemented and verified (Phase 3, stages 3A and 3B); other sections are planned and are finalised in the phase named.

## 1. Weighted-average composition (Phase 3)
For nutrient n over ingredients i with quantity q_i (kg) and nutrient value v_in (as-fed, in the nutrient's unit):
`C_n = Σ(q_i · v_in) / Σ q_i`
- Percent nutrients stay in %; ME in the unit stored (kcal/kg or MJ/kg) — no mixing; conversion only via a documented constant.
- If any ingredient with q_i > 0 lacks a selected value for n, C_n is reported as **incomplete** with the list of missing ingredients. It is never computed by treating missing as zero.
- Cost = Σ(q_i · price_i); cost/kg = cost / Σ q_i.

Implementation notes (`backend/app/domain/nutrition`, no database or web dependencies):
- All arithmetic is exact `Decimal`. Floats and booleans are refused as input; ints, numeric strings and Decimals are accepted. Negative or non-finite numbers, duplicate ingredients, empty batches and zero total weight raise `CalculationError` listing every problem.
- A value of `0` is a real value. A nutrient with no selected value is *absent*. Ingredients with quantity 0 are ignored when deciding completeness.
- Each nutrient result carries: exact `value`, rounded `display_value`, `status` (complete/incomplete), `missing_ingredients`, `covered_pct` (share of the batch weight that has data), `weakest_verification` (verified > unverified > estimated; the weakest among contributing values) and per-ingredient `contributions` (kg-weighted amount added to 1 kg of mixture, and its % share of the total when complete).
- Rounding is applied only for display, half-up: % → 3 decimals, kcal/kg → 1, MJ/kg → 3, mg/kg and IU/kg → 1. Currency totals are rounded half-up to the currency's minor units (2 for MWK).
- Cost: the engine takes one price per ingredient from its caller (the price rule below). If any ingredient in the batch has no price, cost is `incomplete` and no total is shown. Per-50 kg and per-100 kg costs are cost/kg × 50 and × 100.
- The only unit conversion is kcal ↔ MJ with 1 kcal = 0.004184 MJ. Nutrients are never silently converted.

Price resolution (stage 3B, `price_resolution_service`). The rule is reported back with every result, so the price used is never a guess:
1. Only prices in effect on the price date count (`effective_from <= date` and `effective_to` empty or `>= date`). The date defaults to today.
2. Only prices in the requested currency count. Currencies are never converted.
3. If the caller names a supplier for an ingredient, that supplier's price is used, even when marked unavailable (a warning is returned). A named supplier with no usable price gives "no price". It never falls back to another supplier.
4. Otherwise the cheapest effective price among active suppliers is used. Prices marked unavailable are ignored. Ties go to the older price record, so results are deterministic.
5. Effective price = `price_per_kg`, plus `transport_cost_per_kg` when transport is included (the `include_transport_in_price` setting, overridable per request). Transport therefore can change which supplier is cheapest.
6. If nothing qualifies, the ingredient has no price. Cost is then `incomplete`. A missing price is never treated as zero.

Nutrient values (stage 3B): only the *selected* value per ingredient and nutrient is used. Species-specific nutrients (e.g. poultry ME) use the value recorded for the requested species (default poultry); other nutrients use the species-neutral value. Unselected alternatives are ignored, and deleting the selected value leaves a gap that is reported as missing.
- Inclusion % = q_i / Σq × 100 (exact; sums to 100).

## 2. Pearson Square (Phase 4)
Two ingredients A, B with concentrations a, b of one nutrient; target t. Requires min(a,b) < t < max(a,b) (strict) else a validation error explaining the impossibility.
Parts_A = |b − t|, Parts_B = |a − t|; % = parts / (Parts_A + Parts_B) · 100; kg = % · batch / 100.
Limitations (documented in UI): balances a single nutrient only; says nothing about the rest of the specification.

## 3. Manual multi-ingredient (Phase 5)
Quantities must sum to the batch size (tolerance defined in Phase 5). Each nutrient compared against the selected specification: meets / below min / above max / missing data. A formulation meeting CP is never labelled "complete"; overall adequacy is `meets` only when **all** specified nutrients are evaluated and satisfied, otherwise `fails` or `incomplete_data`.

## 4. Least-cost linear programme (Phase 7)
Variables: x_i = fraction of batch (0 ≤ x_i ≤ 1) for each selected ingredient. Batch quantities = x_i · B.
- Minimise Σ p_i x_i  (p_i = price per kg, same currency, per documented price-resolution rule)
- Σ x_i = 1
- Per-ingredient inclusion: L_i ≤ x_i ≤ U_i (from ingredient defaults, overridable per run; availability limits: x_i ≤ available_kg_i / B)
- Per-nutrient: Σ v_in x_i ≥ min_n and/or ≤ max_n (only nutrients with a requirement; same basis on both sides)
- Solver: `scipy.optimize.linprog(method="highs")`; deterministic given identical inputs.
Post-solve validation: every constraint is recomputed in `Decimal` with a tolerance of 1e-6 (relative to the limit; the batch-total allowance also grows with batches above 1,000 t). A failure gives `solver_error`, never `optimal`.
Whole grams: quantities are rounded to the gram, add up to the batch exactly and are re-checked with no tolerance. If rounding breaks a limit, the problem is solved again with nutrient limits moved slightly inward. If that fails too the status is `rounding_failed`. This is not a search of every whole-gram mix, so on very small batches a valid one can exist and not be found.
Binding constraints: constraints with slack ≤ tolerance; margins = slack per nutrient.
Infeasibility diagnosis (advisory; `diagnosis.py`), run only after the solver reports no feasible mix, on the same constraints:
1. Batch check (exact): Σ lower bounds > B (`minimums_exceed_batch`) or Σ upper bounds < B (`cannot_fill_batch`).
2. Nutrient reach: for each limited nutrient, minimise and maximise Σ v_in x_i over the batch total and ingredient bounds alone. A minimum above the attainable maximum, or a maximum below the attainable minimum, is flagged. Attainable values are rounded inward (to 4 decimals), never overstating what can be reached.
3. One conflict (deletion filter): the droppable limits are nutrient minimums and maximums, ingredient minimum inclusions, maximum inclusions and available quantities (the last two separately). Taking them in a fixed order (ingredient limits, then nutrient limits by code), each is dropped; if the problem is still infeasible it stays dropped, otherwise it is put back. What remains cannot be met together and becomes feasible when any one member is dropped. This is one such set; a problem can contain several.
4. Single change: for each member, minimise the slack s ≥ 0 added to that one limit with every other limit unchanged; the limit is moved by s, rounded in the relaxing direction (nutrients to 0.0001, ingredient quantities to the gram), then re-solved to confirm. A value that does not confirm is withheld. `None` means no change to that limit alone is enough.
The batch total and x_i ≥ 0 are never dropped. Results are for the continuous problem, the basis on which infeasibility was decided.
Missing data: if an ingredient that could be used lacks a price, or a value for a limited nutrient, nothing is solved (`missing_data`) and the gaps are listed.

## 4b. Supplier price comparison (Phase 8B)
For one ingredient, the prices in effect on the price date in one currency (never converted) are compared.
1. Comparison price = price per kg, plus transport per kg when transport is included. Delivered price (price + transport) and the transport share of it are always shown.
2. A price is ruled out, listed with its reason and never ranked, when its supplier is inactive, it is marked unavailable, or (only when a purchase quantity is given) the quantity is below the minimum order or above the available quantity. Limited availability, and an available quantity that is not recorded, are notes and do not rule a price out.
3. Equal comparison prices share a rank. The difference from the cheapest ranked price is given per kg and as a percentage (1 decimal, half up).
4. With a quantity, total = comparison price x kg, exact, rounded to 0.01 once.
5. The cheapest supplier is also worked out with and without transport, and the result says when transport changes it.
This is a price comparison for buying one ingredient. It says nothing about nutrition and is not a recommendation to buy.

## 4c. Formulation comparison (Phase 8C)
Saved formulations are compared on the figures saved with them (a later price change does not alter them).
1. Only a formulation whose adequacy is `meets` and whose cost is complete is ranked. A formulation that fails, has incomplete nutrient data, was not checked against any constraints, or has an ingredient with no price is listed with the reason and never ranked, so it cannot appear as the cheapest.
2. Cost is compared per kg, so batch sizes may differ. Costs per 50 kg and 100 kg are cost per kg x 50 or 100, rounded to 0.01 once.
3. Currencies are never converted: if the rankable formulations use more than one, none is ranked.
4. Equal cost per kg shares a rank. The difference from the cheapest is per kg and as a percentage (1 decimal, half up).
5. Notes are added when the formulations use different specifications, feeding stages, price dates, transport basis or batch sizes, because each weakens a cost comparison. In particular a cheaper formulation held to a lower specification is not a better one.
6. Ingredient inclusion and nutrient values are shown side by side as saved. Nothing is recalculated.
"Meets" covers only the constraints the formulation was checked against; it is not a statement that a feed is complete or safe.

## 4d. Sensitivity analysis (Phase 8E)
A scenario is the base optimiser problem with some inputs changed. Each one is solved again from scratch by the same least-cost optimiser (section 4); nothing is extrapolated from the base result.
1. Changes: a percentage on the price in use; an ingredient made unavailable (none of it can be used); an extra candidate ingredient; transport included or left out (suppliers are chosen again under it); a percentage on every ingredient's transport cost (only when transport is included); and replacement limits for named nutrients. A transport change is applied first, then price changes on the resulting price.
2. A missing price stays missing. A price change never turns "no price" into a number, and a scenario that needs a missing value is reported as `missing_data`, not worked out with zero.
3. A price change keeps the supplier chosen for the base prices. It does not switch suppliers.
4. A scenario is compared with the base only when both results are `optimal`, because only an optimal result is a formulation that meets every limit it was given. Otherwise the scenario shows its own status, diagnosis and the reason it was not compared.
5. Differences are scenario minus base and exact: cost per kg (and as a percentage of the base), total for the batch, per 50 kg and per 100 kg, and per ingredient the quantity and inclusion in each mix (`entered`, `left`, `changed`, `unchanged`).
6. Whole-gram rounding (section 4) can move a cost by a few thousandths, so a scenario that should change nothing may show a very small difference.
7. With `run_id`, the base is the stored request of that run, solved again on the data stored now. If prices, values or limits have changed since the run, a warning says the base can differ from the run.
The result is the cheapest mix for each set of limits, not a recommendation. A cheaper scenario, especially one with relaxed limits, is not a better feed.

## 4e. Formulation report content (Phase 9A)
A report restates a saved formulation. It does not calculate anything new.
1. Quantities, inclusion %, prices, nutrient values, limits, adequacy status and the total cost and cost per kg are the ones stored when the formulation was saved. A later change to a price, a value or a specification does not alter them.
2. Cost per 50 kg and per 100 kg are cost per kg x 50 or x 100, rounded half up to 0.01 at the end, as in section 4c. If any ingredient had no price, the cost is `incomplete`, no figure is shown, and the ingredients without a price are named.
3. Adequacy is worded for what it is. `meets` reads "Meets the N nutritional limit(s) it was checked against" and states that this does not mean the feed is nutritionally complete or safe. `fails` lists each unmet limit with its figures; `incomplete_data` lists the nutrients with a limit but no data (a nutrient with no limit and no data does not affect adequacy and is not listed there); `not_assessed` says nothing can be said.
4. Only two things are read as recorded now: the specification's details and the sources of the nutrient values. For each ingredient the report lists the selected value of each nutrient (species-neutral, or for poultry where the nutrient is species-specific, as when the formulation was evaluated) with its data source and verification status. A saved formulation does not record its species, so the evaluation default (poultry) is used.
5. Change flags. A specification, or a selected nutrient value, whose last-changed time is later than the formulation's saved time is marked `changed_since_saved`, and a note says that the nutrient figures are the saved ones while the sources are as recorded now. A value that was deleted after saving cannot be detected. The comparison uses the database clock against the application clock, so a large clock difference between the two could flag or miss a change made within moments of saving.
6. Notes state facts that weaken a report, each once, in a fixed order: no specification, a draft or archived specification, a specification edited after approval or changed after saving, values changed after saving, the weakest verification behind the figures (estimated or unverified), ingredients with no sourced values, and an incomplete cost.
7. Units are shown with the same labels as the screens (`pct` as %, `kcal_per_kg` as kcal/kg, and so on). The stored code is kept beside the label.
8. Every report carries the safety notice of section 5.
9. PDF (Phase 9B). The PDF lays out the report document of this section and nothing else: it reads no database and calculates nothing. Numbers are shown as stored, without rounding, without trailing zeros and with thousands separators; money has at least two decimals. A missing cost is shown as Unknown and a missing nutrient value as No data, never as zero. Names and notes are printed as typed (markup is not interpreted). Text is set in the Bitstream Vera font that ships inside ReportLab, which covers accented Latin letters, dashes and common symbols; any other character is printed as ? instead of a black box. Every page carries the report date, the formulation name, 'Page x of y' and a reminder that professional review is required before commercial feeding, and the last section is the safety notice. The same report always gives the same bytes.
10. CSV and Excel (Phase 9D). The files restate the report document of this section and nothing else: they read no database and calculate nothing, so every figure is the stored one. The sections are the same in both formats and in the order of the PDF: Summary, Ingredients, Nutrients, Cost, Specification, Data sources, Ingredient values and Notes; a section with nothing in it is left out. A missing value (no price, no nutrient value, no limit, an incomplete cost) is an empty cell, never zero, and the status columns and the Notes say why. Numbers are written as stored, without rounding, trailing zeros or thousands separators; money has at least two decimals in the CSV, and the workbook shows money with two decimals while keeping the stored value in the cell. Text is never run as a formula (CSV: a leading apostrophe on text that starts with `=`, `+`, `-`, `@`, a tab or a return; workbook: every text cell stored as text). The safety notice is in the Notes section of every export. The same report gives the same bytes.
11. Run, comparison and sensitivity exports (Phase 9E). These restate the result of the matching service and nothing else: they read no database and calculate nothing, so every figure is the one the service returned (a run: the one recorded). They are written by the same CSV and workbook writers as item 10, so the same rules hold: a missing value is an empty cell, never zero (a scenario with no mix has empty cost cells and the reason it was not compared); numbers are written as stored; money has at least two decimals; text, including scenario and formulation names, is never run as a formula; the same result gives the same bytes. A run is stamped with the time it was recorded; a comparison and a sensitivity analysis record nothing, so their workbook carries the fixed date 1980-01-01. Only an optimal result has a mix and a cost; the other statuses are exported with their status, the solver's message and, where there is one, the missing data or the infeasibility diagnosis. In the comparison, a formulation that does not meet its limits keeps its costs but has no rank and the reason is given. The safety notice is in the Notes section of every export. An exported optimiser run is a record of the run, not a formulation report: the run still has to be saved as a formulation to get a report (item 9 and 10).
12. Long text in the PDF (Phase 9G). A table row taller than a page cannot be laid out, so the PDF shortens what has no natural size limit: the names of ingredients without a value for a nutrient (each name to 60 characters, about 400 characters in all, then "and N more"), and each detail of a data source (120 characters, the web address 200). Nothing else is shortened and no figure is ever shortened. The CSV and Excel export carry the full text, and the PDF says so where it shortens a list. A zero is always written as `0`, never `-0`. A formulation's saved specification label ("name (version v)") is held to 200 characters by cutting the name, never the version.

## 5. Safety statement
Feasible ≠ safe. Outputs always carry: professional review required before commercial feeding; flags for data quality (non-laboratory values), aflatoxin-susceptible ingredients, anti-nutritional factor limits, and premix rates as per manufacturer. Ca and available P are evaluated together; amino acid bases are never mixed.
