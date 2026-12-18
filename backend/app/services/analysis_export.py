"""Export an optimiser run, a formulation comparison or a sensitivity analysis (Phase 9E).

Input is the finished result object of the matching service and nothing else: this module reads
no database and calculates no nutrient value, price or cost. Every table is written through the
same CSV and workbook writers as the formulation report (Phase 9D), so the rules are the same:

- A missing value is an empty cell, never zero. The status columns say why it is empty.
- Numbers are written as stored (no rounding, no trailing zeros, no thousands separators);
  money has at least two decimals in the CSV and in the workbook.
- Text is never run as a formula.
- The same result gives the same bytes. A run is stamped with the time it was recorded; a
  comparison and a sensitivity analysis record nothing, so their workbook carries a fixed date.
"""

from datetime import UTC, datetime
from decimal import Decimal

from app.domain.optimisation.diagnosis import InfeasibilityDiagnosis
from app.domain.optimisation.engine import OptimisationResult
from app.domain.report import status_label, unit_label
from app.schemas.comparison import ComparedFormulation, FormulationComparison
from app.schemas.optimisation import RunDetail, RunNutrient
from app.schemas.sensitivity import ScenarioOutcome, SensitivityResponse
from app.schemas.specification import SpecificationRef
from app.services.report_export import Cell, Num, Table, write_csv, write_xlsx

_METHODS = {"manual": "Manual", "pearson": "Pearson Square", "optimised": "Least-cost optimiser"}
_RUN_STATUS = {
    "optimal": "Optimal: every limit is met",
    "infeasible": "No formulation possible (infeasible)",
    "unbounded": "Unbounded",
    "missing_data": "Not solved: price or nutrient data missing",
    "solver_error": "Solver error: no result accepted",
    "rounding_failed": "Not solved: whole-gram rounding broke a limit",
}
_ADEQUACY = {
    "meets": "Meets its constraints",
    "fails": "Does not meet its constraints",
    "incomplete_data": "Adequacy unknown: nutrient data incomplete",
    "not_assessed": "Not assessed",
}
_INGREDIENT_LIMIT = {
    "minimum_inclusion": "At minimum inclusion",
    "maximum_inclusion": "At maximum inclusion",
    "available_quantity": "At available quantity",
}
_LIMIT_KIND = {
    "nutrient_minimum": "Nutrient minimum",
    "nutrient_maximum": "Nutrient maximum",
    "minimum_inclusion": "Ingredient minimum inclusion (kg)",
    "maximum_inclusion": "Ingredient maximum inclusion (kg)",
    "available_quantity": "Ingredient available quantity (kg)",
}
_BATCH_PROBLEM = {
    "minimums_exceed_batch": "The minimum inclusions add up to more than the batch",
    "cannot_fill_batch": "The maximum inclusions and available quantities add up to less than "
    "the batch",
}
_SHIFT = {"entered": "Entered", "left": "Left", "changed": "Changed", "unchanged": "Unchanged"}

# Comparison and sensitivity results are not recorded, so they have no date of their own.
_NO_DATE = datetime(1980, 1, 1)  # noqa: DTZ001 - a fixed, timezone-free stamp on purpose


def _money(value: Decimal | None) -> Cell:
    return None if value is None else Num(value, 2)


def _num(value: Decimal | None) -> Cell:
    return None if value is None else Num(value)


def _yes_no(flag: bool) -> str:
    return "Yes" if flag else "No"


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")


def _spec_text(spec: SpecificationRef | None) -> str:
    return "None linked" if spec is None else f"{spec.name} (version {spec.version})"


def _nutrient_lookup(nutrients: list[RunNutrient]) -> dict[str, RunNutrient]:
    return {n.code: n for n in nutrients}


def _nutrient_name(lookup: dict[str, RunNutrient], code: str) -> str:
    found = lookup.get(code)
    return found.name if found else code


def _nutrient_unit(lookup: dict[str, RunNutrient], code: str) -> str | None:
    found = lookup.get(code)
    return unit_label(found.unit) if found else None


