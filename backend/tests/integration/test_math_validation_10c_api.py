"""Phase 10C: the numbers survive the whole path (database, API, saved record, report,
CSV, Excel and PDF). Everything is recomputed here with exact fractions from the values that
were entered; all names, values and prices are invented test data."""

import csv
import io
import random
from collections.abc import Iterable
from decimal import Decimal
from fractions import Fraction
from typing import Any

import openpyxl
from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.domain.formulation import Target
from app.domain.optimisation import OptimiserIngredient
from tests.factories import API, add_value, make_ingredient, make_source, make_supplier
from tests.unit.test_math_validation_10c import oracle_optimum, spec_from_inputs

D = Decimal
FORMULATIONS = f"{API}/formulations"
RUNS = f"{API}/optimisations"


def fr(value: object) -> Fraction:
    return Fraction(str(value))


def fsum(items: Iterable[Fraction]) -> Fraction:
    return sum(items, Fraction(0))


def set_price(client: TestClient, ingredient: int, supplier: int, per_kg: str) -> None:
    r = client.post(
        f"{API}/ingredients/{ingredient}/prices",
        json={
            "supplier_id": supplier,
            "price_per_kg": per_kg,
            "currency_code": "MWK",
            "effective_from": "2026-01-01",
        },
    )
    assert r.status_code == 201, r.text


def build_ingredients(client: TestClient, seed: int, count: int = 4) -> list[dict[str, Any]]:
    """Ingredients with protein and energy values and two supplier prices each."""
    rng = random.Random(seed)
    source = make_source(client, title=f"Invented source {seed}")["id"]
    suppliers = [make_supplier(client, f"Supplier {seed}-{n}")["id"] for n in (1, 2)]
    made = []
    for n in range(count):
        cp = D(rng.randint(100, 4800)) / 100
        me = D(rng.randint(1200, 3400))
        prices = [D(rng.randint(10000, 90000)) / 100 for _ in suppliers]
        ingredient = make_ingredient(client, f"Test ingredient {seed}-{n}")["id"]
        assert add_value(client, ingredient, "cp", float(cp), source).status_code == 201
        assert add_value(client, ingredient, "me_poultry", float(me), source).status_code == 201
        for supplier, p in zip(suppliers, prices, strict=True):
            set_price(client, ingredient, supplier, str(p))
        made.append({"id": ingredient, "cp": cp, "me": me, "cheapest": min(prices)})
    return made


# ---- prices ----


def test_each_ingredient_is_priced_at_its_cheapest_supplier(client: TestClient) -> None:
    made = build_ingredients(client, seed=11)
    quantities = [D("12.5"), D("40"), D("7.25"), D("40.25")]
    body = {
        "ingredients": [
            {"ingredient_id": m["id"], "quantity_kg": float(q)}
            for m, q in zip(made, quantities, strict=True)
        ]
    }
    r = client.post(f"{API}/calculations/analyse", json=body)
    assert r.status_code == 200, r.text
    out = r.json()
    total_kg = sum(quantities, D(0))
    exact_total = fsum(fr(q) * fr(m["cheapest"]) for m, q in zip(made, quantities, strict=True))
    for line, m, q in zip(out["ingredients"], made, quantities, strict=True):
        assert fr(line["price"]["price_per_kg"]) == fr(m["cheapest"])
        assert fr(line["cost"]) == round(fr(q) * fr(m["cheapest"]), 2)
    assert fr(out["cost"]["total"]) == round(exact_total, 2)
    assert fr(out["cost"]["per_kg"]) == round(exact_total / fr(total_kg), 2)
    for q, line in zip(quantities, out["ingredients"], strict=True):
        assert abs(fr(line["inclusion_pct"]) - fr(q) / fr(total_kg) * 100) < Fraction(1, 10**9)
    exact_cp = fsum(fr(q) * fr(m["cp"]) for m, q in zip(made, quantities, strict=True)) / fr(
        total_kg
    )
    cp = next(n for n in out["nutrients"] if n["code"] == "cp")
    assert abs(fr(cp["value"]) - exact_cp) < Fraction(1, 10**9)


def test_a_price_change_changes_the_cost_by_exactly_the_difference(client: TestClient) -> None:
    made = build_ingredients(client, seed=12, count=2)
    lines = [
        {"ingredient_id": made[0]["id"], "quantity_kg": 60},
        {"ingredient_id": made[1]["id"], "quantity_kg": 40},
    ]
    before = client.post(f"{API}/calculations/analyse", json={"ingredients": lines}).json()
    cheaper = make_supplier(client, "Undercutter")["id"]
    new_price = made[0]["cheapest"] - D("1.25")
    set_price(client, made[0]["id"], cheaper, str(new_price))
    after = client.post(f"{API}/calculations/analyse", json={"ingredients": lines}).json()
    assert fr(before["cost"]["total"]) - fr(after["cost"]["total"]) == fr("1.25") * 60


