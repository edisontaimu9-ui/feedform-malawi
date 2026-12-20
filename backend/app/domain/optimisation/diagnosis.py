"""Infeasibility diagnosis (Phase 7D): which limits may be responsible when no mix exists.

Called only after the solver has said the problem is infeasible. Everything here is a
deterministic series of small linear programmes on the same constraints the optimiser used.

What is reported:
  - Batch check (exact): the minimum inclusions add up to more than the batch, or the
    maximum inclusions and available quantities add up to less than the batch.
  - Nutrient reach: for every limited nutrient, the lowest and highest value any mix can reach
    with the ingredient limits alone, and whether a limit lies outside that range.
  - One conflict: a set of limits that cannot all be met together but that becomes possible
    when any one of them is dropped (a deletion filter; limits that are not needed are
    dropped one at a time, ingredient limits first, then nutrient limits in code order).
    It is *one* such set. A problem can contain several independent conflicts.
  - For each limit in that conflict, the value it would have to move to (everything else
    unchanged) for a mix to exist, or None if changing that limit alone is not enough.

Limits considered: a nutrient minimum, a nutrient maximum, an ingredient minimum inclusion,
an ingredient maximum inclusion and an ingredient available quantity. The last two are separate
limits even though the smaller of them is the one that bites; when they are equal, neither alone
can be relaxed to any effect (so no single change is offered for them). The batch total and
non-negative quantities are never dropped. Every suggested value is checked by the same solver
(to its own feasibility tolerance, about one part in ten million); a value that does not check
out is withheld rather than reported.

These are continuous (not whole-gram) answers, the same basis on which the optimiser decided
the problem was infeasible. If the solver gives an unexpected answer at any step, no diagnosis
is returned (None) rather than a partial or guessed one.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from typing import TYPE_CHECKING, Literal

import numpy as np
from scipy.optimize import linprog

from app.domain.formulation import Target

if TYPE_CHECKING:
    from app.domain.optimisation.engine import _Item

LimitKind = Literal[
    "nutrient_minimum",
    "nutrient_maximum",
    "minimum_inclusion",
    "maximum_inclusion",
    "available_quantity",
]
BatchProblem = Literal["minimums_exceed_batch", "cannot_fill_batch"]

GRAM = Decimal("0.001")
_NUTRIENT_STEP = Decimal("0.0001")
_HUNDRED = Decimal(100)
# Shown whenever a single-limit change is suggested: the value is the exact boundary.
ROOM_NOTE = (
    "These values are the exact limits. Quantities are made in whole grams, so a mix may "
    "need a little more room than shown."
)
# A limit is outside the reachable range if it is beyond it by more than this (relative to
# max(1, |limit|)); the solver's own feasibility tolerance is of this size.
_REACH_TOLERANCE = Decimal("1e-7")
# Floating-point noise in the solver's relaxation amount, relative to max(1, |limit|).
_NOISE = Decimal("1e-9")
# How many extra steps to try when a rounded suggestion does not check out.
_EXTRA_STEPS = 3


@dataclass(frozen=True)
class LimitRef:
    """One limit as given. `value` is in the nutrient's unit for nutrient limits and in kg for
    ingredient limits."""

    kind: LimitKind
    value: Decimal
    nutrient_code: str | None = None
    ingredient_key: str | None = None
    ingredient_name: str | None = None


@dataclass(frozen=True)
class LimitRelaxation:
    """A limit in the conflict and what changing it alone would take.

    `relaxed_to` is the value the limit would have to move to (rounded so that it is enough:
    nutrient limits to 4 decimals, ingredient limits to the gram) for a mix to exist with
    everything else unchanged. None when changing this limit alone is not enough.
    """

    limit: LimitRef
    relaxed_to: Decimal | None


@dataclass(frozen=True)
class NutrientReach:
    """What the ingredient limits alone allow for one limited nutrient (batch total included,
    other nutrient limits ignored). The attainable range is rounded inward, so it never
    overstates what can be reached."""

    code: str
    minimum: Decimal | None
    maximum: Decimal | None
    attainable_minimum: Decimal
    attainable_maximum: Decimal
    minimum_unreachable: bool
    maximum_unreachable: bool


@dataclass(frozen=True)
class InfeasibilityDiagnosis:
    total_minimum_kg: Decimal
    total_maximum_kg: Decimal
    batch_problem: BatchProblem | None
    # Empty when there is a batch problem (the reach is then not defined).
    nutrient_reach: tuple[NutrientReach, ...]
    # One set of limits that cannot all be met together (see the module notes).
    conflict: tuple[LimitRelaxation, ...]
    # The same findings as plain sentences, for display.
    explanation: tuple[str, ...]


@dataclass
class _Config:
    """The limits of one trial. An ingredient's upper bound is the smaller of its inclusion
    cap and its available quantity (if any), both in kg."""

    lowers: list[Decimal]
    inclusion: list[Decimal]
    available: list[Decimal | None]
    targets: dict[str, Target]

    def upper(self, n: int) -> Decimal:
        cap = self.available[n]
        return self.inclusion[n] if cap is None else min(self.inclusion[n], cap)

    def copy(self) -> "_Config":
        return _Config(
            list(self.lowers), list(self.inclusion), list(self.available), dict(self.targets)
        )


@dataclass(frozen=True)
class _Candidate:
    ref: LimitRef
    # Index of the ingredient (sorted order) for ingredient limits.
    index: int | None


class _SolverTrouble(Exception):
    """The solver gave an answer that is neither feasible nor infeasible."""


def _candidates(
    items: Sequence["_Item"], batch: Decimal, targets: dict[str, Target]
) -> list[_Candidate]:
    """Every limit that can be dropped, in the order the deletion filter tries them."""
    found: list[_Candidate] = []
    for n, item in enumerate(items):
        key, name = item.ing.key, item.ing.name
        if item.lower_kg > 0:
            found.append(
                _Candidate(LimitRef("minimum_inclusion", item.lower_kg, None, key, name), n)
            )
        inclusion = item.inclusion_kg if item.inclusion_kg is not None else item.upper_kg
        if inclusion < batch:
            found.append(_Candidate(LimitRef("maximum_inclusion", inclusion, None, key, name), n))
        if item.available_kg is not None and item.available_kg < batch:
            found.append(
                _Candidate(LimitRef("available_quantity", item.available_kg, None, key, name), n)
            )
    for code in sorted(targets):
        target = targets[code]
        if target.minimum is not None:
            found.append(_Candidate(LimitRef("nutrient_minimum", target.minimum, code), None))
        if target.maximum is not None:
            found.append(_Candidate(LimitRef("nutrient_maximum", target.maximum, code), None))
    return found


def _drop(cfg: _Config, cand: _Candidate, batch: Decimal) -> None:
    kind, code, n = cand.ref.kind, cand.ref.nutrient_code, cand.index
    if n is not None:
        if kind == "minimum_inclusion":
            cfg.lowers[n] = Decimal(0)
        elif kind == "maximum_inclusion":
            cfg.inclusion[n] = batch
        else:
            cfg.available[n] = None
        return
    assert code is not None
    target = cfg.targets[code]
    if kind == "nutrient_minimum":
        cfg.targets[code] = Target(None, target.maximum)
    else:
        cfg.targets[code] = Target(target.minimum, None)


def _set(cfg: _Config, cand: _Candidate, value: Decimal) -> None:
    kind, code, n = cand.ref.kind, cand.ref.nutrient_code, cand.index
    if n is not None:
        if kind == "minimum_inclusion":
            cfg.lowers[n] = value
        elif kind == "maximum_inclusion":
            cfg.inclusion[n] = value
        else:
            cfg.available[n] = value
        return
    assert code is not None
    target = cfg.targets[code]
    if kind == "nutrient_minimum":
        cfg.targets[code] = Target(value, target.maximum)
    else:
        cfg.targets[code] = Target(target.minimum, value)


def _fresh(items: Sequence["_Item"], targets: dict[str, Target]) -> _Config:
    return _Config(
        [i.lower_kg for i in items],
        [i.inclusion_kg if i.inclusion_kg is not None else i.upper_kg for i in items],
        [i.available_kg for i in items],
        dict(targets),
    )


def _run(
    items: Sequence["_Item"],
    batch: Decimal,
    cfg: _Config,
    *,
    objective: tuple[str, int] | None = None,
    slack: _Candidate | None = None,
) -> tuple[float | None, float]:
    """Solve one trial. Returns (objective value or None if infeasible, slack scale).

    With `slack`, the objective is the smallest amount by which that one limit must be
    relaxed (nutrient units for a nutrient limit, kg for an ingredient limit, via the scale).
    With `objective` = (code, sign), the objective is sign * (the nutrient's value).
    Otherwise it is a pure feasibility check (the value is 0.0).
    Raises _SolverTrouble for any status other than optimal or infeasible.
    """
    n = len(items)
    extra = 1 if slack is not None else 0
    slack_scale = 1.0

    def vec(coeffs: np.ndarray, s_coeff: float = 0.0) -> np.ndarray:
        return np.concatenate([coeffs, [s_coeff]]) if extra else coeffs

    a_ub: list[np.ndarray] = []
    b_ub: list[float] = []
    for code in sorted(cfg.targets):
        target = cfg.targets[code]
        row = np.array([float(i.nutrients.get(code, Decimal(0))) for i in items])
        scale = float(np.max(np.abs(row))) or 1.0
        here = slack is not None and slack.ref.nutrient_code == code
        if target.minimum is not None:
            is_slack = here and slack is not None and slack.ref.kind == "nutrient_minimum"
            a_ub.append(vec(-row / scale, -1.0 if is_slack else 0.0))
            b_ub.append(-float(target.minimum) / scale)
            slack_scale = scale if is_slack else slack_scale
        if target.maximum is not None:
            is_slack = here and slack is not None and slack.ref.kind == "nutrient_maximum"
            a_ub.append(vec(row / scale, -1.0 if is_slack else 0.0))
            b_ub.append(float(target.maximum) / scale)
            slack_scale = scale if is_slack else slack_scale

    bounds: list[tuple[float, float | None]] = [
        (float(lo / batch), float(cfg.upper(n) / batch)) for n, lo in enumerate(cfg.lowers)
    ]
    if slack is not None and slack.index is not None:
        # The ingredient's own bound was dropped in `cfg`; its original value comes back as a
        # row that the slack may break.
        unit = np.zeros(n)
        unit[slack.index] = 1.0
        original = float(slack.ref.value / batch)
        if slack.ref.kind == "minimum_inclusion":
            a_ub.append(vec(-unit, -1.0))
            b_ub.append(-original)
        else:
            a_ub.append(vec(unit, -1.0))
            b_ub.append(original)
        slack_scale = float(batch)
    if extra:
        bounds.append((0.0, None))

    cost = np.zeros(n + extra)
    if slack is not None:
        cost[n] = 1.0
    elif objective is not None:
        code, sign = objective
        cost[:n] = [sign * float(i.nutrients.get(code, Decimal(0))) for i in items]

    result = linprog(
        cost,
        A_ub=np.array(a_ub) if a_ub else None,
        b_ub=np.array(b_ub) if b_ub else None,
        A_eq=np.concatenate([np.ones(n), np.zeros(extra)]).reshape(1, -1),
        b_eq=np.array([1.0]),
        bounds=bounds,
        method="highs",
    )
    status = int(result.status)
    if status == 2:
        return None, slack_scale
    if status != 0 or result.fun is None:
        raise _SolverTrouble(str(result.message))
    return float(result.fun), slack_scale


def _is_feasible(items: Sequence["_Item"], batch: Decimal, cfg: _Config) -> bool:
    return _run(items, batch, cfg)[0] is not None


def _conflict(
    items: Sequence["_Item"], batch: Decimal, targets: dict[str, Target]
) -> list[_Candidate]:
    """Deletion filter: drop each limit in turn; a limit whose removal makes the rest
    feasible is needed and is put back. What remains cannot be met together, and becomes
    possible when any one of its limits is dropped."""
    cands = _candidates(items, batch, targets)
    cfg = _fresh(items, targets)
    if _is_feasible(items, batch, cfg):
        raise _SolverTrouble("the diagnosis solve disagreed with the optimiser")
    needed: list[_Candidate] = []
    for cand in cands:
        trial = cfg.copy()
        _drop(trial, cand, batch)
        if _is_feasible(items, batch, trial):
            needed.append(cand)  # keep it: without it the rest is possible
        else:
            cfg = trial  # not needed for the conflict: stays dropped
    return needed


def _relaxation(
    items: Sequence["_Item"],
    batch: Decimal,
    targets: dict[str, Target],
    cand: _Candidate,
) -> Decimal | None:
    """The value this one limit would have to move to for a mix to exist, or None."""
    cfg = _fresh(items, targets)
    if cand.index is not None:
        _drop(cfg, cand, batch)  # the ingredient's limit goes; the slack row replaces it
    found, scale = _run(items, batch, cfg, slack=cand)
    if found is None:
        return None
    kind, original = cand.ref.kind, cand.ref.value
    # The solver's answer carries floating-point noise; take it off before rounding so that
    # an exact answer (say 9) is not pushed up a step. The check below catches any shortfall.
    amount = max(Decimal(repr(found * scale)) - _NOISE * max(Decimal(1), abs(original)), Decimal(0))
    if cand.index is not None:
        if kind == "minimum_inclusion":
            value, step = (original - amount).quantize(GRAM, ROUND_FLOOR), -GRAM
            value = max(value, Decimal(0))
        else:
            value, step = (original + amount).quantize(GRAM, ROUND_CEILING), GRAM
            value = min(value, batch)
    elif kind == "nutrient_minimum":
        value, step = (original - amount).quantize(_NUTRIENT_STEP, ROUND_FLOOR), -_NUTRIENT_STEP
    else:
        value, step = (original + amount).quantize(_NUTRIENT_STEP, ROUND_CEILING), _NUTRIENT_STEP
    for _ in range(_EXTRA_STEPS + 1):
        trial = _fresh(items, targets)
        _set(trial, cand, value)
        if _is_feasible(items, batch, trial):
            return value
        value += step
        if cand.index is not None:
            if kind == "minimum_inclusion" and value < 0:
                return None
            if kind != "minimum_inclusion" and value > batch:
                return None
    return None


def _reach(
    items: Sequence["_Item"], batch: Decimal, targets: dict[str, Target]
) -> tuple[NutrientReach, ...]:
    cfg = _fresh(items, {})
    out: list[NutrientReach] = []
    for code in sorted(targets):
        low_raw, _ = _run(items, batch, cfg, objective=(code, 1))
        high_raw, _ = _run(items, batch, cfg, objective=(code, -1))
        if low_raw is None or high_raw is None:
            raise _SolverTrouble("the ingredient limits alone have no solution")
        low, high = Decimal(repr(low_raw)), -Decimal(repr(high_raw))
        target = targets[code]

        def beyond(excess: Decimal, limit: Decimal) -> bool:
            return excess > _REACH_TOLERANCE * max(Decimal(1), abs(limit))

        out.append(
            NutrientReach(
                code,
                target.minimum,
                target.maximum,
                low.quantize(_NUTRIENT_STEP, ROUND_CEILING),
                high.quantize(_NUTRIENT_STEP, ROUND_FLOOR),
                target.minimum is not None and beyond(target.minimum - high, target.minimum),
                target.maximum is not None and beyond(low - target.maximum, target.maximum),
            )
        )
    return tuple(out)


def _num(value: Decimal) -> str:
    return f"{value.normalize():f}"


def _describe(ref: LimitRef, batch: Decimal) -> str:
    name = ref.ingredient_name
    if ref.kind == "nutrient_minimum":
        return f"the {ref.nutrient_code} minimum of {_num(ref.value)}"
    if ref.kind == "nutrient_maximum":
        return f"the {ref.nutrient_code} maximum of {_num(ref.value)}"
    share = f"{_num(ref.value / batch * _HUNDRED)}% of the batch"
    if ref.kind == "minimum_inclusion":
        return f"the minimum inclusion of {name} ({_num(ref.value)} kg, {share})"
    if ref.kind == "maximum_inclusion":
        return f"the maximum inclusion of {name} ({_num(ref.value)} kg, {share})"
    return f"the available quantity of {name} ({_num(ref.value)} kg)"


def _explain(
    batch: Decimal,
    total_min: Decimal,
    total_max: Decimal,
    problem: BatchProblem | None,
    reach: Sequence[NutrientReach],
    conflict: Sequence[LimitRelaxation],
) -> tuple[str, ...]:
    lines: list[str] = []
    if problem == "minimums_exceed_batch":
        lines.append(
            f"The minimum inclusions add up to {_num(total_min)} kg, "
            f"which is more than the {_num(batch)} kg batch."
        )
    elif problem == "cannot_fill_batch":
        lines.append(
            f"The most these ingredients can supply is {_num(total_max)} kg (maximum inclusions "
            f"and available quantities), which is less than the {_num(batch)} kg batch."
        )
    for r in reach:
        if r.minimum_unreachable and r.minimum is not None:
            lines.append(
                f"{r.code}: the minimum of {_num(r.minimum)} cannot be reached; the highest "
                f"value possible with the ingredient limits is {_num(r.attainable_maximum)}."
            )
        if r.maximum_unreachable and r.maximum is not None:
            lines.append(
                f"{r.code}: the maximum of {_num(r.maximum)} cannot be met; the lowest "
                f"value possible with the ingredient limits is {_num(r.attainable_minimum)}."
            )
    if conflict:
        names = "; ".join(_describe(c.limit, batch) for c in conflict)
        lines.append(
            f"These limits cannot all be met together: {names}. Other limits may also be involved."
        )
        fixes = [c for c in conflict if c.relaxed_to is not None]
        lines.extend(
            f"Changing {_describe(c.limit, batch)} to {_num(c.relaxed_to)} "
            f"would allow a mix, with every other limit unchanged."
            for c in fixes
            if c.relaxed_to is not None
        )
        if not fixes:
            lines.append(
                "Changing any one of these limits is not enough on its own: other limits "
                "are also in the way."
            )
        else:
            lines.append(ROOM_NOTE)
    return tuple(lines)


def diagnose(
    items: Sequence["_Item"], batch: Decimal, targets: dict[str, Target]
) -> InfeasibilityDiagnosis | None:
    """Explain an infeasible problem, or None if the diagnosis could not be completed."""
    total_min = sum((i.lower_kg for i in items), Decimal(0))
    total_max = sum((i.upper_kg for i in items), Decimal(0))
    problem: BatchProblem | None = None
    if total_min > batch:
        problem = "minimums_exceed_batch"
    elif total_max < batch:
        problem = "cannot_fill_batch"
    try:
        reach = () if problem else _reach(items, batch, targets)
        found = _conflict(items, batch, targets)
        if not found:
            return None
        conflict = tuple(
            LimitRelaxation(c.ref, _relaxation(items, batch, targets, c)) for c in found
        )
    except _SolverTrouble:
        return None
    return InfeasibilityDiagnosis(
        total_min,
        total_max,
        problem,
        reach,
        conflict,
        _explain(batch, total_min, total_max, problem, reach, conflict),
    )
