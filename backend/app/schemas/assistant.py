from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.assistant.client import Reason

AssistantStatus = Literal["ok", "disabled", "model_missing"] | Reason


class AssistantHealth(BaseModel):
    status: AssistantStatus
    model: str | None = None


class AssistantTurn(BaseModel):
    """An earlier message, sent back by the browser. There is no system role to inject."""

    model_config = ConfigDict(extra="forbid")
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=1500)


class AssistantQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=500)
    history: list[AssistantTurn] = Field(default_factory=list, max_length=6)

    @field_validator("question")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("The question is empty")
        return value.strip()


class AssistantSource(BaseModel):
    document: str
    heading: str


class AssistantAnswer(BaseModel):
    status: Literal["answered", "no_answer"]
    answer: str
    sources: list[AssistantSource] = []
    unverified_numbers: list[str] = []
