from typing import Literal

from pydantic import BaseModel

from app.assistant.client import Reason

AssistantStatus = Literal["ok", "disabled", "model_missing"] | Reason


class AssistantHealth(BaseModel):
    status: AssistantStatus
    model: str | None = None
