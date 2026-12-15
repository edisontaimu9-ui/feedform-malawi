from fastapi import APIRouter

from app.api.deps import DbSession
from app.schemas.settings import SettingsResponse, SettingsUpdate
from app.services import settings_service

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=SettingsResponse)
def read_settings(session: DbSession) -> SettingsResponse:
    return settings_service.get_settings_values(session)


@router.patch("", response_model=SettingsResponse)
def patch_settings(update: SettingsUpdate, session: DbSession) -> SettingsResponse:
    return settings_service.update_settings_values(session, update)
