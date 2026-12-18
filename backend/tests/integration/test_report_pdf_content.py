"""A real saved formulation, reported and rendered: the PDF must match the saved figures."""

from datetime import date
from io import BytesIO
from typing import Any

from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.services import report_service
from app.services.report_pdf import render_pdf
from tests.factories import API, add_value, make_ingredient, make_source, make_supplier


def make_formulation(client: TestClient, targets: dict[str, Any]) -> dict[str, Any]:
    source = make_source(client, title="Test reference (invented)")["id"]
    supplier = make_supplier(client)["id"]
    lines = []
    for name, cp, per_kg, quantity in [("Test maize", 9, 500, 70), ("Test soya", 46, 1200, 30)]:
        ingredient = make_ingredient(client, name)["id"]
        assert add_value(client, ingredient, "cp", cp, source).status_code == 201
        price = {
            "supplier_id": supplier,
            "price_per_kg": per_kg,
            "currency_code": "MWK",
            "effective_from": "2026-01-01",
        }
        assert client.post(f"{API}/ingredients/{ingredient}/prices", json=price).status_code == 201
        lines.append({"ingredient_id": ingredient, "quantity_kg": quantity})
    body = {"name": "Test mix <1> & co", "ingredients": lines, "batch_kg": 100, "targets": targets}
    r = client.post(f"{API}/formulations", json=body)
    assert r.status_code == 201, r.text
    return dict(r.json())


def pdf_text(pdf: bytes) -> str:
    return " ".join(
        " ".join((p.extract_text() or "").split()) for p in PdfReader(BytesIO(pdf)).pages
    )


def test_pdf_of_a_saved_formulation_matches_the_saved_figures(
    client: TestClient, session: Session
) -> None:
    saved = make_formulation(client, {"cp": {"minimum": 20}})
    doc = report_service.build_report(session, saved["id"], today=date(2026, 12, 18))
    out = pdf_text(render_pdf(doc))

    assert "Test mix <1> & co" in out
    assert "Built 2026-12-18" in out
    # 0.7 x 500 + 0.3 x 1200 = 710 per kg; 100 kg = 71 000; 50 kg = 35 500.
    assert "Total cost, 100 kg batch MWK 71,000.00" in out
    assert "Cost per kg MWK 710.00" in out
    assert "Cost per 50 kg bag MWK 35,500.00" in out
    # 0.7 x 9 + 0.3 x 46 = 20.1, against a minimum of 20.
    assert "Crude protein 20.1 % 20 %" in out
    assert "Meets requirement" in out
    assert "Meets the 1 nutritional limit(s) it was checked against." in out
    assert "Missing nutritional data" in out
    assert "Test reference (invented)" in out
    assert "S1" in out
    assert "not automatically safe or suitable for commercial feeding" in out
    for ingredient in saved["ingredients"]:
        assert ingredient["name"] in out


def test_pdf_of_a_failing_formulation_names_the_unmet_limit(
    client: TestClient, session: Session
) -> None:
    saved = make_formulation(client, {"cp": {"minimum": 30}})
    out = pdf_text(render_pdf(report_service.build_report(session, saved["id"])))
    assert "Does not meet its constraints" in out
    assert "Crude protein: 20.1 % is below the minimum of 30 %" in out
    assert "Below minimum" in out
