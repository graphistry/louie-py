"""Contract tests for the public Skills REST client."""

from __future__ import annotations

import json
from unittest.mock import Mock

import httpx
import pytest

import louieai
from louieai._client import LouieClient, Response
from louieai._skill_types import Skill, SkillImportManifestEntry, SkillImportPlan
from louieai._skills import SkillsClient
from louieai.notebook.cursor import Cursor


@pytest.fixture
def recorder(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[LouieClient, list[httpx.Request]]:
    requests: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/api/skills" or request.url.path.endswith("/files"):
            return httpx.Response(200, json=[], request=request)
        if "/files/" in request.url.path and request.method == "GET":
            return httpx.Response(200, content=b"file bytes", request=request)
        if request.method == "DELETE":
            if "/active-skills/" in request.url.path:
                return httpx.Response(200, json={"ok": True}, request=request)
            return httpx.Response(204, request=request)
        return httpx.Response(200, json={"ok": True}, request=request)

    client = LouieClient(
        server_url="https://louie.example.test",
        token="test-token",
        default_org="team-a",
    )
    client._client.close()
    client._client = httpx.Client(transport=httpx.MockTransport(handle))
    yield client, requests
    client._client.close()


def test_skill_crud_uses_expected_methods_payloads_and_org(recorder) -> None:
    client, requests = recorder

    assert client.skills.list() == []
    client.skills.create("Research", description="Notes", folder="Work")
    client.skills.get("skill /1", org="team-b")
    client.skills.update("s1", description="Updated")
    client.skills.delete("s1")

    assert [(request.method, request.url.path) for request in requests] == [
        ("GET", "/api/skills"),
        ("POST", "/api/skills"),
        ("GET", "/api/skills/skill /1"),
        ("PUT", "/api/skills/s1"),
        ("DELETE", "/api/skills/s1"),
    ]
    assert (
        requests[1].read()
        == b'{"name":"Research","description":"Notes","folder":"Work"}'
    )
    assert requests[2].headers["X-Graphistry-Org"] == "team-b"
    assert requests[0].headers["X-Graphistry-Org"] == "team-a"
    assert json.loads(requests[3].read()) == {"description": "Updated"}


def test_skill_file_methods_quote_paths_and_preserve_nested_paths(recorder) -> None:
    client, requests = recorder
    client.skills.list_files("s1")
    assert client.skills.get_file("s1", "guides/a b.md") == b"file bytes"
    client.skills.put_file("s1", "guides/a b.md", b"contents")
    client.skills.rename_file("s1", "guides/a b.md", "guides/c.md")
    client.skills.delete_file("s1", "guides/c.md")

    assert [request.method for request in requests] == [
        "GET",
        "GET",
        "PUT",
        "POST",
        "DELETE",
    ]
    assert requests[1].url.raw_path.decode() == "/api/skills/s1/files/guides/a%20b.md"
    assert requests[2].content == b"contents"
    assert json.loads(requests[3].content) == {"new_path": "guides/c.md"}


def test_thread_activation_quotes_refs_and_uses_json_payload(recorder) -> None:
    client, requests = recorder
    client.skills.activate("thread/1", "custom:skill/a", state="excluded")
    client.skills.deactivate("thread/1", "custom:skill/a")

    assert requests[0].url.raw_path.decode() == (
        "/api/dthreads/thread%2F1/active-skills"
    )
    assert json.loads(requests[0].content) == {
        "skill_ref": "custom:skill/a",
        "state": "excluded",
    }
    assert requests[1].url.raw_path.decode() == (
        "/api/dthreads/thread%2F1/active-skills/custom%3Askill%2Fa"
    )


def test_import_plan_and_multipart_import(recorder) -> None:
    client, requests = recorder
    client.skills.plan_import(
        [{"path": "SKILL.md", "size": 20}], name="Research", declared_entry_count=1
    )
    client.skills.import_files(
        [("notes.txt", b"hello")], paths=["docs/notes.txt"], dry_run=True
    )

    assert requests[0].url.path == "/api/skills/import/plan"
    assert json.loads(requests[0].content) == {
        "manifest": [{"path": "SKILL.md", "size": 20}],
        "name": "Research",
        "declared_entry_count": 1,
    }
    assert requests[1].url.path == "/api/skills/import"
    body = requests[1].content.decode()
    assert 'name="file"' in body
    assert "docs/notes.txt" in body
    assert 'name="paths"' in body
    assert '["docs/notes.txt"]' in body
    assert 'name="dry_run"' in body and "true" in body


def test_public_skill_wire_types_are_exported_and_used_by_api() -> None:
    assert louieai.Skill is Skill
    assert louieai.SkillImportManifestEntry is SkillImportManifestEntry
    assert louieai.SkillImportPlan is SkillImportPlan
    assert "LouieClient" not in louieai.__all__
    assert SkillsClient.list.__annotations__["return"] == "builtins.list[Skill]"
    assert (
        SkillsClient.plan_import.__annotations__["manifest"]
        == "Sequence[SkillImportManifestEntry]"
    )


def test_skill_methods_raise_for_http_errors(recorder) -> None:
    client, _ = recorder
    client._client.close()
    client._client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                404, json={"detail": "missing"}, request=request
            )
        )
    )
    with pytest.raises(httpx.HTTPStatusError, match="missing"):
        client.skills.get("missing")


def test_per_call_skill_selection_reaches_direct_and_cursor_requests() -> None:
    client = LouieClient(token="test-token", default_org="team-a")
    response = Response("thread-1", [])
    client._chat_singleshot = Mock(return_value=response)
    client.add_cell("", "Review this", skills=["guide-a", "guide-b"], use_batch=True)
    params = client._chat_singleshot.call_args.args[0]
    assert params["skills"] == "guide-a,guide-b"

    client.add_cell = Mock(return_value=response)
    cursor = Cursor(client=client)
    cursor("Review this", skills=["guide-a"])
    assert client.add_cell.call_args.kwargs["skills"] == ["guide-a"]
    client._client.close()


def test_per_call_skill_selection_reaches_each_upload(monkeypatch) -> None:
    import pandas as pd

    import louieai._upload as upload_module

    requests: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text='{"dthread_id":"thread-1"}\n', request=request)

    real_client = httpx.Client

    def client_factory(*args, **kwargs):
        return real_client(transport=httpx.MockTransport(handle), **kwargs)

    monkeypatch.setattr(upload_module.httpx, "Client", client_factory)
    client = LouieClient(token="test-token", default_org="team-a")
    client.upload_dataframe("Analyze", pd.DataFrame({"value": [1]}), skills=["guide-a"])
    client.upload_image("Describe", b"\x89PNG\r\n\x1a\n", skills=["guide-b"])
    client.upload_binary("Summarize", b"document", skills=["guide-c"])

    assert len(requests) == 3
    for request, skill in zip(requests, ("guide-a", "guide-b", "guide-c"), strict=True):
        assert request.url.path == "/api/chat_upload/"
        assert f'["{skill}"]'.encode() in request.content
    client._client.close()
