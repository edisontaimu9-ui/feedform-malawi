"""Infeasibility diagnosis (7D). All ingredient values and prices are invented test data."""

import random
from decimal import Decimal as D
from types import SimpleNamespace
from typing import Any

import pytest
from scipy.optimize import linprog as real_linprog

from app.domain.formulation import Target
from app.domain.optimisation import (
    InfeasibilityDiagnosis,
    LimitRef,
    OptimisationResult,
    OptimiserIngredient,
    optimise_least_cost,
)
from app.domain.optimisation import diagnosis as diagnosis_module
from app.domain.optimisation import engine as engine_module


def ing(
    key: str,
    price: str,
    cp: str | None = None,
    me: str | None = None,
    **limits: D,
) -> OptimiserIngredient:
    nutrients = {}
    if cp is not None:
        nutrients["cp"] = D(cp)
    if me is not None:
        nutrients["me"] = D(me)
    return OptimiserIngredient(key, key.title(), D(price), nutrients, **limits)


def diagnose_run(
    batch: int, mix: list[OptimiserIngredient], targets: dict[str, Target]
) -> InfeasibilityDiagnosis:
    result = optimise_least_cost(batch, mix, targets)
    assert result.status == "infeasible"
    assert result.diagnosis is not None
    return result.diagnosis


def kinds(d: InfeasibilityDiagnosis) -> set[tuple[str, str | None]]:
    return {(c.limit.kind, c.limit.nutrient_code or c.limit.ingredient_key) for c in d.conflict}


def relaxed(d: InfeasibilityDiagnosis, kind: str, who: str) -> D | None:
    for c in d.conflict:
        if c.limit.kind == kind and (c.limit.nutrient_code or c.limit.ingredient_key) == who:
            return c.relaxed_to
    raise AssertionError(f"{kind} {who} not in the conflict")


# ---------- nutrient limit that the ingredient limits make unreachable ----------


def test_unreachable_minimum_names_the_nutrient_and_the_cap_behind_it() -> None:
    # Soya (46 % CP) is capped at 10 %: the best CP is 0.9 * 9 + 0.1 * 46 = 12.7.
    mix = [ing("maize", "1", "9"), ing("soya", "3", "46", max_inclusion_pct=D(10))]
    d = diagnose_run(100, mix, {"cp": Target(minimum=D(30))})
    assert d.batch_problem is None
    (reach,) = d.nutrient_reach
    assert reach.code == "cp" and reach.minimum_unreachable and not reach.maximum_unreachable
    assert reach.attainable_maximum == D("12.7") and reach.attainable_minimum == D(9)
    assert kinds(d) == {("nutrient_minimum", "cp"), ("maximum_inclusion", "soya")}


def test_single_limit_changes_are_exact_and_actually_work() -> None:
    mix = [ing("maize", "1", "9"), ing("soya", "3", "46", max_inclusion_pct=D(10))]
    target = {"cp": Target(minimum=D(30))}
    d = diagnose_run(100, mix, target)
    # CP 12.7 is the best possible; soya needs 21/37 of 100 kg = 56.756.. kg, so 56.757 kg.
    assert relaxed(d, "nutrient_minimum", "cp") == D("12.7")
    assert relaxed(d, "maximum_inclusion", "soya") == D("56.757")

    # The suggested soya cap really gives a mix; the suggested CP minimum does too.
    new_mix = [ing("maize", "1", "9"), ing("soya", "3", "46", max_inclusion_pct=D("56.757"))]
    assert optimise_least_cost(100, new_mix, target).status != "infeasible"
    assert optimise_least_cost(100, mix, {"cp": Target(minimum=D("12.7"))}).status != "infeasible"
    # One gram less than the suggested cap does not.
    short = [ing("maize", "1", "9"), ing("soya", "3", "46", max_inclusion_pct=D("56.756"))]
    assert optimise_least_cost(100, short, target).status == "infeasible"


def test_unreachable_maximum() -> None:
    mix = [ing("maize", "1", "9"), ing("soya", "3", "46")]
    d = diagnose_run(100, mix, {"cp": Target(maximum=D(5))})
    (reach,) = d.nutrient_reach
    assert reach.maximum_unreachable and not reach.minimum_unreachable
    assert reach.attainable_minimum == D(9)
    assert kinds(d) == {("nutrient_maximum", "cp")}
    assert relaxed(d, "nutrient_maximum", "cp") == D(9)


