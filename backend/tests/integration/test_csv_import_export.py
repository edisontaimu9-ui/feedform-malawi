import csv
import io
from typing import Any

from fastapi.testclient import TestClient
from httpx import Response

from tests.factories import API, add_value, category_id, make_ingredient, make_source


def _header(client: TestClient) -> list[str]:
    text = client.get(f"{API}/ingredients/import-template").text
    return next(csv.reader(io.StringIO(text)))


def _csv(client: TestClient, rows: list[dict[str, Any]], header: list[str] | None = None) -> str:
    cols = header or _header(client)
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=cols, lineterminator="\n", extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
    return out.getvalue()


def _post(client: TestClient, text: str | bytes, validate_only: bool = False) -> Response:
    content = text.encode() if isinstance(text, str) else text
    return client.post(
        f"{API}/ingredients/import?validate_only={'true' if validate_only else 'false'}",
        content=content,
        headers={"content-type": "text/csv"},
    )


def _row(**kw: Any) -> dict[str, Any]:
    base = {
        "name": "Test import grain",
        "category_code": "energy_source",
        "data_source_type": "user_estimate",
        "data_source_title": "Illustrative test source (not real data)",
    }
    base.update(kw)
    return base


def _by_name(client: TestClient, name: str) -> dict[str, Any]:
    items = client.get(f"{API}/ingredients?q={name}&status=all").json()["items"]
    assert items, name
    return client.get(f"{API}/ingredients/{items[0]['id']}").json()


def _value(detail: dict[str, Any], code: str) -> Any:
    e = next(e for e in detail["nutrients"] if e["nutrient"]["code"] == code)
    return e["selected"]["value"] if e["selected"] else None


def test_template_has_fixed_columns_then_all_nutrient_codes(client: TestClient) -> None:
    h = _header(client)
    assert h[:2] == ["name", "category_code"]
    assert "data_source_type" in h and "analysis_date" in h
    nutrients = [n["code"] for n in client.get(f"{API}/nutrients").json()]
    assert h[-len(nutrients) :] == nutrients


def test_import_creates_ingredient_and_selected_values(client: TestClient) -> None:
    text = _csv(
        client, [_row(cp="12.5", me_poultry="3000", description="d", max_inclusion_pct="30")]
    )
    r = _post(client, text)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["committed"] is True and body["errors"] == []
    assert (body["ingredients_created"], body["values_added"], body["values_selected"]) == (1, 2, 2)
    assert body["data_sources_created"] == 1
    d = _by_name(client, "Test import grain")
    assert _value(d, "cp") == 12.5 and _value(d, "me_poultry") == 3000
    assert d["default_max_inclusion_pct"] == 30
    assert (
        next(e for e in d["nutrients"] if e["nutrient"]["code"] == "cp")["selected"][
            "verification_status"
        ]
        == "estimated"
    )


def test_validate_only_reports_but_writes_nothing(client: TestClient) -> None:
    r = _post(client, _csv(client, [_row(cp="10")]), validate_only=True)
    body = r.json()
    assert body["validate_only"] is True and body["committed"] is False and body["errors"] == []
    assert body["ingredients_created"] == 1 and body["values_added"] == 1
    assert client.get(f"{API}/ingredients?status=all").json()["total"] == 0
    assert client.get(f"{API}/data-sources").json()["total"] == 0


def test_blank_cell_is_missing_zero_is_zero(client: TestClient) -> None:
    _post(client, _csv(client, [_row(cp="", fibre_crude="0", fat="2")]))
    d = _by_name(client, "Test import grain")
    assert _value(d, "cp") is None and _value(d, "fibre_crude") == 0 and _value(d, "fat") == 2
    assert next(e for e in d["nutrients"] if e["nutrient"]["code"] == "cp")["status"] == "missing"


def test_unknown_and_missing_columns_rejected(client: TestClient) -> None:
    h = _header(client) + ["lys_totl"]
    r = _post(client, _csv(client, [_row(lys_totl="1")], header=h)).json()
    assert r["committed"] is False
    assert "Unknown column" in r["errors"][0]["issue"] and "lys_totl" in r["errors"][0]["issue"]
    r = _post(client, "name,cp\nX,1\n").json()
    assert "Missing required column" in r["errors"][0]["issue"]


