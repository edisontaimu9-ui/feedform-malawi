"""Render a formulation report as a PDF (Phase 9B).

Input is the report document of Phase 9A and nothing else: this module reads no database and
calculates no nutrient value, price or cost. It only lays out what the document says.

Text is set in the Bitstream Vera font that ships inside ReportLab, so no system font is needed.
A character that font cannot draw is printed as "?" rather than as a black box.
"""

import os
from collections.abc import Sequence
from datetime import UTC
from decimal import Decimal
from functools import partial
from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape

import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.schemas.report import ReportDocument, ReportNutrient

_FONT_DIR = os.path.join(os.path.dirname(reportlab.__file__), "fonts")
for _name, _file in (
    ("FF", "Vera.ttf"),
    ("FF-Bold", "VeraBd.ttf"),
    ("FF-Italic", "VeraIt.ttf"),
    ("FF-BoldItalic", "VeraBI.ttf"),
):
    pdfmetrics.registerFont(TTFont(_name, os.path.join(_FONT_DIR, _file)))
pdfmetrics.registerFontFamily(
    "FF", normal="FF", bold="FF-Bold", italic="FF-Italic", boldItalic="FF-BoldItalic"
)
_GLYPHS = pdfmetrics.getFont("FF").face.charToGlyph

PAGE = A4
MARGIN = 18 * mm
WIDTH = PAGE[0] - 2 * MARGIN  # 174 mm

INK = colors.HexColor("#1f2933")
MUTED = colors.HexColor("#5f6c7b")
RULE = colors.HexColor("#c5ccd3")
HEAD_BG = colors.HexColor("#e6ebf0")
BAD_BG = colors.HexColor("#f6d9d6")
WARN_BG = colors.HexColor("#faecc8")
BOX_BG = colors.HexColor("#f3f5f7")

_BASE = ParagraphStyle("base", fontName="FF", fontSize=9, leading=12, textColor=INK)
_SMALL = ParagraphStyle("small", parent=_BASE, fontSize=8, leading=10)
_MUTED = ParagraphStyle("muted", parent=_SMALL, textColor=MUTED)
_CELL = ParagraphStyle("cell", parent=_BASE, fontSize=8, leading=10)
_CELL_R = ParagraphStyle("cell_r", parent=_CELL, alignment=TA_RIGHT)
_HEAD = ParagraphStyle("head", parent=_CELL, fontName="FF-Bold")
_HEAD_R = ParagraphStyle("head_r", parent=_HEAD, alignment=TA_RIGHT)
_TITLE = ParagraphStyle(
    "title", parent=_BASE, fontName="FF-Bold", fontSize=18, leading=22, spaceAfter=2
)
_H2 = ParagraphStyle(
    "h2",
    parent=_BASE,
    fontName="FF-Bold",
    fontSize=11,
    leading=14,
    spaceBefore=12,
    spaceAfter=4,
    keepWithNext=1,
)
_BULLET = ParagraphStyle("bullet", parent=_BASE, leftIndent=10, bulletIndent=0, spaceAfter=1)

_METHODS = {"manual": "Manual", "pearson": "Pearson Square", "optimised": "Least-cost optimiser"}


# ---- text and number helpers ----


def _line(text: str) -> str:
    """One line made safe for a Paragraph: markup escaped, undrawable characters shown as ?."""
    out = []
    for ch in text:
        if ch in "\t\r":
            out.append(" ")
        elif ord(ch) in _GLYPHS and (ch.isprintable() or ch == " "):
            out.append(ch)
        else:
            out.append("?")
    return escape("".join(out))


def _t(text: str) -> str:
    """Safe Paragraph text; a line break in the input stays a line break."""
    return "<br/>".join(_line(part) for part in text.split("\n"))


def _num(value: Decimal | None, min_places: int = 0, missing: str = "-") -> str:
    """A number as stored (no rounding), without trailing zeros, with thousands separators."""
    if value is None:
        return missing
    text = format(value.normalize(), "f")
    sign = "-" if text.startswith("-") else ""
    whole, _, frac = text.lstrip("-").partition(".")
    frac = frac.ljust(min_places, "0")
    whole = f"{int(whole):,}"
    return f"{sign}{whole}.{frac}" if frac else f"{sign}{whole}"


