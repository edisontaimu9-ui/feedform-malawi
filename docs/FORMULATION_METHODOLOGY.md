# FeedForm Malawi — Formulation Methodology

Status: planned methods (Phase 0). Each section is finalised and verified in the phase named.

## 1. Weighted-average composition (Phase 3)
For nutrient n over ingredients i with quantity q_i (kg) and nutrient value v_in (as-fed, in the nutrient's unit):
`C_n = Σ(q_i · v_in) / Σ q_i`
- Percent nutrients stay in %; ME in the unit stored (kcal/kg or MJ/kg) — no mixing; conversion only via a documented constant.
- If any ingredient with q_i > 0 lacks a selected value for n, C_n is reported as **incomplete** with the list of missing ingredients. It is never computed by treating missing as zero.
- Cost = Σ(q_i · price_i); cost/kg = cost / Σ q_i.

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
Post-solve validation: recompute every constraint in `Decimal`; if any is violated beyond tolerance (to be fixed in Phase 7, tested), the result is rejected as `error`, never returned as optimal.
Binding constraints: constraints with slack ≤ tolerance; margins = slack per nutrient.
Infeasibility diagnosis: report which nutrient/limit groups conflict using a documented procedure (e.g. relaxing constraint groups one at a time to find which restores feasibility). Diagnosis is advisory.
Ingredients missing a value for a constrained nutrient are excluded from that run with an explicit warning or the run is blocked — decision confirmed in Phase 7 design review.

## 5. Safety statement
Feasible ≠ safe. Outputs always carry: professional review required before commercial feeding; flags for data quality (non-laboratory values), aflatoxin-susceptible ingredients, anti-nutritional factor limits, and premix rates as per manufacturer. Ca and available P are evaluated together; amino acid bases are never mixed.
