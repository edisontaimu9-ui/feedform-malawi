"""Hardening found in Phase 9G: inputs at the longest length the API accepts. All data invented."""

import io
from typing import Any

import openpyxl
from fastapi.testclient import TestClient

from tests.factories import API, add_value, make_ingredient, make_supplier


def _source(client: TestClient, **overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "source_type": "published_reference",
        "title": "T" * 300,
        "publisher": "P" * 200,
        "publication_year": 2025,
        "edition": "E" * 100,
        "url": "https://example.org/" + "u" * 1980,
        "lab_name": "L" * 200,
        "sample_reference": "S" * 200,
    }
    body.update(overrides)
    r = client.post(f"{API}/data-sources", json=body)
    assert r.status_code == 201, r.text
    return dict(r.json())


def _priced(client: TestClient, name: str, source_id: int) -> int:
    supplier = make_supplier(client, f"{name[:20]} supplier")["id"]
    ingredient = make_ingredient(client, name)["id"]
    assert add_value(client, ingredient, "cp", 9, source_id).status_code == 201
    r = client.post(
        f"{API}/ingredients/{ingredient}/prices",
        json={
            "supplier_id": supplier,
            "price_per_kg": 500,
            "currency_code": "MWK",
            "effective_from": "2026-01-01",
        },
    )
    assert r.status_code == 201, r.text
    return int(ingredient)


def _specification(client: TestClient, source_id: int, name: str, version: str) -> dict[str, Any]:
    r = client.post(
        f"{API}/specifications",
        json={
            "name": name,
            "version": version,
            "feeding_stage_code": "starter",
            "breed_or_strain": "B" * 150,
            "data_source_id": source_id,
            "notes": "word " * 800,
            "requirements": {"cp": {"minimum": 5}},
        },
    )
    assert r.status_code == 201, r.text
    return dict(r.json())


def _save(
    client: TestClient, ids: list[int], spec_id: int | None, tag: str = "0"
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "name": tag + "F" * 149,
        "description": "d " * 1000,
        "ingredients": [{"ingredient_id": i, "quantity_kg": 10} for i in ids],
        "batch_kg": 10 * len(ids),
        "targets": {"cp": {"minimum": 5}},
    }
    if spec_id is not None:
        body["specification_id"] = spec_id
    r = client.post(f"{API}/formulations", json=body)
    assert r.status_code == 201, r.text
    return dict(r.json())


def test_a_specification_label_longer_than_its_column_is_shortened_not_a_500(
    client: TestClient,
) -> None:
    # "name (version v)" with a 150-character name and a 40-character version is 201 characters
    # and the column holds 200: this used to be an unhandled database error.
    source = _source(client)
    ingredient = _priced(client, "Test maize", source["id"])
    spec = _specification(client, source["id"], "Z" * 150, "V" * 40)
    saved = _save(client, [ingredient], spec["id"])
    label = saved["specification_name"]
    assert len(label) == 200
    assert label.endswith(
        " (version " + "V" * 40 + ")"
    )  # the version is never the part that is cut
    assert label.startswith("Z" * 100)
    assert "\u2026" in label


def test_a_specification_label_that_fits_is_kept_whole(client: TestClient) -> None:
    source = _source(client)
    ingredient = _priced(client, "Test maize", source["id"])
    spec = _specification(client, source["id"], "Z" * 149, "V" * 40)  # exactly 200
    saved = _save(client, [ingredient], spec["id"])
    assert saved["specification_name"] == "Z" * 149 + " (version " + "V" * 40 + ")"
    short = _specification(client, source["id"], "Broiler starter", "2")
    assert (
        _save(client, [ingredient], short["id"], "1")["specification_name"]
        == "Broiler starter (version 2)"
    )


def test_every_text_field_at_its_longest_gives_all_four_downloads(client: TestClient) -> None:
    # A source whose details run to about 2,900 characters used to make the PDF fail: the row was
    # taller than a page. The same data must give the PDF, the CSV and the workbook.
    source = _source(client)
    ids = [_priced(client, f"{i}" + "N" * 149, source["id"]) for i in range(3)]
    spec = _specification(client, source["id"], "Z" * 150, "V" * 40)
    saved = _save(client, ids, spec["id"])
    base = f"{API}/formulations/{saved['id']}"
    report = client.get(f"{base}/report")
    assert report.status_code == 200, report.text
    pdf = client.get(f"{base}/report.pdf")
    assert pdf.status_code == 200, pdf.text[:300]
    assert pdf.content.startswith(b"%PDF")
    csv_file = client.get(f"{base}/export?format=csv")
    assert csv_file.status_code == 200
    assert "u" * 1980 in csv_file.text  # the CSV carries the full address the PDF clips
    xlsx = client.get(f"{base}/export?format=xlsx")
    assert xlsx.status_code == 200
    assert openpyxl.load_workbook(io.BytesIO(xlsx.content)).sheetnames


def test_the_other_exports_handle_longest_names_too(client: TestClient) -> None:
    source = _source(client)
    ids = [_priced(client, f"{i}" + "N" * 149, source["id"]) for i in range(2)]
    run = client.post(
        f"{API}/optimisations",
        json={
            "ingredients": [{"ingredient_id": i} for i in ids],
            "batch_kg": 100,
            "targets": {"cp": {"minimum": 5}},
            "include_transport": False,
        },
    )
    assert run.status_code == 201, run.text
    for fmt in ("csv", "xlsx"):
        assert (
            client.get(f"{API}/optimisations/{run.json()['id']}/export?format={fmt}").status_code
            == 200
        )
    saved = [_save(client, [i], None, str(n))["id"] for n, i in enumerate(ids)]
    for fmt in ("csv", "xlsx"):
        r = client.post(f"{API}/comparisons/export?format={fmt}", json={"formulation_ids": saved})
        assert r.status_code == 200, r.text
    body = {
        "run_id": run.json()["id"],
        "scenarios": [{"name": "X" * 100, "include_transport": True}],
    }
    for fmt in ("csv", "xlsx"):
        assert (
            client.post(f"{API}/sensitivity-analyses/export?format={fmt}", json=body).status_code
            == 200
        )