def _money(value: Decimal | None, missing: str = "Unknown") -> str:
    return _num(value, 2, missing)


def _with_unit(value: Decimal | None, unit: str, missing: str = "-") -> str:
    return missing if value is None else f"{_num(value)} {unit}".strip()


def _p(text: str, style: ParagraphStyle = _CELL) -> Paragraph:
    return Paragraph(_t(text), style)


def _pm(markup: str, style: ParagraphStyle = _CELL) -> Paragraph:
    """A Paragraph from markup that was already made safe."""
    return Paragraph(markup, style)


def _table(
    rows: Sequence[Sequence[Any]],
    widths_mm: Sequence[float],
    extra: Sequence[tuple[Any, ...]] = (),
    header: bool = True,
) -> Table:
    table = Table(rows, colWidths=[w * mm for w in widths_mm], repeatRows=1 if header else 0)
    style: list[tuple[Any, ...]] = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), HEAD_BG))
    table.setStyle(TableStyle(style + list(extra)))
    return table


# A table row that is taller than a page cannot be laid out, and ReportLab raises instead of
# splitting it. A list of names in a narrow cell is capped so that this cannot happen, whatever
# the number or length of the names. The CSV and Excel export list every name.
_LIST_CHARS = 400
_NAME_CHARS = 60
_DETAIL_CHARS = 120
_URL_CHARS = 200


def _clip(text: str, limit: int) -> str:
    """`text` cut to `limit` characters, with an ellipsis if anything was left out."""
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _short_list(names: Sequence[str]) -> str:
    """The names joined for a table cell: each cut to 60 characters, as many as fit in about 400,
    then "and N more" for the rest."""
    shown: list[str] = []
    used = 0
    for name in names:
        item = _clip(name, _NAME_CHARS)
        if shown and used + len(item) > _LIST_CHARS:
            break
        shown.append(item)
        used += len(item) + 2
    text = ", ".join(shown)
    rest = len(names) - len(shown)
    if rest:
        text += f" and {rest} more (listed in full in the CSV and Excel export)"
    return text


def _verification_basis(n: ReportNutrient) -> str:
    return n.lowest_verification_label or "-"


# ---- page furniture ----


