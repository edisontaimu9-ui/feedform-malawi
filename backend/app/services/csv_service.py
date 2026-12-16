"""CSV import / export of ingredients with sourced nutrient values.

Format: one row per (ingredient, data source). Nutrient columns are the nutrient codes.
A blank nutrient cell means "no value" and is never read as zero.

Import semantics (all-or-nothing):
- Ingredient matched by name (case-insensitive, active). New names are created from the row's
  ingredient columns; existing ingredients are NOT modified, only given extra sourced values.
- Each value goes through exactly the same rules as manual entry (provenance, ranges, duplicates).
- A value becomes the selected one only if that nutrient had no selected value yet.
- Unknown columns are rejected so a typo can never silently drop data.
- validate_only runs everything and then rolls back.
"""

import csv
import io
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, DomainRuleViolation
from app.db.models import (
    DataSource,
    Ingredient,
    IngredientCategory,
    Nutrient,
)
from app.schemas.data_source import DataSourceCreate
from app.schemas.importing import ImportResult, RowIssue
from app.schemas.ingredient import IngredientCreate, NutrientValueCreate
from app.services import data_source_service, ingredient_service, nutrient_value_service

MAX_BYTES = 1_000_000
MAX_ROWS = 2000

INGREDIENT_COLUMNS = [
    "name",
    "category_code",
    "description",
    "availability_status",
    "min_inclusion_pct",
    "max_inclusion_pct",
    "max_inclusion_rationale",
    "quality_notes",
]
SOURCE_COLUMNS = [
    "data_source_type",
    "data_source_title",
    "data_source_publisher",
    "data_source_year",
    "data_source_edition",
    "data_source_url",
    "lab_name",
    "sample_reference",
    "analysis_date",
    "verification_status",
]
REQUIRED_COLUMNS = ["name", "category_code"]
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def all_columns(session: Session) -> list[str]:
    codes = list(
        session.scalars(select(Nutrient.code).order_by(Nutrient.display_order, Nutrient.id))
    )
    return INGREDIENT_COLUMNS + SOURCE_COLUMNS + codes


def template_csv(session: Session) -> str:
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerow(all_columns(session))
    return out.getvalue()


def _safe_text(value: str | None) -> str:
    """Neutralise spreadsheet formula injection in exported text."""
    if not value:
        return ""
    return "'" + value if value.startswith(_FORMULA_PREFIXES) else value


def _num(value: Decimal | None) -> str:
    return "" if value is None else format(value.normalize(), "f")


def export_csv(session: Session, include_inactive: bool = False) -> str:
    columns = all_columns(session)
    nutrient_codes = columns[len(INGREDIENT_COLUMNS) + len(SOURCE_COLUMNS) :]
    stmt = select(Ingredient).join(IngredientCategory).order_by(Ingredient.name, Ingredient.id)
    if not include_inactive:
        stmt = stmt.where(Ingredient.is_active.is_(True))
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    for ing in session.scalars(stmt):
        base = {
            "name": _safe_text(ing.name),
            "category_code": ing.category.code,
            "description": _safe_text(ing.description),
            "availability_status": ing.availability_status,
            "min_inclusion_pct": _num(ing.default_min_inclusion_pct),
            "max_inclusion_pct": _num(ing.default_max_inclusion_pct),
            "max_inclusion_rationale": _safe_text(ing.max_inclusion_rationale),
            "quality_notes": _safe_text(ing.quality_notes),
        }
        groups: dict[tuple[int, str, date | None], dict[str, str]] = {}
        sources: dict[int, DataSource] = {}
        for v in nutrient_value_service.list_values(session, ing.id):
            key = (v.data_source_id, v.verification_status, v.analysis_date)
            groups.setdefault(key, {})[v.nutrient.code] = _num(v.value)
            sources[v.data_source_id] = v.data_source
        if not groups:
            writer.writerow(base)
            continue
        for (source_id, status, analysed), cells in groups.items():
            s = sources[source_id]
            row = {
                **base,
                "data_source_type": s.source_type,
                "data_source_title": _safe_text(s.title),
                "data_source_publisher": _safe_text(s.publisher),
                "data_source_year": s.publication_year or "",
                "data_source_edition": _safe_text(s.edition),
                "data_source_url": _safe_text(s.url),
                "lab_name": _safe_text(s.lab_name),
                "sample_reference": _safe_text(s.sample_reference),
                "analysis_date": analysed.isoformat() if analysed else "",
                "verification_status": status,
            }
            row.update({c: cells.get(c, "") for c in nutrient_codes})
            writer.writerow(row)
    return out.getvalue()


@dataclass
class _Parsed:
    line: int
    cells: dict[str, str]
    values: dict[str, Decimal] = field(default_factory=dict)