# ---- the optimiser through the API ----


def test_optimisation_api_agrees_with_the_exact_oracle(client: TestClient) -> None:
    statuses = []
    for seed in (21, 22, 23, 24, 25, 26):
        made = build_ingredients(client, seed)
        rng = random.Random(seed)
        cps = [m["cp"] for m in made]
        mes = [m["me"] for m in made]
        cp_min = (min(cps) + (max(cps) - min(cps)) * D(rng.randint(30, 95)) / 100).quantize(
            D("0.01")
        )
        me_min = (min(mes) + (max(mes) - min(mes)) * D(rng.randint(10, 80)) / 100).quantize(D("1"))
        targets = {"cp": {"minimum": float(cp_min)}, "me_poultry": {"minimum": float(me_min)}}
        r = client.post(
            RUNS,
            json={
                "ingredients": [{"ingredient_id": m["id"]} for m in made],
                "batch_kg": 1000,
                "targets": targets,
            },
        )
        assert r.status_code == 201, r.text
        run = r.json()
        oracle = oracle_optimum(
            spec_from_inputs(
                D(1000),
                [
                    OptimiserIngredient(
                        str(m["id"]),
                        "x",
                        m["cheapest"],
                        {"cp": m["cp"], "me_poultry": m["me"]},
                    )
                    for m in made
                ],
                {"cp": Target(cp_min, None), "me_poultry": Target(D(me_min), None)},
            )
        )
        statuses.append(run["status"])
        if oracle is None:
            assert run["status"] == "infeasible", seed
            assert run["result"]["diagnosis"] is not None
            continue
        assert run["status"] == "optimal", (seed, run["result"]["message"])
        got = fr(run["result"]["total_cost"])
        assert got >= oracle, seed
        allowance = fsum(fr(m["cheapest"]) for m in made) * Fraction(1, 1000)
        if run["result"]["tightened_for_rounding"]:
            # documented: the limits were moved inward so whole grams still meet them
            allowance = max(allowance, oracle * Fraction(5, 1000))
        assert got - oracle <= allowance, (seed, float(got - oracle), float(allowance))
        qty = {i["key"]: fr(i["quantity_kg"]) for i in run["result"]["ingredients"]}
        assert fsum(qty.values()) == 1000
        for code, key in (("cp", "cp"), ("me_poultry", "me")):
            value = fsum(qty[str(m["id"])] * fr(m[key]) for m in made) / 1000
            assert value >= fr(targets[code]["minimum"]), (seed, code)
    assert "optimal" in statuses


def test_same_request_same_answer(client: TestClient) -> None:
    made = build_ingredients(client, seed=31)
    body: dict[str, Any] = {
        "ingredients": [{"ingredient_id": m["id"]} for m in made],
        "batch_kg": 250,
        "targets": {"cp": {"minimum": 12}},
    }
    first = client.post(RUNS, json=body).json()
    second = client.post(RUNS, json=body).json()
    assert first["status"] == second["status"]
    assert first["result"] == second["result"]
    body["ingredients"] = body["ingredients"][::-1]
    third = client.post(RUNS, json=body).json()
    assert third["result"]["ingredients"] == first["result"]["ingredients"]
    assert third["result"]["total_cost"] == first["result"]["total_cost"]


# ---- saved record, report and exports all carry the same figures ----