class _NumberedCanvas(canvas.Canvas):  # type: ignore[misc]  # ReportLab is untyped
    """Draws the header and a 'Page x of y' footer once the page count is known."""

    def __init__(self, *args: Any, name: str, built_on: str, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._pages: list[dict[str, Any]] = []
        self._name = name
        self._built_on = built_on

    def showPage(self) -> None:  # noqa: N802 (ReportLab's name)
        self._pages.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total = len(self._pages)
        for state in self._pages:
            self.__dict__.update(state)
            self._furniture(total)
            super().showPage()
        super().save()

    def _furniture(self, total: int) -> None:
        left, right, top, bottom = MARGIN, PAGE[0] - MARGIN, PAGE[1], 0
        self.setFont("FF", 7.5)
        self.setFillColor(MUTED)
        self.drawString(left, top - 11 * mm, "FeedForm Malawi - Formulation report")
        self.drawRightString(right, top - 11 * mm, f"Built {self._built_on}")
        self.setStrokeColor(RULE)
        self.setLineWidth(0.4)
        self.line(left, top - 13 * mm, right, top - 13 * mm)
        self.line(left, bottom + 14 * mm, right, bottom + 14 * mm)
        name = self._name if len(self._name) <= 60 else self._name[:57] + "..."
        self.drawString(left, bottom + 10 * mm, name)
        self.drawRightString(right, bottom + 10 * mm, f"Page {self._pageNumber} of {total}")
        self.drawString(
            left, bottom + 6.5 * mm, "Professional review is required before commercial feeding."
        )


# ---- sections ----


def _heading(text: str) -> Paragraph:
    return Paragraph(_line(text), _H2)


def _bullets(items: Sequence[str]) -> list[Paragraph]:
    return [Paragraph(_t(item), _BULLET, bulletText="-") for item in items]


def _facts(doc: ReportDocument) -> Table:
    saved = doc.saved_at.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")
    spec = doc.specification
    spec_text = (
        "None linked" if spec is None else (spec.saved_as or f"{spec.name} ({spec.version})")
    )
    pairs = [
        ("Report date", doc.generated_on.isoformat()),
        ("Formulation saved", saved),
        ("Method", _METHODS.get(doc.method, doc.method)),
        ("Feeding stage", doc.feeding_stage or "Not set"),
        ("Batch size", f"{_num(doc.batch_size_kg)} kg"),
        ("Currency", doc.currency),
        ("Price date", doc.price_date.isoformat()),
        ("Transport in prices", "Included" if doc.transport_included else "Not included"),
    ]
    rows: list[list[Paragraph]] = []
    for i in range(0, len(pairs), 2):
        row: list[Paragraph] = []
        for label, value in pairs[i : i + 2]:
            row += [_pm(f"<font color='#5f6c7b'>{_line(label)}</font>"), _p(value)]
        rows.append(row)
    rows.append([_pm("<font color='#5f6c7b'>Specification</font>"), _p(spec_text), _p(""), _p("")])
    return _table(
        rows,
        [30, 57, 30, 57],
        extra=[("SPAN", (1, len(rows) - 1), (3, len(rows) - 1))],
        header=False,
    )


def _adequacy(doc: ReportDocument) -> list[Any]:
    a = doc.adequacy
    parts: list[Any] = [
        _heading("Nutritional adequacy"),
        Paragraph(f"<b>{_line(a.label)}</b>", _BASE),
        Paragraph(_t(a.statement), _BASE),
    ]
    if a.not_met:
        parts += [Spacer(1, 3), Paragraph("<b>Limits not met</b>", _BASE), *_bullets(a.not_met)]
    if a.data_missing:
        parts += [
            Spacer(1, 3),
            Paragraph("<b>Missing data for nutrients that have a limit</b>", _BASE),
            *_bullets(a.data_missing),
        ]
    return parts


def _ingredients(doc: ReportDocument) -> list[Any]:
    rows: list[list[Paragraph]] = [
        [
            _p("Ingredient", _HEAD),
            _p("Quantity (kg)", _HEAD_R),
            _p("Inclusion (%)", _HEAD_R),
            _p(f"Price per kg ({doc.currency})", _HEAD_R),
            _p("Supplier", _HEAD),
        ]
    ]
    for i in doc.ingredients:
        rows.append(
            [
                _p(i.name),
                _p(_num(i.quantity_kg), _CELL_R),
                _p(_num(i.inclusion_pct), _CELL_R),
                _p(_money(i.price_per_kg, "No price"), _CELL_R),
                _p(i.supplier_name or "-"),
            ]
        )
    total = sum((i.quantity_kg for i in doc.ingredients), Decimal(0))
    rows.append([_p("Total", _HEAD), _p(_num(total), _HEAD_R), _p(""), _p(""), _p("")])
    basis = (
        "Prices include transport."
        if doc.transport_included
        else "Prices do not include transport."
    )
    return [
        _heading("Ingredients"),
        _table(
            rows,
            [60, 24, 24, 32, 34],
            extra=[("LINEABOVE", (0, len(rows) - 1), (-1, len(rows) - 1), 0.8, INK)],
        ),
        Spacer(1, 2),
        Paragraph(_t(f"{basis} Price date {doc.price_date.isoformat()}."), _MUTED),
    ]


def _nutrients(doc: ReportDocument) -> list[Any]:
    rows: list[list[Paragraph]] = [
        [
            _p("Nutrient", _HEAD),
            _p("Calculated", _HEAD_R),
            _p("Minimum", _HEAD_R),
            _p("Maximum", _HEAD_R),
            _p("Status", _HEAD),
            _p("Weakest data basis", _HEAD),
        ]
    ]
    shading: list[tuple[Any, ...]] = []
    for index, n in enumerate(doc.nutrients, start=1):
        plain = n.status in ("meets", "no_requirement")
        status = _line(n.status_label) if plain else f"<b>{_line(n.status_label)}</b>"
        if n.status == "missing_data" and n.missing_ingredients:
            names = _short_list(n.missing_ingredients)
            status += f"<br/><font size='7' color='#5f6c7b'>No value for: {_line(names)}</font>"
        rows.append(
            [
                _p(n.nutrient_name),
                _p(_with_unit(n.value, n.unit_label, "No data"), _CELL_R),
                _p(_with_unit(n.minimum, n.unit_label), _CELL_R),
                _p(_with_unit(n.maximum, n.unit_label), _CELL_R),
                _pm(status),
                _p(_verification_basis(n)),
            ]
        )
        if n.status in ("below_min", "above_max"):
            shading.append(("BACKGROUND", (4, index), (4, index), BAD_BG))
        elif n.status == "missing_data":
            shading.append(("BACKGROUND", (4, index), (4, index), WARN_BG))
    return [
        _heading("Nutritional composition and requirements"),
        _table(rows, [40, 27, 24, 24, 34, 25], extra=shading),
        Spacer(1, 2),
        Paragraph(
            "Calculated values are those stored when the formulation was saved. A status of "
            "'Meets requirement' refers only to the limit shown.",
            _MUTED,
        ),
    ]


def _cost(doc: ReportDocument) -> list[Any]:
    c = doc.cost
    cur = c.currency
    rows = [
        [
            _p(f"Total cost, {_num(doc.batch_size_kg)} kg batch"),
            _p(f"{cur} {_money(c.total)}", _CELL_R),
        ],
        [_p("Cost per kg"), _p(f"{cur} {_money(c.per_kg)}", _CELL_R)],
        [_p("Cost per 50 kg bag"), _p(f"{cur} {_money(c.per_50kg)}", _CELL_R)],
        [_p("Cost per 100 kg"), _p(f"{cur} {_money(c.per_100kg)}", _CELL_R)],
    ]
    parts: list[Any] = [_heading("Cost"), _table(rows, [110, 64], header=False)]
    if c.status == "incomplete":
        names = ", ".join(c.missing_price_ingredients) or "an ingredient"
        parts += [
            Spacer(1, 2),
            Paragraph(_t(f"The cost is incomplete: no price was recorded for {names}."), _BASE),
        ]
    return parts


def _specification(doc: ReportDocument) -> list[Any]:
    s = doc.specification
    if s is None:
        return []
    facts = [
        ("Specification", s.saved_as or f"{s.name} (version {s.version})"),
        ("Status", s.status.capitalize()),
        ("Feeding stage", s.feeding_stage),
        ("Breed or strain", s.breed_or_strain),
        ("Source", s.source_title),
        ("Source type", s.source_type_label),
        ("Publisher", s.publisher),
        ("Publication year", None if s.publication_year is None else str(s.publication_year)),
        ("Edition", s.edition),
        ("Digestible amino acid basis", s.digestible_basis),
        ("Edited after approval", "Yes" if s.is_user_edited else "No"),
        ("Changed after this formulation was saved", "Yes" if s.changed_since_saved else "No"),
    ]
    rows = [[_pm(f"<font color='#5f6c7b'>{_line(k)}</font>"), _p(v)] for k, v in facts if v]
    return [
        _heading("Nutritional specification"),
        _table(rows, [60, 114], header=False),
        Spacer(1, 2),
        Paragraph("Specification details are as recorded when this report was built.", _MUTED),
    ]


def _sources(doc: ReportDocument) -> list[Any]:
    ref = {s.id: f"S{n}" for n, s in enumerate(doc.data_sources, start=1)}
    parts: list[Any] = [_heading("Data sources and verification status")]
    if not doc.data_sources:
        parts.append(
            Paragraph("No sourced nutrient values are recorded for these ingredients.", _BASE)
        )
        return parts

    rows: list[list[Paragraph]] = [
        [_p("Ref", _HEAD), _p("Source", _HEAD), _p("Type", _HEAD), _p("Details", _HEAD)]
    ]
    for s in doc.data_sources:
        # Each part is clipped so that one source can never make a row taller than a page; the
        # CSV and Excel export carry the full text and the full address.
        details = [
            _clip(d, limit)
            for d, limit in (
                (s.publisher, _DETAIL_CHARS),
                (None if s.publication_year is None else str(s.publication_year), _DETAIL_CHARS),
                (s.edition and f"edition {s.edition}", _DETAIL_CHARS),
                (s.lab_name and f"laboratory: {s.lab_name}", _DETAIL_CHARS),
                (s.sample_reference and f"sample: {s.sample_reference}", _DETAIL_CHARS),
                (s.url, _URL_CHARS),
            )
            if d
        ]
        rows.append(
            [_p(ref[s.id]), _p(s.title), _p(s.source_type_label), _p("; ".join(details) or "-")]
        )
    parts.append(_table(rows, [12, 60, 34, 68]))
    parts += [
        Spacer(1, 6),
        Paragraph("<b>Nutrient values used, by ingredient</b>", _BASE),
        Spacer(1, 3),
    ]

    value_rows: list[list[Paragraph]] = [
        [
            _p("Ingredient", _HEAD),
            _p("Nutrient", _HEAD),
            _p("Value", _HEAD_R),
            _p("Source", _HEAD),
            _p("Verification", _HEAD),
            _p("Analysis date", _HEAD),
            _p("Changed after saving", _HEAD),
        ]
    ]
    shading: list[tuple[Any, ...]] = []
    for ingredient in doc.ingredient_sources:
        if not ingredient.values:
            value_rows.append(
                [_p(ingredient.name), _p("No sourced values recorded")] + [_p("")] * 5
            )
            shading.append(("SPAN", (1, len(value_rows) - 1), (-1, len(value_rows) - 1)))
            continue
        for v in ingredient.values:
            value_rows.append(
                [
                    _p(ingredient.name),
                    _p(v.nutrient_name),
                    _p(_with_unit(v.value, v.unit_label), _CELL_R),
                    _p(ref.get(v.source_id, "?")),
                    _p(v.verification_label),
                    _p(v.analysis_date.isoformat() if v.analysis_date else "-"),
                    _p("Yes" if v.changed_since_saved else "No"),
                ]
            )
            if v.changed_since_saved:
                shading.append(
                    ("BACKGROUND", (6, len(value_rows) - 1), (6, len(value_rows) - 1), WARN_BG)
                )
    parts.append(_table(value_rows, [30, 34, 24, 15, 24, 24, 23], extra=shading))
    parts += [
        Spacer(1, 2),
        Paragraph(
            "Sources and verification status are as recorded when this report was built. "
            "'Verified', 'Unverified' and 'Estimated' describe how far a value has been checked.",
            _MUTED,
        ),
    ]
    return parts


def _notice(doc: ReportDocument) -> list[Any]:
    box = Table([[Paragraph(_t(doc.notice), _BASE)]], colWidths=[WIDTH])
    box.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.8, INK),
                ("BACKGROUND", (0, 0), (-1, -1), BOX_BG),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return [Spacer(1, 12), Paragraph("<b>Safety notice</b>", _BASE), Spacer(1, 3), box]


def render_pdf(doc: ReportDocument) -> bytes:
    """The report as an A4 PDF. The same document always gives the same bytes."""
    buffer = BytesIO()
    pdf = SimpleDocTemplate(
        buffer,
        pagesize=PAGE,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title=f"Formulation report - {doc.name}"[:200],
        author="FeedForm Malawi",
        subject="Poultry feed formulation report",
        creator="FeedForm Malawi",
        invariant=1,
    )
    story: list[Any] = [
        Paragraph(_t(doc.name), _TITLE),
        Paragraph("Formulation report", _MUTED),
        Spacer(1, 8),
        _facts(doc),
    ]
    if doc.description:
        story += [Spacer(1, 4), Paragraph(_t(doc.description), _BASE)]
    story += _adequacy(doc)
    if doc.notes:
        story += [_heading("Notes and limitations"), *_bullets(doc.notes)]
    story += _ingredients(doc)
    story += _nutrients(doc)
    story += _cost(doc)
    story += _specification(doc)
    story += _sources(doc)
    story += _notice(doc)

    maker = partial(_NumberedCanvas, name=doc.name, built_on=doc.generated_on.isoformat())
    pdf.build(story, canvasmaker=maker)
    return buffer.getvalue()