def test_explanation_is_plain_sentences_with_the_numbers() -> None:
    mix = [ing("maize", "1", "9"), ing("soya", "3", "46", max_inclusion_pct=D(10))]
    text = " ".join(diagnose_run(100, mix, {"cp": Target(minimum=D(30))}).explanation)
    assert "cp: the minimum of 30 cannot be reached" in text
    assert "12.7" in text and "Soya" in text and "56.757" in text
    assert "10% of the batch" in text


# ---------- two nutrient limits that cannot both be met ----------


def test_two_nutrient_minimums_in_conflict_with_no_ingredient_limits() -> None:
    # CP >= 20 needs soya >= 11/37; ME >= 3200 needs soya <= 1/8. Each is reachable alone.
    mix = [ing("maize", "1", "9", "3300"), ing("soya", "3", "46", "2500")]
    d = diagnose_run(100, mix, {"cp": Target(minimum=D(20)), "me": Target(minimum=D(3200))})
    assert all(not r.minimum_unreachable for r in d.nutrient_reach)
    assert kinds(d) == {("nutrient_minimum", "cp"), ("nutrient_minimum", "me")}
    assert relaxed(d, "nutrient_minimum", "cp") == D("13.625")
    me = relaxed(d, "nutrient_minimum", "me")
    assert me is not None and D("3062.1") <= me <= D("3062.17")  # 3300 - 800 * 11/37


def test_ingredient_minimum_against_nutrient_maximum() -> None:
    # Oil forced to 20 % pushes ME to 4240; the ME limit is 4000.
    mix = [ing("maize", "1", None, "3300"), ing("oil", "5", None, "8000", min_inclusion_pct=D(20))]
    d = diagnose_run(100, mix, {"me": Target(maximum=D(4000))})
    assert kinds(d) == {("minimum_inclusion", "oil"), ("nutrient_maximum", "me")}
    assert relaxed(d, "nutrient_maximum", "me") == D(4240)
    # Oil at 700/4700 of 100 kg = 14.893.. kg; the cap must fall to a whole gram below that.
    assert relaxed(d, "minimum_inclusion", "oil") == D("14.893")


# ---------- the batch cannot be made up ----------


def test_minimums_that_exceed_the_batch() -> None:
    mix = [ing("a", "1", min_inclusion_pct=D(60)), ing("b", "1", min_inclusion_pct=D(60))]
    d = diagnose_run(100, mix, {})
    assert d.batch_problem == "minimums_exceed_batch" and d.total_minimum_kg == 120
    assert d.nutrient_reach == ()
    assert kinds(d) == {("minimum_inclusion", "a"), ("minimum_inclusion", "b")}
    assert relaxed(d, "minimum_inclusion", "a") == D(40)
    assert d.explanation[0].startswith("The minimum inclusions add up to 120 kg")


def test_limits_that_cannot_fill_the_batch() -> None:
    mix = [ing("a", "1", available_kg=D(30)), ing("b", "1", available_kg=D(20))]
    d = diagnose_run(100, mix, {})
    assert d.batch_problem == "cannot_fill_batch" and d.total_maximum_kg == 50
    assert relaxed(d, "available_quantity", "a") == D(80)
    assert "less than the 100 kg batch" in d.explanation[0]


def test_percentages_use_the_batch_size() -> None:
    mix = [ing("a", "1", max_inclusion_pct=D(30)), ing("b", "1", max_inclusion_pct=D(30))]
    d = diagnose_run(250, mix, {})  # 75 kg + 75 kg of a 250 kg batch
    assert d.batch_problem == "cannot_fill_batch" and d.total_maximum_kg == 150
    assert relaxed(d, "maximum_inclusion", "a") == D(175)
    assert "(75 kg, 30% of the batch)" in " ".join(d.explanation)


# ---------- caps, ties and the other cap ----------


def test_available_quantity_is_named_when_it_is_the_tighter_cap() -> None:
    mix = [
        ing("maize", "1", "9"),
        ing("soya", "3", "46", max_inclusion_pct=D(40), available_kg=D(10)),
    ]
    d = diagnose_run(100, mix, {"cp": Target(minimum=D(30))})
    assert ("available_quantity", "soya") in kinds(d)
    # Lifting the availability stops at the 40 % cap; 40 kg is not enough for CP 30 (56.757 kg),
    # so no single change to the available quantity fixes it.
    assert relaxed(d, "available_quantity", "soya") is None


def test_available_quantity_lifts_to_the_inclusion_cap_when_that_is_enough() -> None:
    mix = [
        ing("maize", "1", "9"),
        ing("soya", "3", "46", max_inclusion_pct=D(80), available_kg=D(10)),
    ]
    d = diagnose_run(100, mix, {"cp": Target(minimum=D(30))})
    assert relaxed(d, "available_quantity", "soya") == D("56.757")


