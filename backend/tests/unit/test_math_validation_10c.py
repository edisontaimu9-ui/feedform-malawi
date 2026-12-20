"""Phase 10C: mathematical validation of the calculation and optimisation engines.

The engines are checked against an *independent* oracle that shares no code with them:

- Nutrient and cost totals are recomputed with `fractions.Fraction` (exact rational
  arithmetic) and compared with the engine's `Decimal` results.
- The least-cost optimiser is compared with an exact linear-programming oracle that
  enumerates every vertex of the feasible region with rational arithmetic (the optimum of a
  bounded linear programme always lies on a vertex). The engine's solver (HiGHS, in floating
  point) is not used by the oracle at all.
- Infeasibility diagnoses are replayed through the oracle: the reported conflict must be
  infeasible, dropping any one member must make it feasible, and every suggested relaxed
  value must really give a feasible problem.

All data here is invented, seeded and reproducible.
"""

import itertools
import random
from collections.abc import Iterable
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction

import pytest

from app.domain.formulation import Target, evaluate_formulation
from app.domain.nutrition import (
    IngredientInput,
    analyse_formulation,
    kcal_per_kg_to_mj_per_kg,
    mj_per_kg_to_kcal_per_kg,
    round_half_up,
)
from app.domain.optimisation import (
    LimitRef,
    OptimisationResult,
    OptimiserIngredient,
    optimise_least_cost,
)

D = Decimal


def fr(value: object) -> Fraction:
    """Exact fraction from a Decimal, int or decimal string (never via float)."""
    return Fraction(str(value))


def fsum(items: Iterable[Fraction]) -> Fraction:
    return sum(items, Fraction(0))


def dec(value: Decimal | None) -> Decimal:
    assert value is not None
    return value


Solved = list[tuple[int, list[OptimiserIngredient], dict[str, Target], OptimisationResult]]


# --------------------------------------------------------------------------------------
# Exact rational linear-programming oracle
# --------------------------------------------------------------------------------------


@dataclass
class Spec:
    """A least-cost problem in exact fractions. Quantities are in kg."""

    batch: Fraction
    keys: list[str]
    price: list[Fraction]
    nut: list[dict[str, Fraction]]
    lo: list[Fraction]
    incl: list[Fraction]
    avail: list[Fraction | None]
    targets: dict[str, tuple[Fraction | None, Fraction | None]]

    def copy(self) -> "Spec":
        return Spec(
            self.batch,
            list(self.keys),
            list(self.price),
            [dict(n) for n in self.nut],
            list(self.lo),
            list(self.incl),
            list(self.avail),
            dict(self.targets),
        )

    def upper(self, i: int) -> Fraction:
        a = self.avail[i]
        return self.incl[i] if a is None else min(self.incl[i], a)


def spec_from_inputs(
    batch: Decimal, ings: list[OptimiserIngredient], targets: dict[str, Target]
) -> Spec:
    b = fr(batch)
    ordered = sorted(ings, key=lambda i: i.key)
    return Spec(
        batch=b,
        keys=[i.key for i in ordered],
        price=[fr(i.price_per_kg or 0) for i in ordered],
        nut=[{c: fr(v) for c, v in i.nutrients.items()} for i in ordered],
        lo=[b * fr(i.min_inclusion_pct or 0) / 100 for i in ordered],
        incl=[
            b * fr(100 if i.max_inclusion_pct is None else i.max_inclusion_pct) / 100
            for i in ordered
        ],
        avail=[None if i.available_kg is None else fr(i.available_kg) for i in ordered],
        targets={
            c: (
                None if t.minimum is None else fr(t.minimum),
                None if t.maximum is None else fr(t.maximum),
            )
            for c, t in targets.items()
        },
    )


def _solve_square(a: list[list[Fraction]], b: list[Fraction]) -> list[Fraction] | None:
    """Gaussian elimination in exact arithmetic; None if the matrix is singular."""
    n = len(a)
    m = [row[:] + [rhs] for row, rhs in zip(a, b, strict=True)]
    for col in range(n):
        pivot = next((r for r in range(col, n) if m[r][col] != 0), None)
        if pivot is None:
            return None
        m[col], m[pivot] = m[pivot], m[col]
        inv = 1 / m[col][col]
        m[col] = [v * inv for v in m[col]]
        for r in range(n):
            if r != col and m[r][col] != 0:
                factor = m[r][col]
                m[r] = [rv - factor * cv for rv, cv in zip(m[r], m[col], strict=True)]
    return [m[r][n] for r in range(n)]


