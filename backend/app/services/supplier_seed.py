"""Two real suppliers, entered once by the owner with ``python -m app.cli seed-suppliers``.

Only what is printed on the documents they came from is used; nothing is guessed. No price is
seeded: the Ziweto list is for finished feed by the bag, not for ingredients by the kilogram, and
the Uwiza receipt gives one handwritten total with no item or quantity.
"""

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Supplier
from app.schemas.supplier import SupplierCreate
from app.services import audit_service, supplier_service

SUPPLIERS: list[SupplierCreate] = [
    SupplierCreate(
        name="Ziweto Enterprise",
        phone="+265 991 077 569",
        email="info@ziweto.com",
        notes=(
            "Finished feeds (broiler, layer, swine) and concentrates, sold in 10 kg, 25 kg and "
            "50 kg bags. Regional lines: Northern +265 997 720 863, Central +265 999 837 370, "
            "Southern +265 991 077 569 (the number in the phone field). Source: Ziweto feed price "
            "list effective 7 December 2026. Its prices are not loaded: they are for finished "
            "feed, not ingredients."
        ),
    ),
    SupplierCreate(
        name="Uwiza Feeding",
        phone="0881 470 076",
        address="P.O. Box 27",
        notes=(
            "Other numbers: 0986 711 797, 0994 455 569. Receipt tagline: Kupanga nokha zakudya za "
            "ziweto. Source: cash sale receipt No. 6672 dated 28/11/26 (one line, Feed, total "
            "MK30,000, no quantity). The town is cut off at the torn edge of the receipt (it ends "
            "in MBA), so the district is left blank until confirmed."
        ),
    ),
]


def seed_suppliers(session: Session, *, now: datetime | None = None) -> tuple[list[str], list[str]]:
    """Add the suppliers that are not there yet. Returns (created names, skipped names).

    A supplier is skipped when an active one with the same name exists, so running it twice
    changes nothing and never overwrites what someone has edited since.
    """
    when = now or datetime.now(UTC)
    created: list[str] = []
    skipped: list[str] = []
    for data in SUPPLIERS:
        exists = session.scalar(
            select(Supplier.id).where(
                func.lower(Supplier.name) == data.name.lower(), Supplier.is_active.is_(True)
            )
        )
        if exists is not None:
            skipped.append(data.name)
            continue
        supplier = supplier_service.create_supplier(session, data)
        audit_service.record(
            session,
            audit_service.DATA_CHANGED,
            now=when,
            username="cli",
            method="CLI",
            path="seed-suppliers",
            detail={"supplier_id": supplier.id, "name": supplier.name},
        )
        created.append(data.name)
    return created, skipped