def test_equal_caps_are_blamed_but_no_single_change_is_offered() -> None:
    # 10 % of 100 kg and 10 kg available are the same cap: relaxing one does nothing while the
    # other stands, so the soya limit is named but has no single-change value.
    mix = [
        ing("maize", "1", "9"),
        ing("soya", "3", "46", max_inclusion_pct=D(10), available_kg=D(10)),
    ]
    d = diagnose_run(100, mix, {"cp": Target(minimum=D(30))})
    assert ("available_quantity", "soya") in kinds(d)
    assert relaxed(d, "available_quantity", "soya") is None
    assert relaxed(d, "nutrient_minimum", "cp") == D("12.7")
    assert "not enough on its own" not in " ".join(d.explanation)  # the CP limit still helps


def test_unusable_ingredient_that_would_fix_it_is_named() -> None:
    mix = [ing("maize", "1", "9"), ing("soya", "3", "46", max_inclusion_pct=D(0))]
    d = diagnose_run(100, mix, {"cp": Target(minimum=D(20))})
    assert ("maximum_inclusion", "soya") in kinds(d)
    assert relaxed(d, "maximum_inclusion", "soya") == D("29.730")  # 1100/37 = 29.7297.. kg


# ---------- more than one conflict ----------


def test_no_single_change_is_enough_when_there_are_two_conflicts() -> None:
    # CP 60 and ME 9000 are both beyond reach. The diagnosis finds one conflict (ME), and says
    # that changing it alone does not help because the CP limit still cannot be met.
    mix = [ing("maize", "1", "9", "3300"), ing("oil", "5", "0", "8000")]
    d = diagnose_run(100, mix, {"cp": Target(minimum=D(60)), "me": Target(minimum=D(9000))})
    assert [r.code for r in d.nutrient_reach if r.minimum_unreachable] == ["cp", "me"]
    assert kinds(d) == {("nutrient_minimum", "me")}
    assert d.conflict[0].relaxed_to is None
    assert "not enough on its own" in " ".join(d.explanation)


# ---------- behaviour around the diagnosis ----------


def test_only_infeasible_results_carry_a_diagnosis() -> None:
    mix = [ing("maize", "1", "9"), ing("soya", "3", "46")]
    r = optimise_least_cost(100, mix, {"cp": Target(minimum=D(20))})
    assert r.status == "optimal" and r.diagnosis is None
    missing = optimise_least_cost(
        100, [ing("maize", "1"), ing("soya", "3", "46")], {"cp": Target(minimum=D(20))}
    )
    assert missing.status == "missing_data" and missing.diagnosis is None


def test_diagnosis_does_not_depend_on_input_order() -> None:
    mix = [
        ing("maize", "1", "9", "3300"),
        ing("soya", "3", "46", "2500", max_inclusion_pct=D(30)),
        ing("oil", "5", "0", "8000", max_inclusion_pct=D(6)),
        ing("bran", "0.5", "14", "1800", min_inclusion_pct=D(5)),
    ]
    targets = {"cp": Target(minimum=D(26)), "me": Target(minimum=D(3300))}
    first = diagnose_run(100, mix, targets)
    for seed in range(5):
        shuffled = mix[:]
        random.Random(seed).shuffle(shuffled)
        assert diagnose_run(100, shuffled, targets) == first