def oracle_optimum(spec: Spec) -> Fraction | None:
    """Exact minimum cost (total, in money), or None if no mix exists.

    Variables are quantities in kg. Constraints are all of the form row . x <= rhs, plus the
    equality sum(x) = batch. A vertex is where n-1 inequalities are tight together with the
    equality; the cheapest feasible vertex is the optimum.
    """
    n = len(spec.keys)
    cons: list[tuple[list[Fraction], Fraction]] = []
    for i in range(n):
        e = [Fraction(0)] * n
        e[i] = Fraction(-1)
        cons.append((e, -spec.lo[i]))
        f = [Fraction(0)] * n
        f[i] = Fraction(1)
        cons.append((f, spec.upper(i)))
    for code, (mn, mx) in spec.targets.items():
        row = [spec.nut[i].get(code, Fraction(0)) for i in range(n)]
        # nutrient value = sum(q_i v_i) / batch, so the limit is on sum(q_i v_i)
        if mn is not None:
            cons.append(([-v for v in row], -mn * spec.batch))
        if mx is not None:
            cons.append((row, mx * spec.batch))
    ones = [Fraction(1)] * n
    best: Fraction | None = None
    for combo in itertools.combinations(range(len(cons)), n - 1):
        x = _solve_square(
            [ones] + [cons[c][0] for c in combo], [spec.batch] + [cons[c][1] for c in combo]
        )
        if x is None:
            continue
        if all(fsum(a * v for a, v in zip(row, x, strict=True)) <= rhs for row, rhs in cons):
            cost = fsum(p * v for p, v in zip(spec.price, x, strict=True))
            if best is None or cost < best:
                best = cost
    return best


# --------------------------------------------------------------------------------------
# Random but reproducible problems
# --------------------------------------------------------------------------------------

BATCH = D("1000")


def random_problem(
    seed: int,
) -> tuple[list[OptimiserIngredient], dict[str, Target]]:
    rng = random.Random(seed)
    n = rng.randint(2, 5)
    ings: list[OptimiserIngredient] = []
    for i in range(n):
        lo_pct = D(rng.choice([0, 0, 0, 0, 2, 5, 10]))
        hi_pct = D(rng.randint(20, 100))
        if lo_pct > hi_pct:
            lo_pct = D(0)
        avail: Decimal | None = None
        if rng.random() < 0.25:
            avail = max(D(rng.randint(50, 900)), lo_pct * BATCH / 100)
        ings.append(
            OptimiserIngredient(
                key=f"i{i}",
                name=f"Ingredient {i}",
                price_per_kg=D(rng.randint(100, 900)),
                nutrients={
                    "cp": D(rng.randint(0, 5000)) / 100,
                    "me": D(rng.randint(1000, 3500)),
                },
                min_inclusion_pct=lo_pct,
                max_inclusion_pct=hi_pct,
                available_kg=avail,
            )
        )
    cps = [i.nutrients["cp"] for i in ings]
    mes = [i.nutrients["me"] for i in ings]
    targets: dict[str, Target] = {}
    targets["cp"] = Target(
        minimum=(min(cps) + (max(cps) - min(cps)) * D(rng.randint(30, 105)) / 100).quantize(
            D("0.01")
        ),
        maximum=None,
    )
    if rng.random() < 0.7:
        low = (min(mes) + (max(mes) - min(mes)) * D(rng.randint(10, 90)) / 100).quantize(D("1"))
        high = low + D(rng.randint(100, 800))
        targets["me"] = Target(minimum=low, maximum=high)
    return ings, targets


SEEDS = range(400)


@pytest.fixture(scope="module")
def solved() -> Solved:
    out: Solved = []
    for seed in SEEDS:
        ings, targets = random_problem(seed)
        out.append((seed, ings, targets, optimise_least_cost(BATCH, ings, targets)))
    return out


# --------------------------------------------------------------------------------------
# 1. Optimiser against the exact oracle
# --------------------------------------------------------------------------------------


def test_generator_covers_feasible_and_infeasible(solved: Solved) -> None:
    statuses = [r.status for *_, r in solved]
    assert statuses.count("optimal") >= 100
    assert statuses.count("infeasible") >= 50
    # None of the other outcomes may appear on ordinary 1,000 kg problems.
    assert {s for s in statuses} <= {"optimal", "infeasible"}, {
        s: statuses.count(s) for s in set(statuses)
    }


def test_status_agrees_with_exact_oracle(solved: Solved) -> None:
    wrong = []
    for seed, ings, targets, result in solved:
        exact = oracle_optimum(spec_from_inputs(BATCH, ings, targets))
        expected = "infeasible" if exact is None else "optimal"
        if result.status != expected:
            wrong.append((seed, expected, result.status))
    assert wrong == []


