"""Export a formulation report as CSV or Excel (Phase 9D).

Input is the report document of Phase 9A and nothing else: this module reads no database and
calculates no nutrient value, price or cost. Both formats are built from the same list of tables,
so a CSV and a workbook of the same report always carry the same figures.

Rules:
- A missing value is an empty cell, never zero. The status columns say why it is empty.
- Numbers are written as stored (no rounding, no trailing zeros, no thousands separators). Money
  has at least two decimals in the CSV; the workbook shows money with two decimals and a
  thousands separator but keeps the full stored value in the cell.
- Text is never run as a formula. In the CSV a text cell that starts with =, +, - or @ gets a
  leading apostrophe (as in the ingredient export); in the workbook every text cell is stored as
  text.
- The same report gives the same bytes (the workbook's dates and zip timestamps are fixed).
"""

import csv
import io
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.writer.excel import ExcelWriter

from app.schemas.report import ReportDocument

_METHODS = {"manual": "Manual", "pearson": "Pearson Square", "optimised": "Least-cost optimiser"}
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_MAX_CELL_CHARS = 32_767  # the Excel limit for one cell
_FIXED_ZIP_TIME = (1980, 1, 1, 0, 0, 0)
_MONEY_FORMAT = "#,##0.00"


@dataclass(frozen=True)
class Num:
    """A number cell. `places` is the least number of decimals shown (2 for money)."""

    value: Decimal
    places: int = 0


Cell = str | Num | None


@dataclass(frozen=True)
class Table:
    title: str  # the CSV section title and the worksheet name (31 characters at most)
    columns: list[str]
    rows: list[list[Cell]]


def _money(value: Decimal | None) -> Cell:
    return None if value is None else Num(value, 2)


def _plain(value: Decimal, places: int = 0) -> str:
    """The number as stored: no exponent, no trailing zeros, at least `places` decimals.
    A zero is always plain 0: a negative zero (for example a difference that rounds away) would
    otherwise be written as -0."""
    text = "0" if value == 0 else format(value.normalize(), "f")
    if places:
        whole, _, frac = text.partition(".")
        text = f"{whole}.{frac.ljust(places, '0')}"
    return text


def _yes_no(flag: bool) -> str:
    return "Yes" if flag else "No"


def _spec_text(doc: ReportDocument) -> str:
    spec = doc.specification
    if spec is None:
        return "None linked"
    return spec.saved_as or f"{spec.name} (version {spec.version})"


# ---- the tables ----


def _summary(doc: ReportDocument) -> Table:
    saved = doc.saved_at.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")
    rows: list[list[Cell]] = [
        ["Formulation", doc.name],
        ["Description", doc.description],
        ["Formulation ID", Num(Decimal(doc.formulation_id))],
        ["Report date", doc.generated_on.isoformat()],
        ["Formulation saved", saved],
        ["Method", _METHODS.get(doc.method, doc.method)],
        ["Feeding stage", doc.feeding_stage or "Not set"],
        ["Batch size (kg)", Num(doc.batch_size_kg)],
        ["Currency", doc.currency],
        ["Price date", doc.price_date.isoformat()],
        ["Transport in prices", "Included" if doc.transport_included else "Not included"],
        ["Specification", _spec_text(doc)],
        ["Nutritional adequacy", doc.adequacy.label],
        ["Adequacy statement", doc.adequacy.statement],
    ]
    return Table("Summary", ["Item", "Value"], rows)


def _ingredients(doc: ReportDocument) -> Table:
    columns = [
        "Ingredient",
        "Quantity (kg)",
        "Inclusion (%)",
        f"Price per kg ({doc.currency})",
        "Supplier",
    ]
    rows: list[list[Cell]] = [
        [i.name, Num(i.quantity_kg), Num(i.inclusion_pct), _money(i.price_per_kg), i.supplier_name]
        for i in doc.ingredients
    ]
    return Table("Ingredients", columns, rows)


def _nutrients(doc: ReportDocument) -> Table:
    columns = [
        "Code",
        "Nutrient",
        "Unit",
        "Value",
        "Minimum",
        "Maximum",
        "Status",
        "Weakest data basis",
        "Ingredients with no value",
    ]

    def num(value: Decimal | None) -> Cell:
        return None if value is None else Num(value)

    rows: list[list[Cell]] = [
        [
            n.nutrient_code,
            n.nutrient_name,
            n.unit_label,
            num(n.value),
            num(n.minimum),
            num(n.maximum),
            n.status_label,
            n.lowest_verification_label,
            "; ".join(n.missing_ingredients) or None,
        ]
        for n in doc.nutrients
    ]
    return Table("Nutrients", columns, rows)