def test_unexpected_solver_answer_gives_no_diagnosis_not_a_guess(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def trouble(*a: Any, **k: Any) -> Any:
        return SimpleNamespace(status=4, x=None, fun=None, message="numerical difficulties")

    monkeypatch.setattr(diagnosis_module, "linprog", trouble)
    mix = [ing("maize", "1", "9"), ing("soya", "3", "46", max_inclusion_pct=D(10))]
    r = optimise_least_cost(100, mix, {"cp": Target(minimum=D(30))})
    assert r.status == "infeasible" and r.diagnosis is None
    assert r.message.endswith("The reason could not be worked out.")


def test_diagnosis_that_disagrees_with_the_optimiser_is_withheld(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # If the diagnosis's own solve finds the problem feasible, something is inconsistent.
    real = real_linprog

    def feasible(*a: Any, **k: Any) -> Any:
        res = real(*a, **k)
        return SimpleNamespace(status=0, x=res.x, fun=0.0, message="ok")

    monkeypatch.setattr(diagnosis_module, "linprog", feasible)
    mix = [ing("maize", "1", "9"), ing("soya", "3", "46", max_inclusion_pct=D(10))]
    assert optimise_least_cost(100, mix, {"cp": Target(minimum=D(30))}).diagnosis is None


def test_a_suggestion_that_does_not_check_out_is_withheld(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # `_set` applies a suggested value for its check. If it silently does nothing, the check
    # fails every time, so every suggestion must come back as None, never unverified.
    monkeypatch.setattr(diagnosis_module, "_set", lambda *a, **k: None)
    mix = [ing("maize", "1", "9"), ing("soya", "3", "46", max_inclusion_pct=D(10))]
    d = diagnose_run(100, mix, {"cp": Target(minimum=D(30))})
    assert kinds(d) == {("nutrient_minimum", "cp"), ("maximum_inclusion", "soya")}
    assert all(c.relaxed_to is None for c in d.conflict)
    assert "not enough on its own" in " ".join(d.explanation)


def test_suggestion_steps_never_go_past_the_batch_or_below_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # With every check failing (`_set` does nothing), the search for a working value must stop
    # at the edges: a cap above the whole batch, or a minimum below zero, is meaningless.
    monkeypatch.setattr(diagnosis_module, "_set", lambda *a, **k: None)
    # CP 46 needs all soya: the cap would have to reach 100 kg, then 100.001 kg.
    mix = [ing("maize", "1", "9"), ing("soya", "3", "46", max_inclusion_pct=D(10))]
    d = diagnose_run(100, mix, {"cp": Target(minimum=D(46))})
    assert relaxed(d, "maximum_inclusion", "soya") is None
    # ME 3300 needs no oil at all: the minimum would have to reach 0 kg, then -0.001 kg.
    mix = [ing("maize", "1", None, "3300"), ing("oil", "5", None, "8000", min_inclusion_pct=D(20))]
    d = diagnose_run(100, mix, {"me": Target(maximum=D(3300))})
    assert relaxed(d, "minimum_inclusion", "oil") is None


def test_diagnosis_steps_report_trouble_instead_of_guessing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mix = [ing("maize", "1", "9"), ing("soya", "3", "46", max_inclusion_pct=D(10))]
    targets = {"cp": Target(minimum=D(30))}
    batch, items, clean = engine_module._validate(100, mix, targets)
    # The ingredient limits alone always have a solution; if the solver says otherwise, stop.
    monkeypatch.setattr(diagnosis_module, "_run", lambda *a, **k: (None, 1.0))
    with pytest.raises(diagnosis_module._SolverTrouble):
        diagnosis_module._reach(items, batch, clean)
    # A conflict with nothing in it would explain nothing: no diagnosis.
    monkeypatch.undo()
    monkeypatch.setattr(diagnosis_module, "_conflict", lambda *a, **k: [])
    assert diagnosis_module.diagnose(items, batch, clean) is None


# ---------- property sweep: the conflict is irreducible and suggestions work ----------


def _random_problem(
    rng: random.Random,
) -> tuple[list[OptimiserIngredient], dict[str, Target]]:
    count = rng.randint(2, 5)
    mix: list[OptimiserIngredient] = []
    for n in range(count):
        limits: dict[str, D] = {}
        roll = rng.random()
        if roll < 0.35:
            limits["max_inclusion_pct"] = D(rng.randint(5, 60))
        elif roll < 0.5:
            limits["available_kg"] = D(rng.randint(5, 60)) + D("0.5")
        if rng.random() < 0.2:
            ceiling = min(
                limits.get("max_inclusion_pct", D(100)), limits.get("available_kg", D(100))
            )
            limits["min_inclusion_pct"] = D(rng.randint(1, 25)).min(ceiling - 1)
        mix.append(
            ing(
                f"i{n}",
                str(rng.randint(1, 9)),
                str(rng.randint(0, 46)),
                str(rng.randint(1500, 8000)),
                **limits,
            )
        )
    targets: dict[str, Target] = {}
    if rng.random() < 0.9:
        targets["cp"] = Target(minimum=D(rng.randint(10, 45)))
    if rng.random() < 0.9:
        targets["me"] = Target(
            minimum=D(rng.randint(2500, 7500)),
            maximum=D(rng.randint(3000, 8000)) if rng.random() < 0.4 else None,
        )
        low, high = targets["me"].minimum, targets["me"].maximum
        if low is not None and high is not None and low > high:
            targets["me"] = Target(minimum=high, maximum=low)
    return mix, targets


def _keep_only(
    mix: list[OptimiserIngredient],
    targets: dict[str, Target],
    kept: list[LimitRef],
) -> tuple[list[OptimiserIngredient], dict[str, Target]]:
    """The same problem with every limit that is not in `kept` removed (batch is 100 kg, so a
    quantity in kg is also a percentage)."""
    by_key = {i.key: i for i in mix}
    new_mix: list[OptimiserIngredient] = []
    for i in mix:
        mine = [k for k in kept if k.ingredient_key == i.key]
        has = {k.kind for k in mine}
        new_mix.append(
            OptimiserIngredient(
                i.key,
                i.name,
                i.price_per_kg,
                i.nutrients,
                min_inclusion_pct=by_key[i.key].min_inclusion_pct
                if "minimum_inclusion" in has
                else None,
                max_inclusion_pct=by_key[i.key].max_inclusion_pct
                if "maximum_inclusion" in has
                else None,
                available_kg=by_key[i.key].available_kg if "available_quantity" in has else None,
            )
        )
    new_targets: dict[str, Target] = {}
    for code, target in targets.items():
        low = any(k.kind == "nutrient_minimum" and k.nutrient_code == code for k in kept)
        high = any(k.kind == "nutrient_maximum" and k.nutrient_code == code for k in kept)
        if low or high:
            new_targets[code] = Target(
                target.minimum if low else None, target.maximum if high else None
            )
    return new_mix, new_targets


def test_random_problems_conflict_is_irreducible_and_suggestions_work() -> None:
    rng = random.Random(70_004)  # fixed seed: the sweep is repeatable
    infeasible = 0
    suggestions = 0
    for _ in range(300):
        mix, targets = _random_problem(rng)
        result: OptimisationResult = optimise_least_cost(100, mix, targets)
        if result.status != "infeasible":
            continue
        infeasible += 1
        d = result.diagnosis
        assert d is not None
        refs = [c.limit for c in d.conflict]
        assert refs

        # 1. The limits in the conflict are infeasible with every other limit removed...
        sub_mix, sub_targets = _keep_only(mix, targets, refs)
        assert optimise_least_cost(100, sub_mix, sub_targets).status == "infeasible"
        # 2. ...and dropping any one of them makes that possible (irreducible).
        for n in range(len(refs)):
            rest = refs[:n] + refs[n + 1 :]
            sub_mix, sub_targets = _keep_only(mix, targets, rest)
            assert optimise_least_cost(100, sub_mix, sub_targets).status != "infeasible"

        # 3. Every suggested value really removes infeasibility when applied alone.
        for c in d.conflict:
            if c.relaxed_to is None:
                continue
            suggestions += 1
            ref = c.limit
            new_mix = list(mix)
            new_targets = dict(targets)
            if ref.ingredient_key is not None:
                pos = next(p for p, i in enumerate(mix) if i.key == ref.ingredient_key)
                old = mix[pos]
                if ref.kind == "minimum_inclusion":
                    changes = {"min_inclusion_pct": c.relaxed_to}
                elif ref.kind == "maximum_inclusion":
                    changes = {"max_inclusion_pct": c.relaxed_to}
                else:
                    changes = {"available_kg": c.relaxed_to}
                fields = {
                    "min_inclusion_pct": old.min_inclusion_pct,
                    "max_inclusion_pct": old.max_inclusion_pct,
                    "available_kg": old.available_kg,
                    **changes,
                }
                new_mix[pos] = OptimiserIngredient(
                    old.key, old.name, old.price_per_kg, old.nutrients, **fields
                )
            else:
                assert ref.nutrient_code is not None
                old_t = targets[ref.nutrient_code]
                new_targets[ref.nutrient_code] = (
                    Target(c.relaxed_to, old_t.maximum)
                    if ref.kind == "nutrient_minimum"
                    else Target(old_t.minimum, c.relaxed_to)
                )
            assert optimise_least_cost(100, new_mix, new_targets).status != "infeasible"
    assert infeasible >= 100 and suggestions >= 100


def test_a_suggested_change_comes_with_the_whole_gram_note() -> None:
    from app.domain.optimisation.diagnosis import ROOM_NOTE

    mix = [ing("maize", "500", cp="9"), ing("soya", "1200", cp="44")]
    d = diagnose_run(100, mix, {"cp": Target(minimum=D(50))})
    assert any(c.relaxed_to is not None for c in d.conflict)
    assert d.explanation[-1] == ROOM_NOTE

    assert "whole grams" in ROOM_NOTE and "more room" in ROOM_NOTE