def test_optimal_cost_is_never_below_the_true_minimum_and_close_to_it(solved: Solved) -> None:
    """A whole-gram mix that meets every limit cannot be cheaper than the exact optimum, and
    rounding to the gram may add at most (sum of prices) x 0.001 kg of cost (more when the
    limits had to be moved inward, still under 0.5%)."""
    too_cheap, too_dear = [], []
    for seed, ings, targets, result in solved:
        if result.status != "optimal":
            continue
        spec = spec_from_inputs(BATCH, ings, targets)
        exact = oracle_optimum(spec)
        assert exact is not None
        got = fr(result.total_cost)
        if got < exact:
            too_cheap.append((seed, float(exact), float(got)))
        allowance = fsum(spec.price) * Fraction(1, 1000)
        if result.tightened_for_rounding:
            allowance = max(allowance, exact * Fraction(5, 1000))
        if got - exact > allowance:
            too_dear.append((seed, float(exact), float(got), float(allowance)))
    assert too_cheap == []
    assert too_dear == []


def test_every_optimal_mix_is_valid_by_independent_exact_check(solved: Solved) -> None:
    problems = []
    for seed, ings, targets, result in solved:
        if result.status != "optimal":
            continue
        by_key = {i.key: i for i in ings}
        qty = {r.key: fr(r.quantity_kg) for r in result.ingredients}
        if fsum(qty.values()) != fr(BATCH):
            problems.append((seed, "batch total"))
        for key, q in qty.items():
            ing = by_key[key]
            if q < 0 or q * 1000 != int(q * 1000):
                problems.append((seed, f"{key} not whole grams"))
            lo = fr(BATCH) * fr(ing.min_inclusion_pct or 0) / 100
            hi = fr(BATCH) * fr(ing.max_inclusion_pct or 100) / 100
            if ing.available_kg is not None:
                hi = min(hi, fr(ing.available_kg))
            if not lo <= q <= hi:
                problems.append((seed, f"{key} outside inclusion limits"))
        for code, t in targets.items():
            value = fsum(qty[k] * fr(by_key[k].nutrients[code]) for k in qty) / fr(BATCH)
            if t.minimum is not None and value < fr(t.minimum):
                problems.append((seed, f"{code} below minimum"))
            if t.maximum is not None and value > fr(t.maximum):
                problems.append((seed, f"{code} above maximum"))
            if abs(value - fr(result.nutrients[code])) > Fraction(1, 10**20):
                problems.append((seed, f"{code} reported value differs"))
        cost = fsum(qty[k] * fr(by_key[k].price_per_kg) for k in qty)
        if cost != fr(result.total_cost):
            problems.append((seed, "total cost"))
        if abs(fr(result.cost_per_kg) * fr(BATCH) - cost) > Fraction(1, 10**18):
            problems.append((seed, "cost per kg"))
    assert problems == []


def test_margins_and_binding_flags_are_consistent(solved: Solved) -> None:
    problems = []
    for seed, _ings, targets, result in solved:
        if result.status != "optimal":
            continue
        for m in result.nutrient_margins:
            t = targets[m.code]
            if m.margin_to_minimum is not None:
                if m.margin_to_minimum < 0 or m.margin_to_minimum != m.value - dec(t.minimum):
                    problems.append((seed, m.code, "min margin"))
            if m.margin_to_maximum is not None:
                if m.margin_to_maximum < 0 or m.margin_to_maximum != dec(t.maximum) - m.value:
                    problems.append((seed, m.code, "max margin"))
    assert problems == []


def test_same_problem_same_answer_whatever_the_input_order(solved: Solved) -> None:
    for seed, ings, targets, result in solved[:120]:
        shuffled = list(ings)
        random.Random(seed).shuffle(shuffled)
        again = optimise_least_cost(BATCH, shuffled, targets)
        assert again == result, seed
        assert optimise_least_cost(BATCH, ings, targets) == result, seed


def test_batch_size_does_not_change_the_mix_beyond_rounding() -> None:
    """Scaling the batch by 10 gives the same percentages (to within one gram of rounding)
    and the same cost per kg (to a hair)."""
    checked = 0
    for seed in range(60):
        ings, targets = random_problem(seed)
        small = optimise_least_cost(D("1000"), ings, targets)
        scaled = [
            replace(i, available_kg=None if i.available_kg is None else i.available_kg * 10)
            for i in ings
        ]
        big = optimise_least_cost(D("10000"), scaled, targets)
        if small.status != "optimal" or big.status != "optimal":
            assert small.status == big.status, seed
            continue
        checked += 1
        assert abs(dec(small.cost_per_kg) - dec(big.cost_per_kg)) <= D("0.5"), seed
        for a, b in zip(small.ingredients, big.ingredients, strict=True):
            assert abs(a.inclusion_pct - b.inclusion_pct) < D("0.01"), (seed, a.key)
    assert checked >= 15