@dataclass
class _Counters:
    ingredients_created: int = 0
    ingredients_matched: int = 0
    data_sources_created: int = 0
    values_added: int = 0
    values_selected: int = 0
    values_not_selected: int = 0


def _issue_from_error(line: int, exc: AppError, default_col: str | None = None) -> list[RowIssue]:
    if exc.details:
        return [
            RowIssue(
                row=line, column=d.get("field") or default_col, issue=d.get("issue", exc.message)
            )
            for d in exc.details
        ]
    return [RowIssue(row=line, column=default_col, issue=exc.message)]


def _dec(text: str, line: int, column: str, errors: list[RowIssue]) -> Decimal | None:
    try:
        value = Decimal(text)
    except InvalidOperation:
        errors.append(RowIssue(row=line, column=column, issue=f"'{text}' is not a number"))
        return None
    if not value.is_finite():
        errors.append(RowIssue(row=line, column=column, issue=f"'{text}' is not a finite number"))
        return None
    return value


def _find_or_create_source(
    session: Session, cells: dict[str, str], counters: _Counters
) -> DataSource:
    year_text = cells.get("data_source_year", "")
    year = int(year_text) if year_text else None
    spec = {
        "source_type": cells["data_source_type"],
        "title": cells["data_source_title"],
        "publisher": cells.get("data_source_publisher") or None,
        "publication_year": year,
        "edition": cells.get("data_source_edition") or None,
        "url": cells.get("data_source_url") or None,
        "lab_name": cells.get("lab_name") or None,
        "sample_reference": cells.get("sample_reference") or None,
    }
    stmt = select(DataSource)
    for key, value in spec.items():
        col = getattr(DataSource, key)
        stmt = stmt.where(col.is_(None) if value is None else col == value)
    existing = session.scalars(stmt.limit(1)).first()
    if existing:
        return existing
    created = data_source_service.create_data_source(session, DataSourceCreate(**spec))  # type: ignore[arg-type]
    counters.data_sources_created += 1
    return created


def _violation(field: str, issue: str) -> DomainRuleViolation:
    return DomainRuleViolation(issue, details=[{"field": field, "issue": issue}])


def _optional_pct(c: dict[str, str], column: str, line: int) -> Decimal | None:
    if not c.get(column):
        return None
    problems: list[RowIssue] = []
    value = _dec(c[column], line, column, problems)
    if value is None:
        raise _violation(column, problems[0].issue)
    return value


class _Importer:
    """Applies parsed rows inside the caller's savepoint, collecting row-level issues."""

    def __init__(self, session: Session, categories: dict[str, IngredientCategory]) -> None:
        self.session = session
        self.categories = categories
        self.counters = _Counters()
        self.errors: list[RowIssue] = []
        self.warnings: list[RowIssue] = []
        self._created: dict[str, Ingredient] = {}
        self._warned: set[str] = set()
        self._seen: set[tuple[str, str, int, str]] = set()

    def run(self, rows: list[_Parsed]) -> None:
        for row in rows:
            savepoint = self.session.begin_nested()
            try:
                self._row(row)
                savepoint.commit()
            except AppError as exc:
                savepoint.rollback()
                self.errors.extend(_issue_from_error(row.line, exc))
            except Exception:
                savepoint.rollback()
                raise

    def _ingredient(self, row: _Parsed, name: str) -> Ingredient:
        key = name.lower()
        c = row.cells
        found = self._created.get(key) or ingredient_service.find_active_by_name(self.session, name)
        if found is not None:
            if key not in self._created and key not in self._warned:
                self._warned.add(key)
                self.counters.ingredients_matched += 1
                self.warnings.append(
                    RowIssue(
                        row=row.line,
                        column="name",
                        issue=(
                            f"Existing ingredient '{found.name}' matched; its attributes "
                            "were not changed, only sourced values were added"
                        ),
                    )
                )
            return found
        category = self.categories.get(c.get("category_code", ""))
        if category is None:
            raise _violation(
                "category_code", f"Unknown category code '{c.get('category_code', '')}'"
            )
        created = ingredient_service.create_ingredient(
            self.session,
            IngredientCreate(
                name=name,
                category_id=category.id,
                description=c.get("description") or None,
                availability_status=c.get("availability_status") or "available",  # type: ignore[arg-type]
                default_min_inclusion_pct=_optional_pct(c, "min_inclusion_pct", row.line),
                default_max_inclusion_pct=_optional_pct(c, "max_inclusion_pct", row.line),
                max_inclusion_rationale=c.get("max_inclusion_rationale") or None,
                quality_notes=c.get("quality_notes") or None,
            ),
        )
        self._created[key] = created
        self.counters.ingredients_created += 1
        return created

    def _values(self, row: _Parsed, ingredient: Ingredient) -> None:
        c = row.cells
        for needed in ("data_source_type", "data_source_title"):
            if not c.get(needed):
                raise _violation(needed, "Required when nutrient values are given")
        if c.get("data_source_year") and not c["data_source_year"].isdigit():
            raise _violation("data_source_year", "Must be a whole year")
        analysis: date | None = None
        if c.get("analysis_date"):
            try:
                analysis = date.fromisoformat(c["analysis_date"])
            except ValueError as exc:
                raise _violation("analysis_date", "Use YYYY-MM-DD") from exc
        source = _find_or_create_source(self.session, c, self.counters)
        for code, value in row.values.items():
            marker = (ingredient.name.lower(), code, source.id, c.get("analysis_date", ""))
            if marker in self._seen:
                raise _violation(code, "Ingredient, source and nutrient repeat in the file")
            self._seen.add(marker)
            added = nutrient_value_service.add_value(
                self.session,
                ingredient,
                NutrientValueCreate(
                    nutrient_code=code,
                    value=value,
                    data_source_id=source.id,
                    verification_status=c.get("verification_status") or None,  # type: ignore[arg-type]
                    analysis_date=analysis,
                ),
            )
            self.counters.values_added += 1
            if added.is_selected:
                self.counters.values_selected += 1
            else:
                self.counters.values_not_selected += 1

    def _row(self, row: _Parsed) -> None:
        name = ingredient_service.normalise_name(row.cells.get("name", ""))
        if not name:
            raise _violation("name", "Name is required")
        ingredient = self._ingredient(row, name)
        if row.values:
            self._values(row, ingredient)


