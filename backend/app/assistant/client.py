"""Connection to an OpenAI-compatible model server.

Every failure becomes an `LLMError` with a fixed reason. The address, the key and the server's
own reply are never put in an error or a log, so they cannot reach a person or a log file.
"""

import json
import logging
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.core.config import Settings

logger = logging.getLogger("feedform.assistant")

Reason = Literal[
    "not_configured",
    "unreachable",
    "timeout",
    "auth_failed",
    "server_error",
    "invalid_response",
]
MAX_REPLY_BYTES = 1_000_000
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class LLMError(Exception):
    def __init__(self, reason: Reason) -> None:
        super().__init__(reason)
        self.reason: Reason = reason


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1)


class _Reply(BaseModel):
    content: str = Field(min_length=1)


class _Choice(BaseModel):
    message: _Reply


class _Completion(BaseModel):
    choices: list[_Choice] = Field(min_length=1)


class _Model(BaseModel):
    id: str


class _ModelList(BaseModel):
    data: list[_Model]


def _address_allowed(url: str) -> bool:
    """HTTPS, or plain HTTP to this machine only: the key must not cross a network unencrypted."""
    try:
        parts = urlsplit(url)
        host = parts.hostname
    except ValueError:
        return False
    if not host or parts.username or parts.password:
        return False
    return parts.scheme == "https" or (parts.scheme == "http" and host in _LOCAL_HOSTS)


class LLMClient:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None) -> None:
        self._base = settings.llm_base_url.strip().rstrip("/")
        self.model = settings.llm_model.strip()
        self._key = settings.llm_api_key
        self._timeout = settings.llm_timeout_seconds
        self._transport = transport

    @property
    def configured(self) -> bool:
        return bool(self.model and _address_allowed(self._base))

    def list_models(self, timeout: float | None = None) -> list[str]:
        payload = self._send("GET", "/models", None, timeout)
        try:
            return [m.id for m in _ModelList.model_validate(payload).data]
        except ValidationError:
            raise LLMError("invalid_response") from None

    def chat(self, messages: list[ChatMessage], max_tokens: int = 512) -> str:
        body = {
            "model": self.model,
            "messages": [m.model_dump() for m in messages],
            "max_tokens": max_tokens,
            "temperature": 0,
            "stream": False,
        }
        payload = self._send("POST", "/chat/completions", body, None)
        try:
            return _Completion.model_validate(payload).choices[0].message.content
        except ValidationError:
            raise LLMError("invalid_response") from None

    def _send(self, method: str, path: str, body: Any, timeout: float | None) -> Any:
        if not self.configured:
            raise LLMError("not_configured")
        key = self._key.get_secret_value().strip()
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        try:
            # Redirects are not followed, and proxy settings from the environment are ignored.
            with (
                httpx.Client(
                    transport=self._transport,
                    timeout=timeout or self._timeout,
                    trust_env=False,
                ) as http,
                http.stream(method, self._base + path, json=body, headers=headers) as response,
            ):
                if response.status_code in (401, 403):
                    raise LLMError("auth_failed")
                if response.status_code != 200:
                    logger.warning("Model server answered %s", response.status_code)
                    raise LLMError("server_error")
                raw = bytearray()
                for chunk in response.iter_bytes():
                    raw += chunk
                    if len(raw) > MAX_REPLY_BYTES:
                        raise LLMError("invalid_response")
        except httpx.TimeoutException:
            raise LLMError("timeout") from None
        except (httpx.HTTPError, httpx.InvalidURL, UnicodeError):
            raise LLMError("unreachable") from None
        try:
            return json.loads(raw)
        except ValueError:
            raise LLMError("invalid_response") from None