# --------------------------------------------------------------------------------------
# 2. Infeasibility diagnosis replayed through the oracle
# --------------------------------------------------------------------------------------


def _code(ref: LimitRef) -> str:
    assert ref.nutrient_code is not None
    return ref.nutrient_code


def _key(ref: LimitRef) -> str:
    assert ref.ingredient_key is not None
    return ref.ingredient_key


def _drop(spec: Spec, ref: LimitRef) -> Spec:
    s = spec.copy()
    _apply(s, ref, None)
    return s


def _apply(spec: Spec, ref: LimitRef, value: Fraction | None) -> None:
    """Set a limit to `value`, or remove it when `value` is None."""
    if ref.kind in ("nutrient_minimum", "nutrient_maximum"):
        mn, mx = spec.targets[_code(ref)]
        if ref.kind == "nutrient_minimum":
            mn = value
        else:
            mx = value
        spec.targets[_code(ref)] = (mn, mx)
        return
    i = spec.keys.index(_key(ref))
    if ref.kind == "minimum_inclusion":
        spec.lo[i] = Fraction(0) if value is None else value
    elif ref.kind == "maximum_inclusion":
        spec.incl[i] = spec.batch if value is None else value
    else:
        spec.avail[i] = value


def _keep_only(spec: Spec, conflict: list[LimitRef]) -> Spec:
    """The problem with every limit dropped except those in the conflict."""
    s = spec.copy()
    s.lo = [Fraction(0)] * len(s.keys)
    s.incl = [s.batch] * len(s.keys)
    s.avail = [None] * len(s.keys)
    s.targets = {c: (None, None) for c in s.targets}
    for ref in conflict:
        i = spec.keys.index(_key(ref)) if ref.ingredient_key else 0
        if ref.kind == "minimum_inclusion":
            s.lo[i] = spec.lo[i]
        elif ref.kind == "maximum_inclusion":
            s.incl[i] = spec.incl[i]
        elif ref.kind == "available_quantity":
            s.avail[i] = spec.avail[i]
        else:
            mn, mx = s.targets[_code(ref)]
            omn, omx = spec.targets[_code(ref)]
            s.targets[_code(ref)] = (
                omn if ref.kind == "nutrient_minimum" else mn,
                omx if ref.kind == "nutrient_maximum" else mx,
            )
    return s


def test_diagnosis_conflicts_are_real_minimal_and_fixable(solved: Solved) -> None:
    problems = []
    diagnosed = 0
    for seed, ings, targets, result in solved:
        if result.status != "infeasible":
            continue
        diag = result.diagnosis
        if diag is None:
            problems.append((seed, "no diagnosis"))
            continue
        diagnosed += 1
        spec = spec_from_inputs(BATCH, ings, targets)
        refs = [c.limit for c in diag.conflict]
        if not refs or not diag.explanation:
            problems.append((seed, "empty conflict or explanation"))
            continue
        # (a) the limits in the conflict cannot be met together
        if oracle_optimum(_keep_only(spec, refs)) is not None:
            problems.append((seed, "conflict is feasible"))
        # (b) dropping any one of them makes it possible (minimal)
        for ref in refs:
            rest = [r for r in refs if r is not ref]
            if oracle_optimum(_keep_only(spec, rest)) is None:
                problems.append((seed, f"{ref.kind} is not needed"))
        # (c) each suggested single change really makes the whole problem feasible
        for c in diag.conflict:
            if c.relaxed_to is None:
                continue
            # Documented basis (diagnosis.py): continuous, checked by the float solver to about
            # one part in ten million. So the exact oracle must find a mix once the value is
            # moved 1e-6 (relative) further in the relaxing direction, never before.
            fixed = spec.copy()
            value = fr(c.relaxed_to)
            slack = Fraction(1, 10**6) * max(Fraction(1), abs(value))
            tighter = c.limit.kind in ("nutrient_minimum", "minimum_inclusion")
            _apply(fixed, c.limit, value - slack if tighter else value + slack)
            if oracle_optimum(fixed) is None:
                problems.append((seed, f"suggestion for {c.limit.kind} does not work"))
            # ...and it is not wasteful: moving 0.1% of the change the other way breaks it
            if c.limit.kind in ("nutrient_minimum", "nutrient_maximum"):
                original = c.limit.value
                step = (original - c.relaxed_to) / 1000
                short = spec.copy()
                _apply(short, c.limit, fr(c.relaxed_to + step))
                if oracle_optimum(short) is not None:
                    problems.append((seed, f"suggestion for {c.limit.kind} is not the closest"))
        # (d) the attainable range of each nutrient is never overstated
        for reach in diag.nutrient_reach:
            lows = _nutrient_extreme(spec, reach.code, maximise=False)
            highs = _nutrient_extreme(spec, reach.code, maximise=True)
            if lows is not None and fr(reach.attainable_minimum) < lows - Fraction(1, 10**4):
                problems.append((seed, f"{reach.code} attainable minimum too low"))
            if highs is not None and fr(reach.attainable_maximum) > highs + Fraction(1, 10**4):
                problems.append((seed, f"{reach.code} attainable maximum too high"))
    assert diagnosed >= 50
    assert problems == []


