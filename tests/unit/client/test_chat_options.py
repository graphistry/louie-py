"""Tests for per-request chat options and JSON-body requests."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

import httpx
import pandas as pd
import pytest

import louieai._client as client_module
import louieai.notebook.streaming as streaming_module
from louieai._client import LouieClient
from louieai.notebook.cursor import Cursor

SERVER = "https://louie.example.invalid"


class ChatRecorder:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path.endswith("chat_singleshot/"):
            payload: Any = [{"dthread_id": "thread-1"}]
            return httpx.Response(200, json=payload)
        return httpx.Response(200, text='{"dthread_id": "thread-1"}\n')


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch) -> ChatRecorder:
    recorder = ChatRecorder()
    real_client = httpx.Client

    def client_factory(*args: Any, **kwargs: Any) -> httpx.Client:
        kwargs["transport"] = httpx.MockTransport(recorder)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(client_module.httpx, "Client", client_factory)
    return recorder


def make_client(**kwargs: Any) -> LouieClient:
    return LouieClient(server_url=SERVER, token="test-token", **kwargs)


def json_body(request: httpx.Request) -> dict[str, Any]:
    return json.loads(request.content)


def test_add_cell_sends_long_prompt_and_options_in_json(recorder: ChatRecorder) -> None:
    prompt = "summarize " * 5_000
    options = {"model": "model-id", "tools_exclude": ["tool-name"]}
    client = make_client(default_org="default-team")

    response = client.add_cell(
        "thread-1", prompt, org="override-team", options=options, use_batch=False
    )

    (request,) = recorder.requests
    body = json_body(request)
    assert response.thread_id == "thread-1"
    assert request.url.path == "/api/chat/"
    assert request.url.query == b""
    assert body["query"] == prompt
    assert body["options"] == options
    assert request.headers["x-graphistry-org"] == "override-team"


def test_add_cell_without_options_remains_compatible(recorder: ChatRecorder) -> None:
    client = make_client(default_org="default-team")

    client.add_cell("thread-1", "plain prompt", use_batch=False)

    (request,) = recorder.requests
    body = json_body(request)
    assert request.url.query == b""
    assert body["query"] == "plain prompt"
    assert "options" not in body
    assert request.headers["x-graphistry-org"] == "default-team"


def test_louie_client_callable_forwards_options(recorder: ChatRecorder) -> None:
    client = make_client()

    client("callable query", options={"temperature": 0.2})

    (request,) = recorder.requests
    assert json_body(request)["options"] == {"temperature": 0.2}


def test_singleshot_uses_json_body_and_serializes_tool_lists(
    recorder: ChatRecorder,
) -> None:
    options: Mapping[str, Any] = {"tools": ["tool-a", "tool-b"], "temperature": 0.2}
    client = make_client()

    client.add_cell("", "single shot", options=options, use_batch=True)

    (request,) = recorder.requests
    assert request.url.path == "/api/chat_singleshot/"
    assert request.url.query == b""
    assert json_body(request)["options"] == dict(options)


def test_notebook_cursor_passes_options_on_regular_and_streaming_calls(
    recorder: ChatRecorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = make_client(default_org="default-team")
    options = {"model": "model-id", "tools": ["tool-name"]}

    regular = Cursor(client=client)
    regular._get_or_create_thread = lambda: "thread-1"  # type: ignore[method-assign]
    monkeypatch.setattr(regular, "_in_jupyter", lambda: False)
    regular("regular query", options=options, org="regular-team")

    streaming = Cursor(client=client)
    streaming._get_or_create_thread = lambda: "thread-1"  # type: ignore[method-assign]
    monkeypatch.setattr(streaming, "_in_jupyter", lambda: True)
    monkeypatch.setattr(streaming_module, "HAS_IPYTHON", False)
    streaming("streaming query", options=options, org="stream-team")

    regular_request, streaming_request = recorder.requests
    assert json_body(regular_request)["options"] == options
    assert json_body(streaming_request)["options"] == options
    assert regular_request.url.query == streaming_request.url.query == b""
    assert regular_request.headers["x-graphistry-org"] == "regular-team"
    assert streaming_request.headers["x-graphistry-org"] == "stream-team"


def test_cursor_rejects_options_for_upload_inputs() -> None:
    client = make_client()
    cursor = Cursor(client=client)

    with pytest.raises(ValueError, match="text chat queries only"):
        cursor("query", pd.DataFrame(), options={"temperature": 0.2})
