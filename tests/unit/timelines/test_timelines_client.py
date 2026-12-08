"""Contract tests for the public Timelines REST client."""

from __future__ import annotations

import json
from collections.abc import Generator

import httpx
import pytest

import louieai
from louieai._client import LouieClient
from louieai._timeline_types import (
    Timeline,
    TimelineCreateRequest,
    TimelineGenerateRequest,
    TimelineGoldShape,
    TimelineManifest,
    TimelineSearchHit,
)
from louieai._timelines import TimelinesClient


def _manifest(timeline_id: str = "tl-1") -> dict[str, object]:
    return {
        "id": timeline_id,
        "name": "Incident review",
        "entrypoint": "Review the incident",
        "author": 12,
        "author_name": "Analyst",
        "org": 34,
        "org_name": "Security",
        "share_mode": "Private",
        "folder": "Timelines",
        "status": "ready",
        "error": None,
        "progress": None,
        "source_dthread_id": "notebook-1",
        "source_run_id": None,
        "generation": 1,
        "state_version": 1,
        "severity": "medium",
        "n_beats": 1,
        "n_iocs": 0,
        "n_hosts": 1,
        "blast_radius": 1,
        "crown_jewel": None,
        "window_start": "2026-12-06T08:00:00",
        "window_end": "2026-12-06T08:00:00",
        "created_at": "2026-12-06T08:01:00",
        "updated_at": "2026-12-06T08:01:00",
    }


@pytest.fixture
def client_and_requests() -> Generator[
    tuple[LouieClient, list[httpx.Request]], None, None
]:
    requests: list[httpx.Request] = []
    manifest = _manifest()
    hit = {"timeline": manifest, "shared": ["host-17"], "score": 2.5}

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.method == "GET" and request.url.path == "/api/timeline":
            return httpx.Response(200, json=[manifest], request=request)
        if request.method == "GET" and request.url.path.endswith("/search"):
            return httpx.Response(200, json=[hit], request=request)
        if request.method == "GET" and request.url.path.endswith("/related"):
            return httpx.Response(200, json=[hit], request=request)
        if request.method == "GET":
            return httpx.Response(
                200, json={**manifest, "gold_shape": {"spine": []}}, request=request
            )
        if request.method == "POST":
            status = 202 if request.url.path.endswith("/generate") else 201
            return httpx.Response(
                status,
                json={**manifest, "status": "generating"},
                request=request,
            )
        if request.method == "DELETE":
            return httpx.Response(204, request=request)
        return httpx.Response(405, request=request)

    client = LouieClient(
        server_url="https://louie.example.test",
        token="test-token",
        default_org="team-a",
    )
    client._client.close()
    client._client = httpx.Client(transport=httpx.MockTransport(handle))
    yield client, requests
    client._client.close()


def test_timeline_routes_payloads_and_org_scope(client_and_requests) -> None:
    client, requests = client_and_requests
    assert client.timelines is client.timelines
    assert client.timelines.list()[0]["id"] == "tl-1"
    assert client.timelines.search("host-17", org="team-b")[0]["score"] == 2.5
    assert client.timelines.related("tl/1")[0]["shared"] == ["host-17"]
    assert client.timelines.get("tl/1")["gold_shape"] == {"spine": []}

    gold_shape = {"spine": []}
    client.timelines.create(
        gold_shape,
        name="Saved incident",
        source_notebook_id="notebook-1",
        share_mode="Organization",
    )
    client.timelines.generate(
        "Investigate host-17", source_notebook_id="notebook-2", effort="high"
    )
    client.timelines.delete("tl/1")

    assert [
        (request.method, request.url.raw_path.decode().split("?")[0])
        for request in requests
    ] == [
        ("GET", "/api/timeline"),
        ("GET", "/api/timeline/search"),
        ("GET", "/api/timeline/tl%2F1/related"),
        ("GET", "/api/timeline/tl%2F1"),
        ("POST", "/api/timeline"),
        ("POST", "/api/timeline/generate"),
        ("DELETE", "/api/timeline/tl%2F1"),
    ]
    assert requests[0].headers["X-Graphistry-Org"] == "team-a"
    assert requests[1].headers["X-Graphistry-Org"] == "team-b"
    assert requests[2].headers["X-Graphistry-Org"] == "team-a"
    assert all(
        request.headers["X-Graphistry-Org"] == "team-a" for request in requests[3:]
    )
    assert str(requests[1].url.params) == "q=host-17"
    assert json.loads(requests[4].content) == {
        "gold_shape": gold_shape,
        "name": "Saved incident",
        "source_dthread_id": "notebook-1",
        "share_mode": "Organization",
        "folder": "Timelines",
    }
    assert json.loads(requests[5].content) == {
        "prompt": "Investigate host-17",
        "source_dthread_id": "notebook-2",
        "share_mode": "Private",
        "effort": "high",
    }


def test_timeline_methods_raise_for_http_errors(client_and_requests) -> None:
    client, _ = client_and_requests
    client._client.close()
    client._client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                404, json={"detail": "Timeline missing"}, request=request
            )
        )
    )
    with pytest.raises(httpx.HTTPStatusError, match="Timeline missing"):
        client.timelines.get("missing")
    client._client.close()


def test_public_timeline_types_are_exported_and_used_by_api() -> None:
    assert louieai.Timeline is Timeline
    assert louieai.TimelineManifest is TimelineManifest
    assert louieai.TimelineSearchHit is TimelineSearchHit
    assert louieai.TimelineCreateRequest is TimelineCreateRequest
    assert louieai.TimelineGenerateRequest is TimelineGenerateRequest
    assert louieai.TimelineGoldShape is TimelineGoldShape
    assert "LouieClient" not in louieai.__all__
    assert TimelinesClient.list.__annotations__["return"] == (
        "builtins.list[TimelineManifest]"
    )
    assert TimelinesClient.create.__annotations__["gold_shape"] == "TimelineGoldShape"