def _nonempty(tables: list[Table | None]) -> list[Table]:
    return [t for t in tables if t is not None]


# ---- optimiser run ----


def _result_tables(
    result: OptimisationResult, lookup: dict[str, RunNutrient], currency: str
) -> list[Table | None]:
    """The tables that hold a result: mix, cost, nutrients, limits, missing data, diagnosis."""
    ingredients = None
    if result.ingredients:
        ingredients = Table(
            "Ingredients",
            ["Ingredient", "Quantity (kg)", "Inclusion (%)", f"Cost ({currency})"],
            [
                [i.name, Num(i.quantity_kg), Num(i.inclusion_pct), _money(i.cost)]
                for i in result.ingredients
            ],
        )
    cost = None
    if result.total_cost is not None:
        cost_rows: list[list[Cell]] = [
            ["Currency", currency],
            ["Total cost of the batch", _money(result.total_cost)],
            ["Cost per kg", _money(result.cost_per_kg)],
            ["Cost per 50 kg bag", _money(result.cost_per_50kg)],
            ["Cost per 100 kg", _money(result.cost_per_100kg)],
        ]
        cost = Table("Cost", ["Item", "Value"], cost_rows)
    nutrients = None
    if result.nutrient_margins:
        nutrients = Table(
            "Nutrients",
            [
                "Code",
                "Nutrient",
                "Unit",
                "Value",
                "Minimum",
                "Maximum",
                "Margin to minimum",
                "Margin to maximum",
                "Minimum holds the cost up",
                "Maximum holds the cost up",
            ],
            [
                [
                    m.code,
                    _nutrient_name(lookup, m.code),
                    _nutrient_unit(lookup, m.code),
                    Num(m.value),
                    _num(m.minimum),
                    _num(m.maximum),
                    _num(m.margin_to_minimum),
                    _num(m.margin_to_maximum),
                    None if m.minimum is None else _yes_no(m.minimum_binding),
                    None if m.maximum is None else _yes_no(m.maximum_binding),
                ]
                for m in result.nutrient_margins
            ],
        )
    limits = None
    if result.ingredient_limits:
        limits = Table(
            "Ingredient limits",
            ["Ingredient", "Held at", "Quantity (kg)"],
            [
                [i.name, _INGREDIENT_LIMIT.get(i.limit, i.limit), Num(i.quantity_kg)]
                for i in result.ingredient_limits
            ],
        )
    missing = None
    if result.missing:
        missing = Table(
            "Missing data",
            ["Ingredient", "Missing"],
            [
                [
                    m.ingredient_name,
                    "Price"
                    if m.item == "price"
                    else f"{_nutrient_name(lookup, m.item)} ({m.item})",
                ]
                for m in result.missing
            ],
        )
    return [ingredients, cost, nutrients, limits, missing, *_diagnosis_tables(result, lookup)]