def _nutrient_extreme(spec: Spec, code: str, *, maximise: bool) -> Fraction | None:
    """Exact lowest/highest value of one nutrient with the ingredient limits alone."""
    s = spec.copy()
    s.targets = {}
    n = len(s.keys)
    values = [s.nut[i][code] for i in range(n)]
    # Reuse the cost oracle: price = +/- nutrient value gives the extreme as the optimum.
    s.price = [(-v if maximise else v) for v in values]
    best = oracle_optimum(s)
    if best is None:
        return None
    return (-best if maximise else best) / s.batch


def test_following_a_suggested_limit_never_gives_a_wrong_answer(solved: Solved) -> None:
    """Known limitation (docs/TESTING.md, 10C finding): a suggested limit is the exact
    boundary, where only one continuous mix exists, so the whole-gram optimiser may answer
    "rounding_failed" or "solver_error" instead of "optimal". What must always hold is that
    it never invents a result: any mix returned is exactly valid (checked independently)."""
    seen: dict[str, int] = {}
    for seed, ings, targets, result in solved:
        if result.status != "infeasible" or result.diagnosis is None:
            continue
        for c in result.diagnosis.conflict:
            code = c.limit.nutrient_code
            if c.relaxed_to is None or code is None:
                continue
            old = targets[code]
            moved = dict(targets)
            if c.limit.kind == "nutrient_minimum":
                moved[code] = Target(c.relaxed_to, old.maximum)
            else:
                moved[code] = Target(old.minimum, c.relaxed_to)
            again = optimise_least_cost(BATCH, ings, moved)
            seen[again.status] = seen.get(again.status, 0) + 1
            assert again.status in {"optimal", "rounding_failed", "solver_error"}, seed
            if again.status == "optimal":
                by_key = {i.key: i for i in ings}
                qty = {r.key: fr(r.quantity_kg) for r in again.ingredients}
                assert fsum(qty.values()) == fr(BATCH)
                for k, t in moved.items():
                    value = fsum(qty[i] * fr(by_key[i].nutrients[k]) for i in qty) / fr(BATCH)
                    assert t.minimum is None or value >= fr(t.minimum), (seed, k)
                    assert t.maximum is None or value <= fr(t.maximum), (seed, k)
    assert seen.get("optimal", 0) >= 50


def test_diagnosis_batch_problems_are_named_exactly() -> None:
    def ing(
        key: str, min_inclusion_pct: Decimal | None = None, max_inclusion_pct: Decimal | None = None
    ) -> OptimiserIngredient:
        return OptimiserIngredient(
            key, key, D("100"), {"cp": D("10")}, min_inclusion_pct, max_inclusion_pct
        )

    # Minimum inclusions 60% + 50% = 110% of the batch
    result = optimise_least_cost(
        D("100"),
        [ing("a", min_inclusion_pct=D("60")), ing("b", min_inclusion_pct=D("50"))],
        {"cp": Target(D("1"), None)},
    )
    assert result.status == "infeasible"
    assert result.diagnosis is not None
    assert result.diagnosis.batch_problem == "minimums_exceed_batch"
    assert result.diagnosis.total_minimum_kg == D("110")

    # Maximums 30% + 40% = 70% of the batch: it cannot be filled
    result = optimise_least_cost(
        D("100"),
        [ing("a", max_inclusion_pct=D("30")), ing("b", max_inclusion_pct=D("40"))],
        {"cp": Target(D("1"), None)},
    )
    assert result.status == "infeasible"
    assert result.diagnosis is not None
    assert result.diagnosis.batch_problem == "cannot_fill_batch"
    assert result.diagnosis.total_maximum_kg == D("70")