def test_bad_numbers_report_row_and_column(client: TestClient) -> None:
    text = _csv(
        client,
        [
            _row(name="Test ok", cp="10"),
            _row(name="Test bad", cp="1,5"),
            _row(name="Test nan", fat="nan"),
        ],
    )
    body = _post(client, text).json()
    assert body["committed"] is False
    issues = {(e["row"], e["column"]) for e in body["errors"]}
    assert issues == {(3, "cp"), (4, "fat")}
    assert client.get(f"{API}/ingredients?status=all").json()["total"] == 0


def test_all_or_nothing_when_any_row_fails_rules(client: TestClient) -> None:
    text = _csv(client, [_row(name="Test good", cp="10"), _row(name="Test over", cp="150")])
    body = _post(client, text).json()
    assert body["committed"] is False
    assert [(e["row"], e["column"]) for e in body["errors"]] == [(3, "value")]
    assert client.get(f"{API}/ingredients?status=all").json()["total"] == 0


def test_provenance_rules_apply_to_import(client: TestClient) -> None:
    rows = [
        _row(
            name="Test lab no name",
            data_source_type="laboratory",
            data_source_title="L",
            cp="10",
            analysis_date="2025-01-01",
        ),
        _row(
            name="Test lab no date",
            data_source_type="laboratory",
            data_source_title="L2",
            lab_name="Lab",
            cp="10",
        ),
        _row(name="Test est verified", cp="10", verification_status="verified"),
        _row(name="Test no source", data_source_type="", data_source_title="", cp="10"),
        _row(
            name="Test bad date",
            data_source_type="laboratory",
            data_source_title="L3",
            lab_name="Lab",
            cp="10",
            analysis_date="01/02/2025",
        ),
        _row(
            name="Test supplier verified",
            data_source_type="supplier_provided",
            data_source_title="S",
            cp="10",
            verification_status="verified",
        ),
    ]
    body = _post(client, _csv(client, rows)).json()
    got = {(e["row"], e["column"]) for e in body["errors"]}
    assert (2, "lab_name") in got
    assert (3, "analysis_date") in got
    assert (4, "verification_status") in got
    assert (5, "data_source_type") in got
    assert (6, "analysis_date") in got
    assert (7, "verification_status") in got
    assert body["committed"] is False


def test_unknown_category(client: TestClient) -> None:
    body = _post(client, _csv(client, [_row(category_code="nonsense", cp="1")])).json()
    assert body["errors"][0]["column"] == "category_code" and body["committed"] is False


def test_existing_ingredient_is_matched_not_modified(client: TestClient) -> None:
    ing = make_ingredient(client, "Test import grain", description="original")
    src = make_source(client, title="Earlier source")
    add_value(client, ing["id"], "cp", 10, src["id"])
    body = _post(client, _csv(client, [_row(description="CHANGED", cp="11", fat="3")])).json()
    assert body["committed"] is True
    assert (body["ingredients_created"], body["ingredients_matched"]) == (0, 1)
    assert body["warnings"] and "attributes were not changed" in body["warnings"][0]["issue"]
    d = _by_name(client, "Test import grain")
    assert d["description"] == "original"
    assert _value(d, "cp") == 10  # existing selection preserved
    assert _value(d, "fat") == 3  # no previous selection -> auto-selected
    assert (body["values_selected"], body["values_not_selected"]) == (1, 1)
    cp_entry = next(e for e in d["nutrients"] if e["nutrient"]["code"] == "cp")
    assert [a["value"] for a in cp_entry["alternatives"]] == [11]


def test_reimporting_the_same_file_is_refused(client: TestClient) -> None:
    text = _csv(client, [_row(cp="10")])
    assert _post(client, text).json()["committed"] is True
    again = _post(client, text).json()
    assert again["committed"] is False
    assert "already has a value" in again["errors"][0]["issue"]


def test_same_ingredient_two_sources_in_one_file(client: TestClient) -> None:
    rows = [
        _row(cp="10", data_source_title="Source A"),
        _row(cp="11", data_source_title="Source B"),
    ]
    body = _post(client, _csv(client, rows)).json()
    assert body["committed"] is True
    assert (body["ingredients_created"], body["data_sources_created"], body["values_added"]) == (
        1,
        2,
        2,
    )
    assert (body["values_selected"], body["values_not_selected"]) == (1, 1)
    assert _value(_by_name(client, "Test import grain"), "cp") == 10


def test_identical_source_rows_reuse_one_source(client: TestClient) -> None:
    rows = [_row(name="Test one", cp="10"), _row(name="Test two", cp="11")]
    body = _post(client, _csv(client, rows)).json()
    assert body["data_sources_created"] == 1 and body["ingredients_created"] == 2


