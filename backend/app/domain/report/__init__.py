"""Formulation report wording and arithmetic (Phase 9A). No database or web dependencies."""

from app.domain.report.engine import (
    NOTICE,
    Adequacy,
    NoteFacts,
    NutrientLine,
    adequacy_statement,
    bag_costs,
    report_notes,
    source_type_label,
    status_label,
    unit_label,
    verification_label,
    weakest_verification,
)

__all__ = [
    "NOTICE",
    "Adequacy",
    "NoteFacts",
    "NutrientLine",
    "adequacy_statement",
    "bag_costs",
    "report_notes",
    "source_type_label",
    "status_label",
    "unit_label",
    "verification_label",
    "weakest_verification",
]