def test_hand_worked_infeasible_protein_names_the_protein_limit() -> None:
    """Maize 9% and soya 44% protein; 50% protein is above anything reachable (44%)."""
    ings = [
        OptimiserIngredient("maize", "Maize", D("500"), {"cp": D("9")}),
        OptimiserIngredient("soya", "Soya", D("1200"), {"cp": D("44")}),
    ]
    result = optimise_least_cost(D("100"), ings, {"cp": Target(D("50"), None)})
    assert result.status == "infeasible"
    diag = result.diagnosis
    assert diag is not None
    assert [c.limit.kind for c in diag.conflict] == ["nutrient_minimum"]
    assert diag.conflict[0].limit.nutrient_code == "cp"
    # exactly 44 is the most protein possible; the suggestion must be at most that
    assert diag.conflict[0].relaxed_to is not None
    assert diag.conflict[0].relaxed_to <= D("44")
    assert diag.nutrient_reach[0].minimum_unreachable is True
    assert diag.nutrient_reach[0].attainable_maximum == D("44")


# --------------------------------------------------------------------------------------
# 3. Hand-worked optimum
# --------------------------------------------------------------------------------------


def test_hand_worked_two_ingredient_optimum() -> None:
    """Maize (cp 9, 500/kg) and soya (cp 44, 1200/kg), 100 kg batch, cp >= 20.

    Soya share s solves 9 + 35 s = 20, so s = 11/35 and the cheapest mix is
    soya 31.428 kg (rounded to the gram), maize 68.572 kg. Exact optimum cost:
    100 x (500 + 700 x 11/35) = 100 x 720 = 72,000.
    """
    ings = [
        OptimiserIngredient("maize", "Maize", D("500"), {"cp": D("9")}),
        OptimiserIngredient("soya", "Soya", D("1200"), {"cp": D("44")}),
    ]
    result = optimise_least_cost(D("100"), ings, {"cp": Target(D("20"), None)})
    assert result.status == "optimal"
    soya = next(r for r in result.ingredients if r.key == "soya")
    maize = next(r for r in result.ingredients if r.key == "maize")
    assert soya.quantity_kg == D("31.429")  # rounded up so protein is not below 20
    assert maize.quantity_kg == D("68.571")
    assert result.total_cost == D("31.429") * 1200 + D("68.571") * 500
    assert fr(result.total_cost) - Fraction(72000) < Fraction(1, 2)
    assert fr(result.total_cost) >= Fraction(72000)
    assert result.nutrients["cp"] >= D("20")
    assert result.nutrient_margins[0].minimum_binding is True


def test_a_missing_price_or_value_is_never_treated_as_zero() -> None:
    ings = [
        OptimiserIngredient("maize", "Maize", D("500"), {"cp": D("9")}),
        OptimiserIngredient("free", "No price", None, {"cp": D("30")}),
        OptimiserIngredient("novalue", "No value", D("100"), {}),
    ]
    result = optimise_least_cost(D("100"), ings, {"cp": Target(D("10"), None)})
    assert result.status == "missing_data"
    gaps = {(m.ingredient_key, m.item) for m in result.missing}
    assert gaps == {("free", "price"), ("novalue", "cp")}
    assert result.ingredients == ()

    # An ingredient that cannot be used (maximum 0%) does not block the answer.
    blocked = [replace(i, max_inclusion_pct=D("0")) if i.key != "maize" else i for i in ings]
    ok = optimise_least_cost(D("100"), blocked, {"cp": Target(None, D("10"))})
    assert ok.status == "optimal"
    assert [r.key for r in ok.ingredients if r.quantity_kg > 0] == ["maize"]


def test_prices_are_applied_to_the_right_ingredient() -> None:
    """Swapping the two prices must swap which ingredient is used when both meet the limit."""
    cp20 = {"cp": D("20")}
    a = [
        OptimiserIngredient("a", "A", D("100"), cp20),
        OptimiserIngredient("b", "B", D("200"), cp20),
    ]
    b = [
        OptimiserIngredient("a", "A", D("200"), cp20),
        OptimiserIngredient("b", "B", D("100"), cp20),
    ]
    target = {"cp": Target(D("10"), None)}
    first = optimise_least_cost(D("50"), a, target)
    second = optimise_least_cost(D("50"), b, target)
    assert {r.key: r.quantity_kg for r in first.ingredients} == {"a": D("50"), "b": D("0")}
    assert {r.key: r.quantity_kg for r in second.ingredients} == {"a": D("0"), "b": D("50")}
    assert first.total_cost == second.total_cost == D("5000")
    assert first.cost_per_kg == D("100") and first.cost_per_50kg == D("5000")
    assert first.cost_per_100kg == D("10000")


