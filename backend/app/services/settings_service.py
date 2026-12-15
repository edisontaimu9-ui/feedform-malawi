"""Application settings stored as text key/values, typed and validated here."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import DomainRuleViolation
from app.db.models import AppSetting, Currency
from app.schemas.settings import SettingsResponse, SettingsUpdate


def _defaults() -> dict[str, str]:
    return {
        "default_currency": get_settings().default_currency,
        "default_batch_size_kg": "100",  # application default, not nutritional data
        "decimal_places": "2",
        "include_transport_in_price": "false",
    }


def _to_response(raw: dict[str, str]) -> SettingsResponse:
    return SettingsResponse(
        default_currency=raw["default_currency"],
        default_batch_size_kg=Decimal(raw["default_batch_size_kg"]),
        decimal_places=int(raw["decimal_places"]),
        include_transport_in_price=raw["include_transport_in_price"] == "true",
    )


def get_settings_values(session: Session) -> SettingsResponse:
    raw = _defaults()
    for row in session.scalars(select(AppSetting)):
        if row.key in raw:
            raw[row.key] = row.value
    return _to_response(raw)


def update_settings_values(session: Session, update: SettingsUpdate) -> SettingsResponse:
    changes = update.model_dump(exclude_none=True)

    currency = changes.get("default_currency")
    if currency is not None:
        currency = currency.upper()
        if session.get(Currency, currency) is None:
            raise DomainRuleViolation(
                "Unknown currency",
                details=[{"field": "default_currency", "issue": f"{currency} is not configured"}],
            )
        changes["default_currency"] = currency

    existing = {row.key: row for row in session.scalars(select(AppSetting))}
    for key, value in changes.items():
        text = ("true" if value else "false") if isinstance(value, bool) else str(value)
        if isinstance(value, Decimal):
            text = format(value.normalize(), "f")
        if key in existing:
            existing[key].value = text
        else:
            session.add(AppSetting(key=key, value=text))
    session.commit()
    return get_settings_values(session)
