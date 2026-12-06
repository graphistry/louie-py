"""default_org at login, org= per call, and the warning for requests without either."""

from __future__ import annotations

import inspect
import json
import warnings
from collections.abc import Iterator
from unittest.mock import MagicMock

import httpx
import pandas as pd
import pyarrow as pa
import pytest

import louieai
import louieai._client as client_module
from louieai._client import LouieClient
from louieai._org import NO_ORG_DEPRECATION, current_request_org, request_org
from louieai.notebook.cursor import Cursor


def arrow_file(df: pd.DataFrame) -> bytes:
    sink = pa.BufferOutputStream()
    table = pa.Table.from_pandas(df)
    with pa.ipc.new_file(sink, table.schema) as writer:
        writer.write_table(table)
    return bytes(sink.getvalue().to_pybytes())


SERVER = "https://louie.example.com"
ORG_HEADER = "X-Graphistry-Org"
ARROW_TABLE = arrow_file(pd.DataFrame({"a": [1]}))
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


class Recorder:
    """Every request the client sends, answered like a minimal Louie server."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.threads = 0
        self.expired_tokens = 0  # answer this many requests with an expired JWT

    @staticmethod
    def _chat_field(request: httpx.Request, key: str) -> str | None:
        if request.url.path == "/api/chat/" and request.content:
            try:
                body = json.loads(request.content.decode("utf-8"))
                if isinstance(body, dict):
                    val = body.get(key)
                    if val:
                        return str(val)
            except (UnicodeDecodeError, ValueError):
                pass
        return request.url.params.get(key)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.expired_tokens:
            self.expired_tokens -= 1
            return httpx.Response(401, json={"detail": "JWT token has expired"})
        path = request.url.path
        if path in ("/api/chat/", "/api/chat_upload/"):
            thread = self._chat_field(request, "dthread_id")
            if not thread:
                self.threads += 1
                thread = f"D{self.threads}"
            lines = [
                {"dthread_id": thread},
                {"payload": {"id": "B1", "type": "DfElement"}},
            ]
            return httpx.Response(200, text="\n".join(json.dumps(x) for x in lines))
        if path.endswith("/df/block/B1/arrow"):
            return httpx.Response(200, content=ARROW_TABLE)
        if path == "/api/dthreads":
            return httpx.Response(200, json={"data": [{"id": "D1", "name": "t"}]})
        if path.startswith("/api/dthread/") and path.count("/") == 3:
            return httpx.Response(200, json={"id": path.rsplit("/", 1)[1]})
        return httpx.Response(404, json={"detail": "not found"})

    def chats(self) -> list[tuple[str | None, str | None]]:
        """(org, dthread_id) of every chat request."""
        return [
            (r.headers.get(ORG_HEADER), self._chat_field(r, "dthread_id"))
            for r in self.requests
            if r.url.path == "/api/chat/"
        ]

    def orgs(self) -> list[tuple[str, str | None]]:
        return [(r.url.path, r.headers.get(ORG_HEADER)) for r in self.requests]


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Recorder:
    recorder = Recorder()
    real_client = httpx.Client

    def client_factory(*_args: object, **kwargs: object) -> httpx.Client:
        return real_client(transport=httpx.MockTransport(recorder))

    monkeypatch.setattr(client_module.httpx, "Client", client_factory)
    return recorder


@pytest.fixture
def no_warnings() -> Iterator[list[warnings.WarningMessage]]:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        yield caught


def org_warnings(
    caught: list[warnings.WarningMessage],
) -> list[warnings.WarningMessage]:
    return [w for w in caught if str(w.message) == NO_ORG_DEPRECATION]


def client(**kwargs: object) -> LouieClient:
    return LouieClient(server_url=SERVER, token="t", **kwargs)  # type: ignore[arg-type]


def test_default_org_goes_on_every_request(server: Recorder) -> None:
    lc = client(default_org="acme")
    lc.list_threads()
    lc.add_cell("", "q")
    assert {org for _, org in server.orgs()} == {"acme"}


def test_org_on_a_call_wins_for_that_call_and_its_own_requests(
    server: Recorder,
) -> None:
    lc = client(default_org="acme")
    lc.add_cell("", "q", org="globex")  # also fetches its dataframe
    lc.list_threads()
    assert server.orgs() == [
        ("/api/chat/", "globex"),
        ("/api/dthread/D1/df/block/B1/arrow", "globex"),
        ("/api/dthreads", "acme"),
    ]


def test_create_thread_passes_its_org_to_the_cell_it_adds(server: Recorder) -> None:
    client(default_org="acme").create_thread(initial_prompt="q", org="globex")
    assert {org for _, org in server.orgs()} == {"globex"}


def test_org_names_are_sent_as_slugs(server: Recorder) -> None:
    client(default_org="My Org").list_threads(org="Other Team")
    assert server.orgs() == [("/api/dthreads", "other-team")]


def test_register_sets_default_org_without_passing_it_on() -> None:
    lc = client()
    lc._auth_manager = MagicMock()
    lc.register(api_key="k", default_org="acme")
    lc._auth_manager.register.assert_called_once_with(api_key="k")
    assert lc._default_org == "acme"


def test_org_name_alone_still_sends_the_header_without_a_warning(
    server: Recorder, no_warnings: list[warnings.WarningMessage]
) -> None:
    lc = client()
    lc._auth_manager._credentials["org_name"] = "acme"
    lc.list_threads()
    assert server.orgs() == [("/api/dthreads", "acme")]
    assert org_warnings(no_warnings) == []


def test_requests_without_an_org_warn_once_per_client(
    server: Recorder, no_warnings: list[warnings.WarningMessage]
) -> None:
    lc = client()
    lc.list_threads()
    lc.list_threads()
    assert server.orgs() == [("/api/dthreads", None), ("/api/dthreads", None)]
    (warning,) = org_warnings(no_warnings)
    assert warning.category is FutureWarning


def test_an_org_on_the_call_avoids_the_warning(
    server: Recorder, no_warnings: list[warnings.WarningMessage]
) -> None:
    client().list_threads(org="acme")
    assert org_warnings(no_warnings) == []


def test_anonymous_logins_do_not_warn(
    server: Recorder, no_warnings: list[warnings.WarningMessage]
) -> None:
    LouieClient(server_url=SERVER, token="t", anonymous=True).list_threads()
    assert server.orgs() == [("/api/dthreads", None)]
    assert org_warnings(no_warnings) == []


def test_request_org_nests_and_restores() -> None:
    with request_org("acme"):
        with request_org(None):
            assert current_request_org() == "acme"
        with request_org("globex"):
            assert current_request_org() == "globex"
        assert current_request_org() == "acme"
    assert current_request_org() is None


def test_the_notebook_cursor_runs_a_query_in_its_org() -> None:
    lc = MagicMock(spec=LouieClient)
    seen: list[str | None] = []
    lc.add_cell.side_effect = lambda **_kw: (
        seen.append(current_request_org()) or client_module.Response("D1", [])
    )
    lui = Cursor(client=lc)
    lui._in_jupyter = lambda: False  # type: ignore[method-assign]
    lui("q", org="globex")
    lui("q")
    assert seen == ["globex", None]


def test_the_louie_factory_takes_default_org() -> None:
    lui = louieai.louie(server_url=SERVER, token="t", default_org="acme")
    assert lui._client._default_org == "acme"


# default_org is keyword-only, after the existing parameters.


def test_the_old_positional_order_still_works(server: Recorder) -> None:
    # server_url, graphistry_client, username, password, api_key,
    # personal_key_id, personal_key_secret, org_name, then api
    lc = LouieClient(SERVER, None, None, None, None, None, None, None, 3, token="t")
    assert lc._default_org is None
    assert lc._auth_manager._credentials["api"] == 3
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)
        lc.list_threads()
    assert server.orgs() == [("/api/dthreads", None)]


def test_default_org_is_keyword_only() -> None:
    params = inspect.signature(LouieClient.__init__).parameters
    assert params["default_org"].kind is inspect.Parameter.KEYWORD_ONLY


# register(org_name=...) acts in that org, without the no-org warning.


def test_register_with_org_name_sends_it_without_a_warning(
    server: Recorder, no_warnings: list[warnings.WarningMessage]
) -> None:
    lc = LouieClient(server_url=SERVER)
    lc._auth_manager._graphistry_client = MagicMock()
    lc._auth_manager._graphistry_client.api_token.return_value = "t"
    lc._auth_manager._graphistry_client.org_name.return_value = None
    lc.register(api_key="k", org_name="acme")
    lc.list_threads()
    assert server.orgs() == [("/api/dthreads", "acme")]
    assert org_warnings(no_warnings) == []


# org= on every remaining path: each test fails without its decorator or fix.


def test_the_auth_retry_keeps_the_org_of_the_call(server: Recorder) -> None:
    lc = client(default_org="acme")
    lc._auth_manager.handle_auth_error = lambda _e: True  # type: ignore[method-assign]
    server.expired_tokens = 1
    lc.list_threads(org="globex")
    assert server.orgs() == [("/api/dthreads", "globex"), ("/api/dthreads", "globex")]


def test_upload_dataframe_acts_in_its_org(server: Recorder) -> None:
    client(default_org="acme").upload_dataframe(
        "q", pd.DataFrame({"a": [1]}), org="globex"
    )
    assert {org for _, org in server.orgs()} == {"globex"}
    assert server.orgs()[0][0] == "/api/chat_upload/"


def test_upload_image_acts_in_its_org(server: Recorder) -> None:
    client(default_org="acme").upload_image("q", PNG, org="globex")
    assert {org for _, org in server.orgs()} == {"globex"}
    assert server.orgs()[0][0] == "/api/chat_upload/"


def test_upload_binary_acts_in_its_org(server: Recorder) -> None:
    client(default_org="acme").upload_binary("q", b"%PDF-1.4\n", org="globex")
    assert {org for _, org in server.orgs()} == {"globex"}
    assert server.orgs()[0][0] == "/api/chat_upload/"


def test_get_thread_acts_in_its_org(server: Recorder) -> None:
    client(default_org="acme").get_thread("D1", org="globex")
    assert server.orgs() == [("/api/dthread/D1", "globex")]


def test_get_thread_by_name_acts_in_its_org(server: Recorder) -> None:
    client(default_org="acme").get_thread_by_name("D1", org="globex")
    assert server.orgs() == [("/api/dthread/D1", "globex")]


# A thread belongs to one org: an implicit thread is not reused across orgs.


def test_lui_starts_a_new_thread_when_the_org_changes(server: Recorder) -> None:
    lui = Cursor(client=client(default_org="acme"))
    lui._in_jupyter = lambda: False  # type: ignore[method-assign]
    lui("q1")
    lui("q2")
    lui("q3", org="globex")
    lui("q4", org="globex")
    lui("q5")
    assert server.chats() == [
        ("acme", None),
        ("acme", "D1"),
        ("globex", None),
        ("globex", "D2"),
        ("acme", None),
    ]
    assert lui.thread_id == "D3"


def test_lui_renames_an_auto_named_thread_for_the_new_org(server: Recorder) -> None:
    lui = Cursor(client=client(default_org="acme"))
    lui._in_jupyter = lambda: False  # type: ignore[method-assign]
    lui("first question")
    lui("second question", org="globex")
    names = [
        server._chat_field(r, "name") for r in server.requests if "chat" in str(r.url)
    ]
    assert names == ["first question", "second question"]


def test_lui_keeps_a_given_thread_name_for_the_new_org(server: Recorder) -> None:
    lui = Cursor(client=client(default_org="acme"), name="Alerts")
    lui._in_jupyter = lambda: False  # type: ignore[method-assign]
    lui("q1")
    lui("q2", org="globex")
    names = [
        server._chat_field(r, "name") for r in server.requests if "chat" in str(r.url)
    ]
    assert names == ["Alerts", "Alerts"]


def test_lui_compares_orgs_as_slugs(server: Recorder) -> None:
    lui = Cursor(client=client(default_org="Other Team"))
    lui._in_jupyter = lambda: False  # type: ignore[method-assign]
    lui("q1")
    lui("q2", org="other-team")
    assert server.chats() == [("other-team", None), ("other-team", "D1")]


def test_calling_the_client_starts_a_new_thread_when_the_org_changes(
    server: Recorder,
) -> None:
    lc = client(default_org="acme")
    lc("q1")
    lc("q2")
    lc("q3", org="globex")
    lc("q4")
    assert server.chats() == [
        ("acme", None),
        ("acme", "D1"),
        ("globex", None),
        ("acme", None),
    ]


def test_calling_the_client_with_a_thread_id_uses_it(server: Recorder) -> None:
    lc = client(default_org="acme")
    lc("q1")
    lc("q2", org="globex", thread_id="G7")
    assert server.chats() == [("acme", None), ("globex", "G7")]


def test_threads_record_their_org(server: Recorder) -> None:
    lc = client(default_org="acme")
    assert lc.create_thread(initial_prompt="q", org="Globex Inc").org == "globex-inc"
    assert lc.create_thread().org == "acme"
    assert lc.get_thread("D1", org="globex").org == "globex"
    assert lc.get_thread_by_name("D1").org == "acme"
    assert [t.org for t in lc.list_threads(org="globex")] == ["globex"]


# default_org / org= name a slug: a well-formed one is sent as given (capitals
# included), a display name is converted. Rows of the review table on #65.
SLUG_ROWS = [
    # (org the Graphistry login is in, default_org / org=, header expected)
    (None, "Acme_Corp", "Acme_Corp"),
    ("my-team", "Acme_Corp", "Acme_Corp"),
    ("my-team", "ACME", "ACME"),
    ("Acme_Corp", "Acme_Corp", "Acme_Corp"),
    ("my-team", "acme-corp", "acme-corp"),
    ("my-team", "Acme Corp", "acme-corp"),
]


def logged_into(active: str | None, **kwargs: object) -> LouieClient:
    lc = client(**kwargs)
    graphistry_client = MagicMock()
    graphistry_client.org_name.return_value = active
    lc._auth_manager._graphistry_client = graphistry_client
    return lc


@pytest.mark.parametrize(("active", "org", "expected"), SLUG_ROWS)
def test_default_org_slug_is_sent_as_given(
    server: Recorder, active: str | None, org: str, expected: str
) -> None:
    logged_into(active, default_org=org).list_threads()
    assert server.orgs() == [("/api/dthreads", expected)]


@pytest.mark.parametrize(("active", "org", "expected"), SLUG_ROWS)
def test_org_on_a_call_slug_is_sent_as_given(
    server: Recorder, active: str | None, org: str, expected: str
) -> None:
    logged_into(active, default_org="my-team").list_threads(org=org)
    assert server.orgs() == [("/api/dthreads", expected)]


def test_a_token_only_client_sends_a_capitalized_default_org(server: Recorder) -> None:
    client(default_org="Acme_Corp").list_threads()
    assert server.orgs() == [("/api/dthreads", "Acme_Corp")]


def test_padding_around_an_explicit_slug_is_dropped(server: Recorder) -> None:
    client(default_org=" Acme_Corp\n").list_threads()
    assert server.orgs() == [("/api/dthreads", "Acme_Corp")]


def test_capitalized_org_keeps_the_cursor_thread(server: Recorder) -> None:
    lui = Cursor(client=client(default_org="Acme_Corp"))
    lui._in_jupyter = lambda: False  # type: ignore[method-assign]
    lui("q1")
    lui("q2", org="Acme_Corp")
    lui("q3", org="acme_corp")
    assert server.chats() == [
        ("Acme_Corp", None),
        ("Acme_Corp", "D1"),
        ("acme_corp", None),
    ]


@pytest.mark.parametrize("call", ["list_threads", "add_cell", "get_thread", "lui"])
def test_the_no_org_warning_points_at_the_callers_line(
    server: Recorder, no_warnings: list[warnings.WarningMessage], call: str
) -> None:
    lc = client()
    if call == "list_threads":
        lc.list_threads()
    elif call == "add_cell":
        lc.add_cell("", "q")
    elif call == "get_thread":
        lc.get_thread("D1")
    else:
        lui = Cursor(client=lc)
        lui._in_jupyter = lambda: False  # type: ignore[method-assign]
        lui("q")
    (warning,) = org_warnings(no_warnings)
    assert warning.filename == __file__