# --------------------------------------------------------------------------------------
# 4. Nutrient and cost calculation against exact fractions
# --------------------------------------------------------------------------------------


def random_batch(seed: int) -> list[IngredientInput]:
    rng = random.Random(1000 + seed)
    out = []
    for i in range(rng.randint(1, 9)):
        out.append(
            IngredientInput(
                key=f"k{i}",
                name=f"Ing {i}",
                quantity_kg=D(rng.randint(0, 90000)) / 1000,
                nutrients={
                    "cp": D(rng.randint(0, 6000)) / 100,
                    "me": D(rng.randint(0, 40000)) / 10,
                },
                price_per_kg=D(rng.randint(1, 200000)) / 100,
            )
        )
    if all(i.quantity_kg == 0 for i in out):
        out[0] = replace(out[0], quantity_kg=D("1"))
    return out


UNITS = {"cp": "pct", "me": "kcal_per_kg"}


def test_nutrients_and_cost_match_exact_fractions() -> None:
    for seed in range(300):
        batch = random_batch(seed)
        analysis = analyse_formulation(batch, UNITS, currency="MWK", currency_minor_units=2)
        total = fsum(fr(i.quantity_kg) for i in batch)
        assert fr(analysis.total_kg) == total
        for code in ("cp", "me"):
            exact = fsum(fr(i.quantity_kg) * fr(i.nutrients[code]) for i in batch) / total
            got = analysis.nutrients[code]
            assert got.status == "complete"
            assert abs(fr(got.value) - exact) <= Fraction(1, 10**20), (seed, code)
            # display value is the exact value rounded half-up to the unit's places
            places = 3 if code == "cp" else 1
            shifted = exact * 10**places
            expected = Fraction(int(shifted + Fraction(1, 2)), 10**places)
            if abs(shifted - int(shifted) - Fraction(1, 2)) > Fraction(1, 10**15):
                assert fr(got.display_value) == expected, (seed, code)
            # contributions add back to the total
            assert abs(fsum(fr(c.contribution) for c in got.contributions) - exact) <= Fraction(
                1, 10**20
            )
        cost = fsum(fr(i.quantity_kg) * fr(i.price_per_kg) for i in batch)
        assert analysis.cost.status == "complete"
        assert fr(analysis.cost.total) == _round2(cost), seed
        assert fr(analysis.cost.per_kg) == _round2(cost / total), seed
        assert fr(analysis.cost.per_50kg) == _round2(cost / total * 50), seed
        assert fr(analysis.cost.per_100kg) == _round2(cost / total * 100), seed
        assert abs(fsum(fr(s.inclusion_pct) for s in analysis.ingredients) - 100) <= Fraction(
            1, 10**20
        )


def _round2(value: Fraction) -> Fraction:
    """Half-up to 2 places, exactly."""
    scaled = value * 100
    return Fraction(int(scaled + Fraction(1, 2)), 100)


def test_calculations_are_reproducible_and_order_independent() -> None:
    for seed in range(100):
        batch = random_batch(seed)
        first = analyse_formulation(batch, UNITS)
        assert analyse_formulation(batch, UNITS) == first
        shuffled = list(batch)
        random.Random(seed).shuffle(shuffled)
        again = analyse_formulation(shuffled, UNITS)
        for code in UNITS:
            assert abs(dec(again.nutrients[code].value) - dec(first.nutrients[code].value)) < D(
                "1e-20"
            )
        assert again.cost.total == first.cost.total
        assert again.cost.per_kg == first.cost.per_kg


def test_hand_worked_golden_case_and_scaling() -> None:
    """70 kg maize (cp 9) + 30 kg soya (cp 44): CP 19.5 %, cost 71,000, 710/kg, 35,500 per 50 kg."""
    batch = [
        IngredientInput("maize", "Maize", D("70"), {"cp": D("9")}, D("500")),
        IngredientInput("soya", "Soya", D("30"), {"cp": D("44")}, D("1200")),
    ]
    a = analyse_formulation(batch, {"cp": "pct"})
    assert a.nutrients["cp"].value == D("19.5")
    assert a.cost.total == D("71000.00")
    assert a.cost.per_kg == D("710.00") and a.cost.per_50kg == D("35500.00")
    # doubling every quantity changes totals but not concentrations or per-kg costs
    doubled = [replace(i, quantity_kg=i.quantity_kg * 2) for i in batch]
    b = analyse_formulation(doubled, {"cp": "pct"})
    assert b.nutrients["cp"].value == a.nutrients["cp"].value
    assert b.cost.per_kg == a.cost.per_kg and b.cost.total == a.cost.total * 2