def _cost(doc: ReportDocument) -> Table:
    c = doc.cost
    rows: list[list[Cell]] = [
        ["Cost status", "Complete" if c.status == "complete" else "Incomplete"],
        ["Currency", c.currency],
        ["Total cost of the batch", _money(c.total)],
        ["Cost per kg", _money(c.per_kg)],
        ["Cost per 50 kg bag", _money(c.per_50kg)],
        ["Cost per 100 kg", _money(c.per_100kg)],
    ]
    if c.missing_price_ingredients:
        rows.append(["Ingredients with no price", "; ".join(c.missing_price_ingredients)])
    return Table("Cost", ["Item", "Value"], rows)


def _specification(doc: ReportDocument) -> Table | None:
    s = doc.specification
    if s is None:
        return None
    rows: list[list[Cell]] = [
        ["Specification", _spec_text(doc)],
        ["Status", s.status.capitalize()],
        ["Feeding stage", s.feeding_stage],
        ["Breed or strain", s.breed_or_strain],
        ["Source", s.source_title],
        ["Source type", s.source_type_label],
        ["Publisher", s.publisher],
        [
            "Publication year",
            None if s.publication_year is None else Num(Decimal(s.publication_year)),
        ],
        ["Edition", s.edition],
        ["Digestible amino acid basis", s.digestible_basis],
        ["Edited after approval", _yes_no(s.is_user_edited)],
        ["Changed after this formulation was saved", _yes_no(s.changed_since_saved)],
    ]
    return Table("Specification", ["Item", "Value"], rows)


def _sources(doc: ReportDocument) -> Table | None:
    if not doc.data_sources:
        return None
    columns = [
        "Source ID",
        "Type",
        "Title",
        "Publisher",
        "Year",
        "Edition",
        "URL",
        "Laboratory",
        "Sample reference",
    ]
    rows: list[list[Cell]] = [
        [
            Num(Decimal(s.id)),
            s.source_type_label,
            s.title,
            s.publisher,
            None if s.publication_year is None else Num(Decimal(s.publication_year)),
            s.edition,
            s.url,
            s.lab_name,
            s.sample_reference,
        ]
        for s in doc.data_sources
    ]
    return Table("Data sources", columns, rows)


def _values(doc: ReportDocument) -> Table | None:
    if not doc.ingredient_sources:
        return None
    columns = [
        "Ingredient",
        "Nutrient code",
        "Nutrient",
        "Unit",
        "Value",
        "Source ID",
        "Verification",
        "Analysis date",
        "Changed after saving",
    ]
    rows: list[list[Cell]] = []
    for ingredient in doc.ingredient_sources:
        if not ingredient.values:
            empty: list[Cell] = [ingredient.name, None, "No sourced values recorded"]
            rows.append(empty + [None] * 6)
            continue
        for v in ingredient.values:
            rows.append(
                [
                    ingredient.name,
                    v.nutrient_code,
                    v.nutrient_name,
                    v.unit_label,
                    Num(v.value),
                    Num(Decimal(v.source_id)),
                    v.verification_label,
                    v.analysis_date.isoformat() if v.analysis_date else None,
                    _yes_no(v.changed_since_saved),
                ]
            )
    return Table("Ingredient values", columns, rows)


def _notes(doc: ReportDocument) -> Table:
    rows: list[list[Cell]] = []
    rows += [["Limit not met", text] for text in doc.adequacy.not_met]
    rows += [["Data missing", text] for text in doc.adequacy.data_missing]
    rows += [["Note", text] for text in doc.notes]
    rows.append(["Safety notice", doc.notice])
    return Table("Notes", ["Type", "Text"], rows)


def build_tables(doc: ReportDocument) -> list[Table]:
    """The report as tables, in the order of the PDF. Sections with nothing in them are left out."""
    candidates = [
        _summary(doc),
        _ingredients(doc),
        _nutrients(doc),
        _cost(doc),
        _specification(doc),
        _sources(doc),
        _values(doc),
        _notes(doc),
    ]
    return [t for t in candidates if t is not None]