def test_saved_optimised_formulation_report_and_exports_agree(client: TestClient) -> None:
    made = build_ingredients(client, seed=41)
    cps = sorted(m["cp"] for m in made)
    target = (cps[0] + (cps[-1] - cps[0]) / 2).quantize(D("0.01"))
    run = client.post(
        RUNS,
        json={
            "ingredients": [{"ingredient_id": m["id"]} for m in made],
            "batch_kg": 500,
            "targets": {"cp": {"minimum": float(target)}},
        },
    ).json()
    assert run["status"] == "optimal", run["result"]["message"]
    saved_resp = client.post(f"{RUNS}/{run['id']}/save", json={"name": "Validation mix"})
    assert saved_resp.status_code == 201, saved_resp.text
    saved = saved_resp.json()

    # retrieval returns exactly what saving returned
    assert client.get(f"{FORMULATIONS}/{saved['id']}").json() == saved
    listed = client.get(FORMULATIONS).json()
    assert saved["id"] in [f["id"] for f in listed["items"]]

    # saved figures equal the optimiser's, and an independent recomputation
    price = {m["id"]: m["cheapest"] for m in made}
    cp_value = {m["id"]: m["cp"] for m in made}
    quantities = {i["ingredient_id"]: fr(i["quantity_kg"]) for i in saved["ingredients"]}
    assert fsum(quantities.values()) == 500
    exact_cost = fsum(q * fr(price[i]) for i, q in quantities.items())
    assert fr(saved["total_cost"]) == round(exact_cost, 2)
    assert fr(saved["cost_per_kg"]) == round(exact_cost / 500, 2)
    assert abs(fr(saved["total_cost"]) - fr(run["result"]["total_cost"])) <= Fraction(1, 100)
    exact_cp = fsum(q * fr(cp_value[i]) for i, q in quantities.items()) / 500
    cp = next(n for n in saved["nutrients"] if n["nutrient_code"] == "cp")
    assert abs(fr(cp["value"]) - exact_cp) < Fraction(1, 10**9)
    assert fr(cp["value"]) >= fr(target)
    assert saved["adequacy_status"] == "meets"

    # the report restates the saved record
    doc = client.get(f"{FORMULATIONS}/{saved['id']}/report").json()
    assert doc["cost"]["total"] == saved["total_cost"]
    assert doc["cost"]["per_kg"] == saved["cost_per_kg"]
    assert doc["cost"]["per_50kg"] == str(round(D(saved["cost_per_kg"]) * 50, 2))
    assert doc["cost"]["per_100kg"] == str(round(D(saved["cost_per_kg"]) * 100, 2))
    assert [
        (i["ingredient_id"], i["quantity_kg"], i["price_per_kg"]) for i in doc["ingredients"]
    ] == [(i["ingredient_id"], i["quantity_kg"], i["price_per_kg"]) for i in saved["ingredients"]]
    assert abs(fsum(fr(i["inclusion_pct"]) for i in doc["ingredients"]) - 100) < Fraction(1, 10**6)
    rep_cp = next(n for n in doc["nutrients"] if n["nutrient_code"] == "cp")
    assert rep_cp["value"] == cp["value"] and rep_cp["status"] == "meets"

    # CSV carries the report's figures
    text = client.get(f"{FORMULATIONS}/{saved['id']}/export", params={"format": "csv"}).text
    rows = list(csv.reader(io.StringIO(text)))
    assert ["Cost per kg", doc["cost"]["per_kg"]] in rows
    assert ["Cost per 50 kg bag", doc["cost"]["per_50kg"]] in rows
    assert ["Cost per 100 kg", doc["cost"]["per_100kg"]] in rows

    # Excel carries them too
    xlsx = client.get(f"{FORMULATIONS}/{saved['id']}/export", params={"format": "xlsx"}).content
    wb = openpyxl.load_workbook(io.BytesIO(xlsx))
    cost = {r[0].value: r[1].value for r in wb["Cost"].iter_rows(min_row=2)}
    assert D(str(cost["Cost per kg"])) == D(doc["cost"]["per_kg"])
    assert D(str(cost["Cost per 100 kg"])) == D(doc["cost"]["per_100kg"])

    # and so does the PDF
    pdf = client.get(f"{FORMULATIONS}/{saved['id']}/report.pdf").content
    pdf_text = " ".join(
        " ".join((p.extract_text() or "").split()) for p in PdfReader(io.BytesIO(pdf)).pages
    )
    assert f"Cost per kg MWK {D(doc['cost']['per_kg']):,.2f}" in pdf_text
    assert f"Cost per 50 kg bag MWK {D(doc['cost']['per_50kg']):,.2f}" in pdf_text


def test_manual_formulation_numbers_match_exact_fractions(client: TestClient) -> None:
    made = build_ingredients(client, seed=51)
    quantities = [D("100.125"), D("200.5"), D("49.375"), D("150")]
    batch = sum(quantities, D(0))
    r = client.post(
        FORMULATIONS,
        json={
            "name": "Manual check",
            "ingredients": [
                {"ingredient_id": m["id"], "quantity_kg": float(q)}
                for m, q in zip(made, quantities, strict=True)
            ],
            "batch_kg": float(batch),
            "targets": {"cp": {"minimum": 5}},
        },
    )
    assert r.status_code == 201, r.text
    saved = r.json()
    exact_cost = fsum(fr(q) * fr(m["cheapest"]) for m, q in zip(made, quantities, strict=True))
    assert fr(saved["total_cost"]) == round(exact_cost, 2)
    exact_cp = fsum(fr(q) * fr(m["cp"]) for m, q in zip(made, quantities, strict=True)) / fr(batch)
    cp = next(n for n in saved["nutrients"] if n["nutrient_code"] == "cp")
    assert abs(fr(cp["value"]) - exact_cp) < Fraction(1, 10**9)
    expected = "meets" if exact_cp >= 5 else "fails"
    assert saved["adequacy_status"] == expected
