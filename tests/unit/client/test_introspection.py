"""Tests for Louie server introspection endpoints."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx
import pytest

import louieai._client as client_module
from louieai._client import LouieClient

SERVER = "https://louie.example.com"


class Recorder:
    """Mock server that records requests and returns per-path JSON responses."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.responses: dict[str, httpx.Response] = {}
        self.expired_tokens = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.expired_tokens:
            self.expired_tokens -= 1
            return httpx.Response(401, json={"detail": "JWT token has expired"})
        return self.responses.get(
            request.url.path, httpx.Response(404, json={"detail": "not found"})
        )


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Recorder:
    recorder = Recorder()
    real_client = httpx.Client

    def client_factory(**kwargs: Any) -> httpx.Client:
        return real_client(transport=httpx.MockTransport(recorder), **kwargs)

    monkeypatch.setattr(client_module.httpx, "Client", client_factory)
    return recorder


def make_client(**kwargs: Any) -> LouieClient:
    return LouieClient(server_url=SERVER, token="unit-test-token", **kwargs)


def test_version_returns_public_build_stamp_without_auth(server: Recorder) -> None:
    expected = {
        "version": "0.19.1-rc1",
        "revision": "abc1234",
        "built": "2026-11-20T12:00:00Z",
        "desktop": False,
    }
    server.responses["/api/version"] = httpx.Response(200, json=expected)

    result = LouieClient(server_url=SERVER).version()

    assert result == expected
    (request,) = server.requests
    assert request.url.path == "/api/version"
    assert "authorization" not in request.headers
    assert "x-graphistry-org" not in request.headers


def test_capabilities_returns_org_and_site_shape(server: Recorder) -> None:
    expected = {
        "site": None,
        "org": {
            "connectors": [{"name": "Warehouse", "connected": True}],
            "tools": [{"name": "Search"}],
            "models": [{"name": "Default", "model_names": ["model-a"]}],
            "model_prefs": {"preferences": {"LLM_MODEL_DEFAULT": "model-a"}},
            "websearch": None,
        },
    }
    server.responses["/api/capabilities"] = httpx.Response(200, json=expected)

    result = make_client().capabilities()

    assert result == expected
    assert server.requests[0].url.path == "/api/capabilities"


def test_account_returns_account_and_accessible_orgs_without_jwt(
    server: Recorder,
) -> None:
    server.responses["/api/account"] = httpx.Response(
        200,
        json={
            "account": {
                "username": "ada",
                "orgs": [{"slug": "acme", "name": "Acme"}],
                "jwt_token": "private-test-value",
            },
            "active_org": {"slug": "acme", "name": "Acme"},
        },
    )

    result = make_client().account()

    assert result["account"]["username"] == "ada"
    assert result["account"]["orgs"] == [{"slug": "acme", "name": "Acme"}]
    assert "jwt_token" not in result["account"]
    assert server.requests[0].url.path == "/api/account"


def test_org_override_wins_and_context_resets_to_default(server: Recorder) -> None:
    server.responses["/api/capabilities"] = httpx.Response(200, json={"org": {}})
    server.responses["/api/account"] = httpx.Response(200, json={"account": {}})
    lc = make_client(default_org="default-team")

    lc.capabilities(org="override-team")
    lc.account(org="override-team")
    lc.capabilities()

    assert [request.headers.get("x-graphistry-org") for request in server.requests] == [
        "override-team",
        "override-team",
        "default-team",
    ]


class RefreshingGraphistryClient:
    def __init__(self) -> None:
        self.token = "expired-token"
        self.refresh_count = 0

    def api_token(self) -> str:
        return self.token

    def refresh(self) -> None:
        self.refresh_count += 1
        self.token = "refreshed-token"


@pytest.mark.parametrize(
    ("method_name", "path"),
    [
        ("capabilities", "/api/capabilities"),
        ("account", "/api/account"),
    ],
)
def test_authenticated_introspection_refreshes_expired_jwt_once(
    server: Recorder, method_name: str, path: str
) -> None:
    expected = {"account": {}} if method_name == "account" else {"org": {}}
    server.responses[path] = httpx.Response(200, json=expected)
    server.expired_tokens = 1
    graphistry = RefreshingGraphistryClient()
    lc = LouieClient(
        server_url=SERVER, graphistry_client=graphistry, default_org="team-a"
    )

    method: Callable[..., dict[str, Any]] = getattr(lc, method_name)
    assert method(org="team-b") == expected

    assert graphistry.refresh_count == 1
    assert [r.headers.get("authorization") for r in server.requests] == [
        "Bearer expired-token",
        "Bearer refreshed-token",
    ]
    assert [r.headers.get("x-graphistry-org") for r in server.requests] == [
        "team-b",
        "team-b",
    ]


@pytest.mark.parametrize(
    ("method_name", "path"),
    [
        ("version", "/api/version"),
        ("capabilities", "/api/capabilities"),
        ("account", "/api/account"),
    ],
)
def test_http_errors_propagate_with_server_detail(
    server: Recorder, method_name: str, path: str
) -> None:
    server.responses[path] = httpx.Response(
        400, json={"detail": "introspection unavailable"}
    )
    lc = make_client()

    method: Callable[..., dict[str, Any]] = getattr(lc, method_name)
    with pytest.raises(
        httpx.HTTPStatusError, match="Server detail: introspection unavailable"
    ):
        method()


@pytest.mark.parametrize(
    ("method_name", "path"),
    [
        ("version", "/api/version"),
        ("capabilities", "/api/capabilities"),
        ("account", "/api/account"),
    ],
)
def test_non_object_json_response_is_rejected(
    server: Recorder, method_name: str, path: str
) -> None:
    server.responses[path] = httpx.Response(200, json=["unexpected"])
    lc = make_client()

    method: Callable[..., dict[str, Any]] = getattr(lc, method_name)
    with pytest.raises(RuntimeError, match="response was not an object"):
        method()