def _result(
    importer: _Importer, validate_only: bool, rows_total: int, committed: bool
) -> ImportResult:
    return ImportResult(
        validate_only=validate_only,
        committed=committed,
        rows_total=rows_total,
        warnings=importer.warnings,
        errors=importer.errors,
        **importer.counters.__dict__,
    )


def _parse(session: Session, raw: bytes, errors: list[RowIssue]) -> list[_Parsed] | None:
    """Syntax-level checks. Returns None when the file cannot be processed at all."""
    if len(raw) > MAX_BYTES:
        errors.append(RowIssue(row=0, issue=f"File is larger than {MAX_BYTES // 1000} KB"))
        return None
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        errors.append(RowIssue(row=0, issue="File must be UTF-8 encoded"))
        return None

    reader = csv.DictReader(io.StringIO(text, newline=""))
    header = [h.strip().lower() for h in (reader.fieldnames or [])]
    reader.fieldnames = header
    known = set(all_columns(session))
    unknown = [h for h in header if h not in known]
    missing = [c for c in REQUIRED_COLUMNS if c not in header]
    if unknown:
        errors.append(RowIssue(row=1, issue=f"Unknown column(s): {', '.join(unknown)}"))
    if len(set(header)) != len(header):
        errors.append(RowIssue(row=1, issue="Duplicate column names in header"))
    if missing:
        errors.append(RowIssue(row=1, issue=f"Missing required column(s): {', '.join(missing)}"))
    if errors:
        return None

    nutrient_codes = [c for c in header if c not in INGREDIENT_COLUMNS and c not in SOURCE_COLUMNS]
    parsed: list[_Parsed] = []
    for line, record in enumerate(reader, start=2):
        if line - 1 > MAX_ROWS:
            errors.append(RowIssue(row=line, issue=f"More than {MAX_ROWS} rows; split the file"))
            break
        if None in record:
            errors.append(RowIssue(row=line, issue="Row has more cells than the header"))
            continue
        cells = {k: (v or "").strip() for k, v in record.items()}
        if not any(cells.values()):
            continue
        row = _Parsed(line=line, cells=cells)
        for code in nutrient_codes:
            if cells.get(code):
                number = _dec(cells[code], line, code, errors)
                if number is not None:
                    row.values[code] = number
        parsed.append(row)
    return parsed


def import_csv(session: Session, raw: bytes, validate_only: bool) -> ImportResult:
    categories = {c.code: c for c in session.scalars(select(IngredientCategory))}
    importer = _Importer(session, categories)
    parsed = _parse(session, raw, importer.errors)
    if parsed is None or importer.errors:
        return _result(importer, validate_only, len(parsed or []), False)

    outer = session.begin_nested()
    try:
        importer.run(parsed)
        if importer.errors or validate_only:
            outer.rollback()
            return _result(importer, validate_only, len(parsed), False)
        outer.commit()
        return _result(importer, validate_only, len(parsed), True)
    except Exception:
        if outer.is_active:
            outer.rollback()
        raise