def _diagnosis_tables(
    result: OptimisationResult, lookup: dict[str, RunNutrient]
) -> list[Table | None]:
    diagnosis: InfeasibilityDiagnosis | None = result.diagnosis
    if diagnosis is None:
        return []
    findings: list[list[Cell]] = [["Finding", text] for text in diagnosis.explanation]
    findings.append(["Total of the minimum inclusions (kg)", Num(diagnosis.total_minimum_kg)])
    findings.append(
        ["Total of the maximum inclusions and quantities (kg)", Num(diagnosis.total_maximum_kg)]
    )
    if diagnosis.batch_problem is not None:
        findings.append(
            ["Batch problem", _BATCH_PROBLEM.get(diagnosis.batch_problem, diagnosis.batch_problem)]
        )
    reach = None
    if diagnosis.nutrient_reach:
        reach = Table(
            "Nutrient reach",
            [
                "Code",
                "Nutrient",
                "Unit",
                "Minimum",
                "Maximum",
                "Lowest reachable",
                "Highest reachable",
                "Minimum out of reach",
                "Maximum out of reach",
            ],
            [
                [
                    r.code,
                    _nutrient_name(lookup, r.code),
                    _nutrient_unit(lookup, r.code),
                    _num(r.minimum),
                    _num(r.maximum),
                    Num(r.attainable_minimum),
                    Num(r.attainable_maximum),
                    _yes_no(r.minimum_unreachable),
                    _yes_no(r.maximum_unreachable),
                ]
                for r in diagnosis.nutrient_reach
            ],
        )
    conflict = None
    if diagnosis.conflict:
        rows: list[list[Cell]] = []
        for c in diagnosis.conflict:
            ref = c.limit
            applies_to = (
                ref.ingredient_name
                if ref.ingredient_name
                else (
                    f"{_nutrient_name(lookup, ref.nutrient_code)} ({ref.nutrient_code})"
                    if ref.nutrient_code
                    else None
                )
            )
            rows.append(
                [
                    _LIMIT_KIND.get(ref.kind, ref.kind),
                    applies_to,
                    Num(ref.value),
                    _num(c.relaxed_to),
                ]
            )
        conflict = Table(
            "Conflicting limits",
            ["Limit", "Applies to", "Value", "Would have to become"],
            rows,
        )
    return [Table("Diagnosis", ["Type", "Text"], findings), reach, conflict]


def run_tables(run: RunDetail) -> list[Table]:
    result = run.result
    lookup = _nutrient_lookup(run.nutrients)
    summary_rows: list[list[Cell]] = [
        ["Run ID", Num(Decimal(run.id))],
        ["Run recorded", _stamp(run.created_at)],
        ["Result", _RUN_STATUS.get(result.status, result.status)],
        ["Solver message", result.message],
        ["Solver", run.solver],
        ["Batch size (kg)", Num(result.batch_kg)],
        ["Currency", run.currency],
        ["Price date", run.price_date.isoformat()],
        ["Specification", _spec_text(run.specification)],
        [
            "Saved as formulation",
            "Not saved" if run.formulation_id is None else f"Formulation {run.formulation_id}",
        ],
    ]
    if result.status == "optimal":
        summary_rows.append(
            [
                "Limits moved inward for whole-gram rounding",
                _yes_no(result.tightened_for_rounding),
            ]
        )
    notes: list[list[Cell]] = [["Warning", text] for text in run.warnings]
    notes.append(["Safety notice", run.notice])
    return _nonempty(
        [
            Table("Summary", ["Item", "Value"], summary_rows),
            *_result_tables(result, lookup, run.currency),
            Table("Notes", ["Type", "Text"], notes),
        ]
    )


def render_run_csv(run: RunDetail) -> str:
    return write_csv(run_tables(run))


def render_run_xlsx(run: RunDetail) -> bytes:
    stamp = run.created_at.astimezone(UTC).replace(tzinfo=None, microsecond=0)
    return write_xlsx(run_tables(run), f"Optimiser run {run.id}", stamp)


# ---- comparison of saved formulations ----


def _label(f: ComparedFormulation) -> str:
    return f"#{f.id} {f.name}"


