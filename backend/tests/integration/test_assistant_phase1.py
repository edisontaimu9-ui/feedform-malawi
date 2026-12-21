"""Ask FeedForm phase 1: the model connection, against a fake model server."""

from collections.abc import Callable
from typing import Any, cast

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.assistant import get_llm_client
from app.assistant.client import MAX_REPLY_BYTES, ChatMessage, LLMClient, LLMError
from app.core.config import Settings, get_settings

KEY = "secret-token-123"
BASE = "https://model.example/v1"
HEALTH = "/api/v1/assistant/health"
ASK = [ChatMessage(role="user", content="Hello")]
Handler = Callable[[httpx.Request], httpx.Response]


def settings_with(**values: Any) -> Settings:
    return Settings(**({"_env_file": None} | values))


def make(handler: Handler, **changes: object) -> LLMClient:
    values = {"llm_base_url": BASE, "llm_model": "m1", "llm_api_key": KEY} | changes
    return LLMClient(settings_with(**values), httpx.MockTransport(handler))


def models(_: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"data": [{"id": "m1"}]})


def raises(error: type[Exception]) -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error(f"failed at {request.url} with {KEY}")

    return handler


def reason(call: Callable[[], object]) -> str:
    with pytest.raises(LLMError) as caught:
        call()
    assert KEY not in str(caught.value) and "example" not in str(caught.value)
    assert caught.value.__suppress_context__ or caught.value.__context__ is None
    return caught.value.reason


def test_a_question_is_sent_with_the_key_and_the_reply_returned() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"content": "Hi"}}]})

    assert make(handler).chat(ASK) == "Hi"
    assert str(seen[0].url) == f"{BASE}/chat/completions"
    assert seen[0].headers["Authorization"] == f"Bearer {KEY}"


@pytest.mark.parametrize(
    ("handler", "expected"),
    [
        (raises(httpx.ConnectError), "unreachable"),
        (raises(httpx.ReadTimeout), "timeout"),
        (lambda r: httpx.Response(401), "auth_failed"),
        (lambda r: httpx.Response(403), "auth_failed"),
        (lambda r: httpx.Response(500, text=KEY), "server_error"),
        (
            lambda r: httpx.Response(302, headers={"Location": "https://other.example"}),
            "server_error",
        ),
        (lambda r: httpx.Response(200, text="not json"), "invalid_response"),
        (lambda r: httpx.Response(200, json={"choices": []}), "invalid_response"),
        (lambda r: httpx.Response(200, content=b"x" * (MAX_REPLY_BYTES + 1)), "invalid_response"),
    ],
)
def test_every_failure_has_a_fixed_reason(handler: Handler, expected: str) -> None:
    assert reason(lambda: make(handler).chat(ASK)) == expected


@pytest.mark.parametrize(
    "changes",
    [
        {"llm_base_url": ""},
        {"llm_model": " "},
        {"llm_base_url": "http://model.example/v1"},
        {"llm_base_url": "https://user:pw@model.example/v1"},
        {"llm_base_url": "http://[broken"},
    ],
)
def test_missing_or_unsafe_settings_send_nothing(changes: dict[str, str]) -> None:
    def never(_: httpx.Request) -> httpx.Response:
        raise AssertionError("a request was sent")

    assert reason(lambda: make(never, **changes).chat(ASK)) == "not_configured"


def test_plain_http_is_allowed_to_this_machine_only() -> None:
    assert make(models, llm_base_url="http://127.0.0.1:11434/v1").list_models() == ["m1"]


def test_the_key_is_hidden_and_blank_settings_mean_the_default() -> None:
    settings = settings_with(llm_api_key=KEY, assistant_enabled="", llm_timeout_seconds="")
    assert KEY not in repr(settings) and KEY not in str(settings.model_dump())
    assert settings.assistant_enabled is False
    assert settings.llm_timeout_seconds == 30


def ask_health(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, handler: Handler, enabled: str = "true"
) -> dict[str, str | None]:
    monkeypatch.setenv("ASSISTANT_ENABLED", enabled)
    get_settings.cache_clear()
    app = cast(FastAPI, client.app)
    app.dependency_overrides[get_llm_client] = lambda: make(handler)
    try:
        response = client.get(HEALTH)
    finally:
        del app.dependency_overrides[get_llm_client]
        get_settings.cache_clear()
    assert response.status_code == 200
    assert KEY not in response.text and "example" not in response.text
    return response.json()


@pytest.mark.parametrize(
    ("handler", "enabled", "expected"),
    [
        (models, "true", {"status": "ok", "model": "m1"}),
        (models, "false", {"status": "disabled", "model": None}),
        (
            lambda r: httpx.Response(200, json={"data": []}),
            "true",
            {"status": "model_missing", "model": "m1"},
        ),
        (
            lambda r: httpx.Response(200, json={"oops": 1}),
            "true",
            {"status": "invalid_response", "model": None},
        ),
        (raises(httpx.ConnectError), "true", {"status": "unreachable", "model": None}),
    ],
)
def test_health_reports_the_state(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    handler: Handler,
    enabled: str,
    expected: dict[str, str | None],
) -> None:
    assert ask_health(client, monkeypatch, handler, enabled) == expected


def test_health_needs_a_signed_in_person(anon_client: TestClient) -> None:
    assert anon_client.get(HEALTH).status_code == 401
