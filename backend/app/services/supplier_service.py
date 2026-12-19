from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.db.models import Supplier, SupplierIngredientPrice
from app.schemas.common import PageParams
from app.schemas.supplier import SupplierCreate, SupplierUpdate
from app.services.search import contains_pattern


def _clean_email(email: str | None) -> str | None:
    if email is None or email == "":
        return None
    local, _, domain = email.partition("@")
    if not local or "." not in domain or " " in email:
        from app.core.errors import DomainRuleViolation

        raise DomainRuleViolation(
            "Invalid email address", details=[{"field": "email", "issue": "Not a valid address"}]
        )
    return email


def _ensure_name_free(session: Session, name: str, exclude_id: int | None = None) -> None:
    stmt = select(Supplier.id).where(
        func.lower(Supplier.name) == name.lower(), Supplier.is_active.is_(True)
    )
    if exclude_id is not None:
        stmt = stmt.where(Supplier.id != exclude_id)
    if session.scalar(stmt) is not None:
        raise ConflictError(
            "An active supplier with this name already exists",
            details=[{"field": "name", "issue": f"'{name}' is already in use"}],
        )


def get_supplier(session: Session, supplier_id: int) -> Supplier:
    supplier = session.get(Supplier, supplier_id)
    if supplier is None:
        raise NotFoundError("Supplier not found")
    return supplier


def list_suppliers(
    session: Session, params: PageParams, q: str | None, status: str
) -> tuple[list[Supplier], int]:
    stmt = select(Supplier)
    if q:
        like = contains_pattern(q)
        stmt = stmt.where(
            Supplier.name.ilike(like, escape="\\") | Supplier.district.ilike(like, escape="\\")
        )
    if status == "active":
        stmt = stmt.where(Supplier.is_active.is_(True))
    elif status == "inactive":
        stmt = stmt.where(Supplier.is_active.is_(False))
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = session.scalars(
        stmt.order_by(Supplier.name, Supplier.id).offset(params.offset).limit(params.page_size)
    ).all()
    return list(rows), total


def create_supplier(session: Session, data: SupplierCreate) -> Supplier:
    name = " ".join(data.name.split())
    _ensure_name_free(session, name)
    payload = {**data.model_dump(), "name": name, "email": _clean_email(data.email)}
    supplier = Supplier(**payload)
    session.add(supplier)
    session.flush()
    return supplier


def update_supplier(session: Session, supplier_id: int, data: SupplierUpdate) -> Supplier:
    supplier = get_supplier(session, supplier_id)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("name") is not None:
        changes["name"] = " ".join(changes["name"].split())
        if supplier.is_active:
            _ensure_name_free(session, changes["name"], exclude_id=supplier.id)
    elif "name" in changes:
        del changes["name"]
    if "email" in changes:
        changes["email"] = _clean_email(changes["email"])
    for key, value in changes.items():
        setattr(supplier, key, value)
    session.flush()
    return supplier


def set_active(session: Session, supplier_id: int, active: bool) -> Supplier:
    supplier = get_supplier(session, supplier_id)
    if active and not supplier.is_active:
        _ensure_name_free(session, supplier.name, exclude_id=supplier.id)
    supplier.is_active = active
    session.flush()
    return supplier


def delete_supplier(session: Session, supplier_id: int) -> None:
    supplier = get_supplier(session, supplier_id)
    n = (
        session.scalar(
            select(func.count())
            .select_from(SupplierIngredientPrice)
            .where(SupplierIngredientPrice.supplier_id == supplier_id)
        )
        or 0
    )
    if n:
        raise ConflictError(
            "Supplier has price records and cannot be deleted; deactivate it instead",
            details=[{"field": "usage", "issue": f"price records: {n}"}],
        )
    session.delete(supplier)
    session.flush()
