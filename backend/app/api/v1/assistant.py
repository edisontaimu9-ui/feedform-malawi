import logging
from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.access import AS_VIEWER
from app.api.deps import AuthDep, DbSession
from app.assistant.client import ChatMessage, LLMClient, LLMError
from app.assistant.limits import Limits
from app.assistant.service import answer_question, get_index
from app.core.config import get_settings
from app.core.errors import ServiceUnavailableError
from app.schemas.assistant import (
    AssistantAnswer,
    AssistantHealth,
    AssistantQuestion,
    AssistantStatus,
)

router = APIRouter(prefix="/assistant", tags=["assistant"])

HEALTH_TIMEOUT_SECONDS = 5.0
UNAVAILABLE = "Ask FeedForm is not available right now. The rest of the app works as usual."

logger = logging.getLogger("feedform.assistant")
_limits = Limits()


def get_llm_client() -> LLMClient:
    return LLMClient(get_settings())


def get_limits() -> Limits:
    return _limits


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


@router.post("/chat", response_model=AssistantAnswer, dependencies=[AS_VIEWER])
def assistant_chat(
    body: AssistantQuestion,
    context: AuthDep,
    session: DbSession,
    client: Annotated[LLMClient, Depends(get_llm_client)],
    limits: Annotated[Limits, Depends(get_limits)],
) -> AssistantAnswer:
    """Questions about using the app. Nothing is stored or logged, and no data is read."""
    user_id = context.user.id
    # Do not hold a database connection while waiting for the model.
    session.close()
    if not get_settings().assistant_enabled:
        raise ServiceUnavailableError("Ask FeedForm is switched off.")
    limits.count_question(user_id)
    try:
        index = get_index()
    except OSError:
        logger.error("Ask FeedForm cannot read its documents")
        raise ServiceUnavailableError(UNAVAILABLE) from None
    history = [ChatMessage(role=t.role, content=t.content) for t in body.history]
    try:
        with limits.model_slot():
            return answer_question(body.question, history, index, client)
    except LLMError as error:
        logger.warning("Ask FeedForm model call failed: %s", error.reason)
        raise ServiceUnavailableError(UNAVAILABLE) from None
