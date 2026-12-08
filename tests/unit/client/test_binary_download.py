"""Tests for retrieving binary elements from chat responses."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

import louieai._client as client_module
from louieai._client import LouieClient
from louieai.notebook.cursor import Cursor

SERVER = "https://louie.example.invalid"
THREAD_ID = "D_thread-1"
ELEMENT_ID = "B_element-1"
BINARY_BYTES = b"\x00\x01artifact\xff"
INFO = {
    "id": ELEMENT_ID,
    "type": "BinaryElement",
    "filename": "artifact.bin",
    "content_type": "application/octet-stream",
    "size": len(BINARY_BYTES),
    "has_data": True,
    "has_filepath": False,
}


class BinaryRecorder:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.expired_requests = 0
        self.status_by_path: dict[str, int] = {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.expired_requests:
            self.expired_requests -= 1
            return httpx.Response(401, json={"detail": "JWT token has expired"})

        status = self.status_by_path.get(request.url.path, 200)
        if status != 200:
            return httpx.Response(status, json={"detail": "binary request failed"})
        if request.url.path.endswith("/info"):
            return httpx.Response(200, json=INFO)
        if request.url.path.endswith("/download"):
            return httpx.Response(200, content=BINARY_BYTES)
        return httpx.Response(
            200,
            text=(
                json.dumps({"dthread_id": THREAD_ID})
                + "\n"
                + json.dumps(
                    {
                        "payload": {
                            "id": ELEMENT_ID,
                            "type": "BinaryElement",
                            "filename": "artifact.bin",
                        }
                    }
                )
                + "\n"
            ),
        )


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch) -> BinaryRecorder:
    recorder = BinaryRecorder()
    real_client = httpx.Client

    def client_factory(*args: Any, **kwargs: Any) -> httpx.Client:
        kwargs["transport"] = httpx.MockTransport(recorder)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(client_module.httpx, "Client", client_factory)
    return recorder


def make_client(**kwargs: Any) -> LouieClient:
    return LouieClient(server_url=SERVER, token="test-token", **kwargs)


def test_binary_info_and_download_return_metadata_and_bytes(
    recorder: BinaryRecorder,
) -> None:
    client = make_client(default_org="default-team")

    info = client.get_binary_info(THREAD_ID, ELEMENT_ID)
    data = client.download_binary(THREAD_ID, ELEMENT_ID, org="override-team")

    assert info == INFO
    assert data == BINARY_BYTES
    assert recorder.requests[0].url.path.endswith(f"/{ELEMENT_ID}/info")
    assert recorder.requests[1].url.path.endswith(f"/{ELEMENT_ID}/download")
    assert recorder.requests[0].headers["x-graphistry-org"] == "default-team"
    assert recorder.requests[1].headers["x-graphistry-org"] == "override-team"


def test_response_and_cursor_helpers_use_response_thread_and_org(
    recorder: BinaryRecorder,
) -> None:
    client = make_client(default_org="default-team")
    response = client.add_cell(
        "", "create a binary artifact", org="response-team", use_batch=False
    )
    cursor = Cursor(client=client)
    cursor._history.append(response)

    assert response.binary_elements[0]["id"] == ELEMENT_ID
    assert response.get_binary_info(ELEMENT_ID) == INFO
    assert response.download_binary(ELEMENT_ID) == BINARY_BYTES
    assert cursor.binary_elements[0]["id"] == ELEMENT_ID
    assert cursor.get_binary_info(ELEMENT_ID) == INFO
    assert cursor.download_binary(ELEMENT_ID) == BINARY_BYTES
    assert cursor[-1].download_binary(ELEMENT_ID) == BINARY_BYTES
    assert all(
        request.headers.get("x-graphistry-org") == "response-team"
        for request in recorder.requests
    )


class RefreshingGraphistryClient:
    def __init__(self) -> None:
        self.token = "expired-token"
        self.refresh_count = 0

    def api_token(self) -> str:
        return self.token

    def refresh(self) -> None:
        self.refresh_count += 1
        self.token = "refreshed-token"


@pytest.mark.parametrize("method_name", ["get_binary_info", "download_binary"])
def test_binary_requests_refresh_expired_jwt_once(
    recorder: BinaryRecorder, method_name: str
) -> None:
    recorder.expired_requests = 1
    graphistry = RefreshingGraphistryClient()
    client = LouieClient(server_url=SERVER, graphistry_client=graphistry)

    result = getattr(client, method_name)(THREAD_ID, ELEMENT_ID)

    assert graphistry.refresh_count == 1
    assert [request.headers["authorization"] for request in recorder.requests] == [
        "Bearer expired-token",
        "Bearer refreshed-token",
    ]
    assert result == (INFO if method_name == "get_binary_info" else BINARY_BYTES)


@pytest.mark.parametrize(
    ("method_name", "suffix", "status"),
    [
        ("get_binary_info", "/info", 404),
        ("download_binary", "/download", 403),
    ],
)
def test_binary_http_errors_propagate(
    recorder: BinaryRecorder, method_name: str, suffix: str, status: int
) -> None:
    path = f"/api/chat/{THREAD_ID}/binary/{ELEMENT_ID}{suffix}"
    recorder.status_by_path[path] = status
    client = make_client()

    with pytest.raises(httpx.HTTPStatusError) as error:
        getattr(client, method_name)(THREAD_ID, ELEMENT_ID)

    assert error.value.response.status_code == status
