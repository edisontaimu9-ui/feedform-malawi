"""Registry of "who still uses this record" counters, used by delete safeguards.

Later phases register their own counters (e.g. Phase 5 registers saved formulations), so a
permanent delete is refused while anything protected still references the record.
"""

from collections.abc import Callable

from sqlalchemy.orm import Session

UsageCounter = Callable[[Session, int], int]

_ingredient_counters: dict[str, UsageCounter] = {}


def register_ingredient_usage(label: str, counter: UsageCounter) -> None:
    _ingredient_counters[label] = counter


def unregister_ingredient_usage(label: str) -> None:
    _ingredient_counters.pop(label, None)


def ingredient_usage(session: Session, ingredient_id: int) -> dict[str, int]:
    """Non-zero usage counts by label."""
    counts = {label: fn(session, ingredient_id) for label, fn in _ingredient_counters.items()}
    return {label: n for label, n in counts.items() if n > 0}
