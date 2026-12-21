from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.access import AS_VIEWER
from app.assistant.client import LLMClient, LLMError
from app.core.config import get_settings
from app.schemas.assistant import AssistantHealth, AssistantStatus

router = APIRouter(prefix="/assistant", tags=["assistant"])

HEALTH_TIMEOUT_SECONDS = 5.0


def get_llm_client() -> LLMClient:
    return LLMClient(get_settings())


@router.get("/health", response_model=AssistantHealth, dependencies=[AS_VIEWER])
def assistant_health(
    client: Annotated[LLMClient, Depends(get_llm_client)],
) -> AssistantHealth:
    """Whether Ask FeedForm can reach its model. Always 200: the app works without it."""
    settings = get_settings()
    if not settings.assistant_enabled:
        return AssistantHealth(status="disabled")
    try:
        models = client.list_models(min(HEALTH_TIMEOUT_SECONDS, settings.llm_timeout_seconds))
    except LLMError as error:
        return AssistantHealth(status=error.reason)
    status: AssistantStatus = "ok" if client.model in models else "model_missing"
    return AssistantHealth(status=status, model=client.model)
