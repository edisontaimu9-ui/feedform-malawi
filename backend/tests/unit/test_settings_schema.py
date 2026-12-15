import pytest
from pydantic import ValidationError

from app.schemas.settings import SettingsResponse, SettingsUpdate


@pytest.mark.parametrize(
    "payload",
    [
        {"default_batch_size_kg": 0},
        {"default_batch_size_kg": -5},
        {"default_batch_size_kg": 1_000_001},
        {"decimal_places": -1},
        {"decimal_places": 7},
        {"default_currency": "MW"},
        {"unknown_key": 1},
    ],
)
def test_invalid_updates_rejected(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        SettingsUpdate(**payload)  # type: ignore[arg-type]


def test_batch_size_serialised_as_json_number() -> None:
    resp = SettingsResponse(
        default_currency="MWK",
        default_batch_size_kg="100.50",  # type: ignore[arg-type]
        decimal_places=2,
        include_transport_in_price=False,
    )
    assert resp.model_dump(mode="json")["default_batch_size_kg"] == 100.5