def test_missing_values_are_reported_not_zeroed() -> None:
    batch = [
        IngredientInput("a", "A", D("50"), {"cp": D("10")}, D("100")),
        IngredientInput("b", "B", D("50"), {}, None),
        IngredientInput("c", "C", D("0"), {}, None),  # not in the batch: must not matter
    ]
    a = analyse_formulation(batch, {"cp": "pct"})
    assert a.nutrients["cp"].status == "incomplete" and a.nutrients["cp"].value is None
    assert a.nutrients["cp"].missing_ingredients == ("B",)
    assert a.nutrients["cp"].covered_pct == D("50")
    assert a.cost.status == "incomplete" and a.cost.total is None
    assert a.cost.missing_price_ingredients == ("B",)
    # a recorded zero is a real value
    zero = analyse_formulation(
        [IngredientInput("a", "A", D("50"), {"cp": D("0")}, D("100"))], {"cp": "pct"}
    )
    assert zero.nutrients["cp"].status == "complete" and zero.nutrients["cp"].value == 0


# --------------------------------------------------------------------------------------
# 5. Evaluation (meets / fails) against the optimiser and the analysis
# --------------------------------------------------------------------------------------


def test_optimiser_mix_is_confirmed_by_the_separate_analysis_and_evaluation(solved: Solved) -> None:
    """The optimiser and the calculation engine are separate code: the optimal mix, fed to the
    calculation engine, must give the same nutrients and cost and be judged as meeting every
    limit."""
    checked = 0
    for seed, ings, targets, result in solved:
        if result.status != "optimal":
            continue
        by_key = {i.key: i for i in ings}
        inputs = [
            IngredientInput(
                r.key,
                r.name,
                r.quantity_kg,
                by_key[r.key].nutrients,
                by_key[r.key].price_per_kg,
            )
            for r in result.ingredients
        ]
        analysis = analyse_formulation(inputs, {c: "pct" for c in targets}, currency_minor_units=9)
        for code in targets:
            assert abs(dec(analysis.nutrients[code].value) - result.nutrients[code]) < D("1e-20"), (
                seed
            )
        assert abs(dec(analysis.cost.total) - dec(result.total_cost)) <= D("1e-8"), seed
        evaluation = evaluate_formulation(analysis, BATCH, targets)
        assert evaluation.status == "meets", (seed, evaluation)
        checked += 1
    assert checked >= 100


def test_evaluation_boundaries_are_inclusive_and_exact() -> None:
    analysis = analyse_formulation(
        [IngredientInput("a", "A", D("100"), {"cp": D("20")}, D("10"))], {"cp": "pct"}
    )
    assert (
        evaluate_formulation(analysis, D("100"), {"cp": Target(D("20"), D("20"))}).status == "meets"
    )
    below = evaluate_formulation(analysis, D("100"), {"cp": Target(D("20.0000001"), None)})
    assert below.status == "fails" and below.nutrients["cp"].gap == D("0.0000001")
    above = evaluate_formulation(analysis, D("100"), {"cp": Target(None, D("19.9"))})
    assert above.status == "fails" and above.nutrients["cp"].status == "above_max"
    assert (
        evaluate_formulation(analysis, D("90"), {"cp": Target(D("1"), None)}).status
        == "batch_mismatch"
    )


# --------------------------------------------------------------------------------------
# 6. Units and rounding
# --------------------------------------------------------------------------------------


def test_energy_conversion_round_trip_and_known_values() -> None:
    assert kcal_per_kg_to_mj_per_kg(D("1000")) == D("4.184")
    assert kcal_per_kg_to_mj_per_kg(D("3030")) == D("12.67752")
    for kcal in (D("0"), D("1"), D("2850"), D("3333.3")):
        assert abs(mj_per_kg_to_kcal_per_kg(kcal_per_kg_to_mj_per_kg(kcal)) - kcal) < D("1e-20")


@pytest.mark.parametrize(
    ("value", "places", "expected"),
    [
        ("0.5", 0, "1"),
        ("1.5", 0, "2"),
        ("2.5", 0, "3"),
        ("-0.5", 0, "-1"),
        ("1.005", 2, "1.01"),
        ("1.0049999", 2, "1.00"),
        ("710.005", 2, "710.01"),
    ],
)
def test_rounding_is_half_up_not_bankers(value: str, places: int, expected: str) -> None:
    assert round_half_up(D(value), places) == D(expected)
