"""Report documents built by hand for renderer tests. All names and figures are invented."""

from copy import deepcopy
from typing import Any

from app.schemas.report import ReportDocument

NUTRIENTS = [
    ("me_poultry", "Metabolisable energy (poultry)", "kcal_per_kg", "kcal/kg"),
    ("cp", "Crude protein", "pct", "%"),
    ("ca", "Calcium", "pct", "%"),
    ("p_total", "Total phosphorus", "pct", "%"),
    ("p_avail", "Available phosphorus", "pct", "%"),
    ("lys_total", "Lysine (total)", "pct", "%"),
    ("met_total", "Methionine (total)", "pct", "%"),
    ("fat", "Fat", "pct", "%"),
]


def nutrient(code: str, **kw: Any) -> dict[str, Any]:
    _, name, unit, label = next(n for n in NUTRIENTS if n[0] == code)
    base: dict[str, Any] = {
        "nutrient_code": code,
        "nutrient_name": name,
        "unit": unit,
        "unit_label": label,
        "value": None,
        "minimum": None,
        "maximum": None,
        "status": "no_requirement",
        "status_label": "No requirement set",
        "missing_ingredients": [],
        "lowest_verification": None,
        "lowest_verification_label": None,
    }
    base.update(kw)
    return base


def ingredient(i: int, name: str, qty: str, pct: str, price: str | None) -> dict[str, Any]:
    return {
        "ingredient_id": i,
        "name": name,
        "quantity_kg": qty,
        "inclusion_pct": pct,
        "price_per_kg": price,
        "supplier_name": "Test supplier" if price else None,
    }


def sourced(code: str, value: str, source_id: int, status: str, **kw: Any) -> dict[str, Any]:
    _, name, unit, label = next(n for n in NUTRIENTS if n[0] == code)
    base: dict[str, Any] = {
        "nutrient_code": code,
        "nutrient_name": name,
        "unit": unit,
        "unit_label": label,
        "value": value,
        "source_id": source_id,
        "verification_status": status,
        "verification_label": status.capitalize(),
        "analysis_date": None,
        "changed_since_saved": False,
    }
    base.update(kw)
    return base


DOC: dict[str, Any] = {
    "formulation_id": 7,
    "name": "Test broiler starter A",
    "description": "Invented mix for layout tests.",
    "method": "optimised",
    "generated_on": "2026-12-18",
    "saved_at": "2026-12-17T09:30:00+00:00",
    "feeding_stage": "Starter",
    "batch_size_kg": "100.000",
    "currency": "MWK",
    "price_date": "2026-12-01",
    "transport_included": True,
    "specification": {
        "id": 3,
        "name": "Test starter spec",
        "version": "2",
        "saved_as": "Test starter spec (version 2)",
        "status": "draft",
        "feeding_stage": "Starter",
        "breed_or_strain": "Test breed",
        "source_title": "Test handbook (invented)",
        "source_type": "published_reference",
        "source_type_label": "Published reference",
        "publisher": "Test press",
        "publication_year": 2020,
        "edition": "2nd",
        "digestible_basis": None,
        "is_user_edited": False,
        "changed_since_saved": False,
    },
    "ingredients": [
        ingredient(1, "Test maize", "62.500", "62.5", "500.0000"),
        ingredient(2, "Test soya", "30.000", "30", "1200.0000"),
        ingredient(3, "Test limestone", "7.500", "7.5", "150.5000"),
    ],
    "nutrients": [
        nutrient(
            "me_poultry",
            value="3010.5",
            minimum="3000",
            status="meets",
            status_label="Meets requirement",
            lowest_verification="verified",
            lowest_verification_label="Verified",
        ),
        nutrient(
            "cp",
            value="19.2",
            minimum="20",
            status="below_min",
            status_label="Below minimum",
            lowest_verification="estimated",
            lowest_verification_label="Estimated",
        ),
        nutrient(
            "ca",
            value="1.5",
            minimum="0.9",
            maximum="1.1",
            status="above_max",
            status_label="Above maximum",
            lowest_verification="unverified",
            lowest_verification_label="Unverified",
        ),
        nutrient(
            "p_avail",
            minimum="0.4",
            status="missing_data",
            status_label="Missing nutritional data",
            missing_ingredients=["Test maize", "Test soya"],
        ),
        nutrient(
            "fat",
            value="3.25",
            lowest_verification="verified",
            lowest_verification_label="Verified",
        ),
    ],
    "adequacy": {
        "status": "fails",
        "label": "Does not meet its constraints",
        "statement": "Does not meet its nutritional constraints.",
        "not_met": [
            "Crude protein: 19.2 % is below the minimum of 20 %",
            "Calcium: 1.5 % is above the maximum of 1.1 %",
        ],
        "data_missing": [],
    },
    "cost": {
        "status": "complete",
        "currency": "MWK",
        "total": "71012.50",
        "per_kg": "710.1250",
        "per_50kg": "35506.25",
        "per_100kg": "71012.50",
        "missing_price_ingredients": [],
    },
    "data_sources": [
        {
            "id": 11,
            "source_type": "published_reference",
            "source_type_label": "Published reference",
            "title": "Test feed tables (invented)",
            "publisher": "Test press",
            "publication_year": 2019,
            "edition": "3rd",
            "url": "https://example.org/tables",
            "lab_name": None,
            "sample_reference": None,
        },
        {
            "id": 12,
            "source_type": "laboratory",
            "source_type_label": "Laboratory analysis",
            "title": "Test lab report (invented)",
            "publisher": None,
            "publication_year": None,
            "edition": None,
            "url": None,
            "lab_name": "Test lab",
            "sample_reference": "S-1",
        },
    ],
    "ingredient_sources": [
        {
            "ingredient_id": 1,
            "name": "Test maize",
            "values": [
                sourced("cp", "9", 11, "unverified"),
                sourced("fat", "4", 12, "verified", analysis_date="2026-01-05"),
            ],
        },
        {
            "ingredient_id": 2,
            "name": "Test soya",
            "values": [sourced("cp", "46", 11, "estimated", changed_since_saved=True)],
        },
        {"ingredient_id": 3, "name": "Test limestone", "values": []},
    ],
    "notes": [
        "The specification used is a draft, not an approved one.",
        "Some nutrient figures rest on estimated values.",
    ],
    "notice": (
        "This report restates a saved formulation. A mathematically feasible formulation is not "
        "automatically safe or suitable for commercial feeding."
    ),
}


def make_doc(**overrides: Any) -> ReportDocument:
    data = deepcopy(DOC)
    data.update(overrides)
    return ReportDocument.model_validate(data)