# ---- CSV ----


def _csv_text(value: str | None) -> str:
    if not value:
        return ""
    return "'" + value if value.startswith(_FORMULA_PREFIXES) else value


def _csv_cell(cell: Cell) -> str:
    if isinstance(cell, Num):
        return _plain(cell.value, cell.places)
    return _csv_text(cell)


def write_csv(tables: list[Table]) -> str:
    """One CSV: for each section a title row, a header row, the rows, then a blank row."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    for number, table in enumerate(tables):
        if number:
            writer.writerow([])
        writer.writerow([_csv_text(table.title)])
        writer.writerow([_csv_text(c) for c in table.columns])
        for row in table.rows:
            writer.writerow([_csv_cell(c) for c in row])
    return out.getvalue()


def render_csv(doc: ReportDocument) -> str:
    return write_csv(build_tables(doc))


# ---- Excel ----


def _xlsx_text(value: str) -> str:
    """Text safe for a worksheet cell: characters XML cannot hold become ?, and the Excel
    limit of 32,767 characters per cell is respected."""
    return str(ILLEGAL_CHARACTERS_RE.sub("?", value))[:_MAX_CELL_CHARS]


def _put(ws: Any, row: int, column: int, cell: Cell) -> None:
    target = ws.cell(row=row, column=column)
    if cell is None:
        return
    if isinstance(cell, Num):
        # Decimal is written exactly as stored; it is never turned into a float.
        target.value = Decimal(_plain(cell.value, cell.places))
        if cell.places:
            target.number_format = _MONEY_FORMAT
        return
    target.value = _xlsx_text(cell)
    # A string that starts with "=" would otherwise be saved as a formula.
    target.data_type = "s"
    target.alignment = Alignment(vertical="top", wrap_text=True)


def _fix_zip_times(data: bytes) -> bytes:
    """Rewrite the archive with a fixed timestamp on every entry, so the bytes are repeatable."""
    out = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(data)) as source,
        zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target,
    ):
        for info in source.infolist():
            fixed = zipfile.ZipInfo(info.filename, date_time=_FIXED_ZIP_TIME)
            fixed.compress_type = zipfile.ZIP_DEFLATED
            fixed.external_attr = info.external_attr
            target.writestr(fixed, source.read(info.filename))
    return out.getvalue()


def write_xlsx(tables: list[Table], title: str, stamp: datetime) -> bytes:
    """One workbook with a worksheet for each table. `stamp` is written as the creation and
    modification time (naive UTC), so the same tables always give the same bytes."""
    wb = Workbook()
    wb.remove(wb.active)
    header_font = Font(bold=True)
    header_fill = PatternFill("solid", start_color="E6EBF0")
    for table in tables:
        ws = wb.create_sheet(table.title)
        for c, name in enumerate(table.columns, start=1):
            head = ws.cell(row=1, column=c, value=_xlsx_text(name))
            head.font = header_font
            head.fill = header_fill
            head.alignment = Alignment(vertical="top", wrap_text=True)
        for r, row in enumerate(table.rows, start=2):
            for c, cell in enumerate(row, start=1):
                _put(ws, r, c, cell)
        ws.freeze_panes = "A2"
        for c, name in enumerate(table.columns, start=1):
            longest = max(
                [len(name)]
                + [
                    len(_plain(x.value, x.places) if isinstance(x, Num) else x or "")
                    for x in (row[c - 1] for row in table.rows)
                ]
            )
            ws.column_dimensions[get_column_letter(c)].width = min(max(longest + 2, 10), 60)
    wb.properties.creator = "FeedForm Malawi"
    wb.properties.title = _xlsx_text(title)[:255]
    wb.properties.created = stamp
    wb.properties.modified = stamp
    buffer = io.BytesIO()
    # Not wb.save(): that stamps the time of saving into the file, so no two files would match.
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
        ExcelWriter(wb, archive).save()
    return _fix_zip_times(buffer.getvalue())


def render_xlsx(doc: ReportDocument) -> bytes:
    stamp = doc.saved_at.astimezone(UTC).replace(tzinfo=None, microsecond=0)
    return write_xlsx(build_tables(doc), doc.name, stamp)