def test_duplicate_value_inside_file_is_rejected(client: TestClient) -> None:
    rows = [_row(cp="10"), _row(cp="12")]
    body = _post(client, _csv(client, rows)).json()
    assert body["committed"] is False
    assert any(
        "repeat" in e["issue"] or "already has a value" in e["issue"] for e in body["errors"]
    )


def test_ingredient_row_without_values_needs_no_source(client: TestClient) -> None:
    rows = [{"name": "Test bare", "category_code": "oil_fat"}]
    body = _post(client, _csv(client, rows)).json()
    assert (
        body["committed"] is True and body["ingredients_created"] == 1 and body["values_added"] == 0
    )


def test_bom_crlf_and_header_case_tolerated(client: TestClient) -> None:
    text = "\ufeffName,Category_Code,CP,data_source_type,data_source_title\r\nTest bom,energy_source,9,user_estimate,Illustrative\r\n"
    body = _post(client, text.encode("utf-8")).json()
    assert body["committed"] is True, body


def test_file_level_errors(client: TestClient) -> None:
    assert (
        _post(client, b"\xff\xfe\x00bad").json()["errors"][0]["issue"]
        == "File must be UTF-8 encoded"
    )
    assert _post(client, "").json()["committed"] is False
    long = _post(client, "name,category_code\nX,energy_source,extra\n").json()
    assert long["committed"] is False
    big = client.post(
        f"{API}/ingredients/import", content=b"a" * 1_000_001, headers={"content-type": "text/csv"}
    )
    assert big.status_code == 413 and big.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


# ---- export ----


def test_export_has_header_and_neutralises_formula_injection(client: TestClient) -> None:
    make_ingredient(client, "=SUM(A1)", description="@cmd", category_id=category_id(client))
    r = client.get(f"{API}/ingredients/export")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert rows[0]["name"] == "'=SUM(A1)" and rows[0]["description"] == "'@cmd"


def test_export_excludes_inactive_unless_asked(client: TestClient) -> None:
    make_ingredient(client, "Test keep")
    b = make_ingredient(client, "Test gone")
    client.post(f"{API}/ingredients/{b['id']}/deactivate")

    def names(url: str) -> list[str]:
        return [r["name"] for r in csv.DictReader(io.StringIO(client.get(url).text))]

    assert names(f"{API}/ingredients/export") == ["Test keep"]
    assert sorted(names(f"{API}/ingredients/export?include_inactive=true")) == [
        "Test gone",
        "Test keep",
    ]


def test_export_then_import_roundtrip(client: TestClient) -> None:
    ing = make_ingredient(
        client, "Test roundtrip", default_max_inclusion_pct=25, max_inclusion_rationale="why"
    )
    lab = make_source(
        client,
        source_type="laboratory",
        title="Lab report 1",
        lab_name="Test Lab",
        sample_reference="S-1",
    )
    ref = make_source(
        client,
        source_type="published_reference",
        title="Tables",
        publication_year=2019,
        publisher="Pub",
    )
    add_value(
        client,
        ing["id"],
        "cp",
        21.5,
        lab["id"],
        analysis_date="2025-02-03",
        verification_status="verified",
    )
    add_value(
        client,
        ing["id"],
        "fat",
        4,
        lab["id"],
        analysis_date="2025-02-03",
        verification_status="verified",
    )
    add_value(client, ing["id"], "me_poultry", 2900, ref["id"])
    exported = client.get(f"{API}/ingredients/export").text

    assert client.delete(f"{API}/ingredients/{ing['id']}?confirm=true").status_code == 204
    body = _post(client, exported).json()
    assert body["committed"] is True, body
    assert body["data_sources_created"] == 0  # existing sources are reused
    d = _by_name(client, "Test roundtrip")
    assert (_value(d, "cp"), _value(d, "fat"), _value(d, "me_poultry")) == (21.5, 4, 2900)
    cp = next(e for e in d["nutrients"] if e["nutrient"]["code"] == "cp")["selected"]
    assert cp["verification_status"] == "verified" and cp["analysis_date"] == "2025-02-03"
    assert (
        cp["data_source"]["lab_name"] == "Test Lab"
        and cp["data_source"]["sample_reference"] == "S-1"
    )
    assert d["default_max_inclusion_pct"] == 25 and d["max_inclusion_rationale"] == "why"