def comparison_tables(comparison: FormulationComparison) -> list[Table]:
    formulations = comparison.formulations
    labels = [_label(f) for f in formulations]
    cheapest = next((f for f in formulations if f.id == comparison.cheapest_formulation_id), None)
    summary = Table(
        "Summary",
        ["Item", "Value"],
        [
            ["Formulations compared", Num(Decimal(len(formulations)))],
            ["Cheapest formulation", None if cheapest is None else _label(cheapest)],
        ],
    )
    overview = Table(
        "Formulations",
        [
            "Formulation",
            "Method",
            "Nutritional adequacy",
            "Specification",
            "Feeding stage",
            "Batch size (kg)",
            "Currency",
            "Price date",
            "Transport in prices",
            "Total cost",
            "Cost per kg",
            "Cost per 50 kg bag",
            "Cost per 100 kg",
            "Rank",
            "Difference per kg",
            "Difference (%)",
            "Not ranked because",
        ],
        [
            [
                _label(f),
                _METHODS.get(f.method, f.method),
                _ADEQUACY.get(f.adequacy_status, f.adequacy_status),
                f.specification_name,
                f.feeding_stage,
                Num(f.batch_size_kg),
                f.currency,
                f.price_date.isoformat(),
                "Included" if f.transport_included else "Not included",
                _money(f.total_cost),
                _money(f.cost_per_kg),
                _money(f.cost_per_50kg),
                _money(f.cost_per_100kg),
                None if f.rank is None else Num(Decimal(f.rank)),
                _money(f.difference_per_kg),
                _num(f.difference_pct),
                "; ".join(issue.message for issue in f.issues) or None,
            ]
            for f in formulations
        ],
    )
    ingredient_columns = ["Ingredient"]
    for label in labels:
        ingredient_columns += [
            f"{label}: quantity (kg)",
            f"{label}: inclusion (%)",
            f"{label}: price per kg",
        ]
    ingredient_rows: list[list[Cell]] = []
    for line in comparison.ingredients:
        row: list[Cell] = [line.name]
        for entry in line.entries:
            row += (
                [None, None, None]
                if entry is None
                else [Num(entry.quantity_kg), Num(entry.inclusion_pct), _money(entry.price_per_kg)]
            )
        ingredient_rows.append(row)
    ingredients = (
        Table("Ingredients", ingredient_columns, ingredient_rows) if ingredient_rows else None
    )
    nutrient_columns = ["Code", "Nutrient", "Unit"]
    for label in labels:
        nutrient_columns += [
            f"{label}: value",
            f"{label}: minimum",
            f"{label}: maximum",
            f"{label}: status",
        ]
    nutrient_rows: list[list[Cell]] = []
    for nline in comparison.nutrients:
        nrow: list[Cell] = [nline.nutrient_code, nline.nutrient_name, unit_label(nline.unit)]
        for nentry in nline.entries:
            nrow += (
                [None, None, None, None]
                if nentry is None
                else [
                    _num(nentry.value),
                    _num(nentry.minimum),
                    _num(nentry.maximum),
                    status_label(nentry.status),
                ]
            )
        nutrient_rows.append(nrow)
    nutrients = Table("Nutrients", nutrient_columns, nutrient_rows) if nutrient_rows else None
    notes: list[list[Cell]] = [["Note", text] for text in comparison.notes]
    notes.append(["Safety notice", comparison.notice])
    return _nonempty(
        [summary, overview, ingredients, nutrients, Table("Notes", ["Type", "Text"], notes)]
    )


def render_comparison_csv(comparison: FormulationComparison) -> str:
    return write_csv(comparison_tables(comparison))


def render_comparison_xlsx(comparison: FormulationComparison) -> bytes:
    return write_xlsx(comparison_tables(comparison), "Formulation comparison", _NO_DATE)


# ---- sensitivity analysis ----


def _outcome_status(outcome: ScenarioOutcome) -> str:
    return _RUN_STATUS.get(outcome.result.status, outcome.result.status)


