"""Requests about one thread carry its ID in the X-Louie-Dthread-Id header."""

from __future__ import annotations

import json
from collections.abc import Callable

import httpx
import pandas as pd
import pyarrow as pa
import pytest

import louieai._client as client_module
from louieai._client import LouieClient
from louieai.notebook.streaming import stream_response

HEADER = "X-Louie-Dthread-Id"
THREAD = "D_abc-DEF_123"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


def arrow_file() -> bytes:
    sink = pa.BufferOutputStream()
    table = pa.table({"a": [1]})
    with pa.ipc.new_file(sink, table.schema) as writer:
        writer.write_table(table)
    return bytes(sink.getvalue().to_pybytes())


ARROW_TABLE = arrow_file()


class Recorder:
    """Every request the client sends, answered like a minimal Louie server."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.expired_tokens = 0  # answer this many requests with an expired JWT
        self.missing = ""  # answer this path with 404

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.expired_tokens:
            self.expired_tokens -= 1
            return httpx.Response(401, json={"detail": "JWT token has expired"})
        path = request.url.path
        if path == self.missing:
            return httpx.Response(404, json={"detail": "not found"})
        if path.startswith("/api/chat") and request.method == "POST":
            lines = [
                {"dthread_id": THREAD},
                {"payload": {"id": "B1", "type": "DfElement"}},
            ]
            if path == "/api/chat_singleshot/":
                return httpx.Response(200, json=lines)
            return httpx.Response(200, text="\n".join(json.dumps(x) for x in lines))
        if path.endswith("/arrow"):
            return httpx.Response(200, content=ARROW_TABLE)
        if path == "/api/dthreads":
            return httpx.Response(200, json={"data": []})
        if path == "/api/skills":
            return httpx.Response(200, json=[])
        return httpx.Response(200, json={"id": THREAD})

    def sent(self) -> list[tuple[str, str | None]]:
        return [(r.url.path, r.headers.get(HEADER)) for r in self.requests]


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Recorder:
    recorder = Recorder()
    real_client = httpx.Client

    def client_factory(*_args: object, **_kwargs: object) -> httpx.Client:
        return real_client(transport=httpx.MockTransport(recorder))

    monkeypatch.setattr(client_module.httpx, "Client", client_factory)
    return recorder


@pytest.fixture
def lc(server: Recorder) -> LouieClient:
    return LouieClient(
        server_url="https://louie.example.com", token="t", default_org="acme"
    )


Call = Callable[[LouieClient, str], object]

CHATS: dict[str, tuple[str, Call]] = {
    "chat": ("/api/chat/", lambda lc, t: lc.add_cell(t, "q")),
    "batch chat": (
        "/api/chat_singleshot/",
        lambda lc, t: lc.add_cell(t, "q", use_batch=True),
    ),
    "streaming": ("/api/chat/", lambda lc, t: stream_response(lc, t, "q")),
    "dataframe upload": (
        "/api/chat_upload/",
        lambda lc, t: lc.upload_dataframe("q", pd.DataFrame({"a": [1]}), thread_id=t),
    ),
    "image upload": (
        "/api/chat_upload/",
        lambda lc, t: lc.upload_image("q", PNG, thread_id=t),
    ),
    "binary upload": (
        "/api/chat_upload/",
        lambda lc, t: lc.upload_binary("q", b"%PDF-1.4\n", thread_id=t),
    ),
}

LOOKUPS: dict[str, Call] = {
    "table": lambda lc, t: lc._fetch_dataframe_arrow(t, "B1"),
    "binary info": lambda lc, t: lc.get_binary_info(t, "B1"),
    "binary download": lambda lc, t: lc.download_binary(t, "B1"),
    "activate skill": lambda lc, t: lc.skills.activate(t, "s"),
    "deactivate skill": lambda lc, t: lc.skills.deactivate(t, "s"),
    "get thread": lambda lc, t: lc.get_thread(t),
}


@pytest.mark.parametrize("name", CHATS)
def test_a_follow_up_names_its_thread(
    server: Recorder, lc: LouieClient, name: str
) -> None:
    path, call = CHATS[name]
    call(lc, THREAD)
    assert server.sent()[0] == (path, THREAD)


@pytest.mark.parametrize("name", CHATS)
def test_a_new_thread_has_no_id_until_the_server_answers(
    server: Recorder, lc: LouieClient, name: str
) -> None:
    path, call = CHATS[name]
    call(lc, "")
    assert server.sent() == [
        (path, None),
        (f"/api/dthread/{THREAD}/df/block/B1/arrow", THREAD),
    ]


@pytest.mark.parametrize("name", LOOKUPS)
def test_a_request_with_the_id_in_its_path_names_its_thread(
    server: Recorder, lc: LouieClient, name: str
) -> None:
    LOOKUPS[name](lc, THREAD)
    assert [header for _, header in server.sent()] == [THREAD]


def test_the_fallback_lookup_names_its_thread(
    server: Recorder, lc: LouieClient
) -> None:
    server.missing = f"/api/dthread/{THREAD}"
    lc.get_thread(THREAD)
    assert server.sent() == [
        (f"/api/dthread/{THREAD}", THREAD),
        (f"/api/dthreads/{THREAD}", THREAD),
    ]


def test_requests_about_no_thread_have_no_header(
    server: Recorder, lc: LouieClient
) -> None:
    lc.list_threads()
    lc.skills.list()
    # A name can look like an ID.
    lc.get_thread_by_name("D_sales")
    assert [header for _, header in server.sent()] == [None, None, None]


@pytest.mark.parametrize(
    "bad",
    [
        "My notebook",
        "D_",
        "D1",
        "D_" + "a" * 65,
        "D_ñandú",
        "D_١٢٣",
        "D_a b",
        "D_a\n",
        "D_a\r\nX-Evil: 1",
    ],
)
def test_a_malformed_id_is_not_sent_and_the_request_still_goes_out(
    server: Recorder, lc: LouieClient, bad: str
) -> None:
    for _, call in CHATS.values():
        call(lc, bad)
    lc.get_binary_info(bad, "B1")
    lc.skills.activate(bad, "s")
    own = [r for r in server.requests if not r.url.path.endswith("/arrow")]
    assert len(own) == len(CHATS) + 2
    assert [r.headers.get(HEADER) for r in own] == [None] * len(own)


@pytest.mark.parametrize("odd", [None, 7, b"D_abc", ["D_abc"]])
def test_an_id_that_is_not_a_string_is_ignored(lc: LouieClient, odd: object) -> None:
    assert HEADER not in lc._get_headers(dthread_id=odd)  # type: ignore[arg-type]


@pytest.mark.parametrize("name", ["chat", "dataframe upload", "activate skill"])
def test_a_token_retry_keeps_the_id(
    server: Recorder, lc: LouieClient, name: str
) -> None:
    lc._auth_manager.handle_auth_error = lambda _e: True  # type: ignore[method-assign]
    server.expired_tokens = 1
    call = CHATS[name][1] if name in CHATS else LOOKUPS[name]
    call(lc, THREAD)
    first, second = server.sent()[:2]
    assert first == second
    assert first[1] == THREAD


def test_the_other_headers_stay(server: Recorder, lc: LouieClient) -> None:
    lc.get_thread(THREAD)
    (request,) = server.requests
    assert request.headers["Authorization"] == "Bearer t"
    assert request.headers["X-Graphistry-Org"] == "acme"