def sensitivity_tables(analysis: SensitivityResponse) -> list[Table]:
    lookup = _nutrient_lookup(analysis.nutrients)
    outcomes = [analysis.base, *analysis.scenarios]
    summary = Table(
        "Summary",
        ["Item", "Value"],
        [
            [
                "Base problem",
                "Typed in" if analysis.run_id is None else f"Optimiser run {analysis.run_id}",
            ],
            ["Scenarios", Num(Decimal(len(analysis.scenarios)))],
            ["Currency", analysis.currency],
            ["Price date", analysis.price_date.isoformat()],
            ["Transport in prices", "Included" if analysis.include_transport else "Not included"],
            ["Specification", _spec_text(analysis.specification)],
            ["Batch size (kg)", Num(analysis.base.result.batch_kg)],
        ],
    )
    cost_label = f"({analysis.currency})"
    overview_rows: list[list[Cell]] = []
    for o in outcomes:
        c = o.comparison
        overview_rows.append(
            [
                o.name,
                "; ".join(o.changes) or None,
                _outcome_status(o),
                _money(o.result.cost_per_kg),
                _money(o.result.cost_per_50kg),
                _money(o.result.cost_per_100kg),
                _money(o.result.total_cost),
                None if c is None else _money(c.cost_per_kg_change),
                None if c is None else _num(c.cost_per_kg_change_pct),
                None if c is None else _money(c.cost_per_50kg_change),
                None if c is None else _money(c.cost_per_100kg_change),
                None if c is None else _money(c.total_cost_change),
                None if c is None else _yes_no(c.mix_changed),
                o.not_compared_reason,
            ]
        )
    overview = Table(
        "Scenarios",
        [
            "Scenario",
            "Changes",
            "Result",
            f"Cost per kg {cost_label}",
            f"Cost per 50 kg bag {cost_label}",
            f"Cost per 100 kg {cost_label}",
            f"Total cost of the batch {cost_label}",
            f"Change in cost per kg {cost_label}",
            "Change in cost per kg (%)",
            f"Change per 50 kg bag {cost_label}",
            f"Change per 100 kg {cost_label}",
            f"Change in batch cost {cost_label}",
            "Mix changed",
            "Not compared because",
        ],
        overview_rows,
    )
    mix_rows: list[list[Cell]] = [
        [o.name, i.name, Num(i.quantity_kg), Num(i.inclusion_pct), _money(i.cost)]
        for o in outcomes
        for i in o.result.ingredients
    ]
    mixes = (
        Table(
            "Mixes",
            ["Scenario", "Ingredient", "Quantity (kg)", "Inclusion (%)", f"Cost {cost_label}"],
            mix_rows,
        )
        if mix_rows
        else None
    )
    shift_rows: list[list[Cell]] = [
        [
            o.name,
            s.name,
            Num(s.base_kg),
            Num(s.scenario_kg),
            Num(s.change_kg),
            Num(s.base_pct),
            Num(s.scenario_pct),
            Num(s.change_pct_points),
            _SHIFT.get(s.status, s.status),
        ]
        for o in analysis.scenarios
        if o.comparison is not None
        for s in o.comparison.ingredients
    ]
    shifts = (
        Table(
            "Ingredient changes",
            [
                "Scenario",
                "Ingredient",
                "Base quantity (kg)",
                "Scenario quantity (kg)",
                "Change (kg)",
                "Base inclusion (%)",
                "Scenario inclusion (%)",
                "Change (percentage points)",
                "Status",
            ],
            shift_rows,
        )
        if shift_rows
        else None
    )
    nutrient_rows: list[list[Cell]] = [
        [
            o.name,
            m.code,
            _nutrient_name(lookup, m.code),
            _nutrient_unit(lookup, m.code),
            Num(m.value),
            _num(m.minimum),
            _num(m.maximum),
        ]
        for o in outcomes
        for m in o.result.nutrient_margins
    ]
    nutrients = (
        Table(
            "Nutrients",
            ["Scenario", "Code", "Nutrient", "Unit", "Value", "Minimum", "Maximum"],
            nutrient_rows,
        )
        if nutrient_rows
        else None
    )
    notes: list[list[Cell]] = [["Warning", text] for text in analysis.warnings]
    notes += [
        ["Scenario warning", f"{o.name}: {text}"] for o in analysis.scenarios for text in o.warnings
    ]
    notes += [["Note", text] for text in analysis.notes]
    notes.append(["Safety notice", analysis.notice])
    return _nonempty(
        [summary, overview, mixes, shifts, nutrients, Table("Notes", ["Type", "Text"], notes)]
    )


def render_sensitivity_csv(analysis: SensitivityResponse) -> str:
    return write_csv(sensitivity_tables(analysis))


def render_sensitivity_xlsx(analysis: SensitivityResponse) -> bytes:
    return write_xlsx(sensitivity_tables(analysis), "Sensitivity analysis", _NO_DATE)
