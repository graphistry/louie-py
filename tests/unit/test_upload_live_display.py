"""Live notebook rendering for the three upload transports."""

from __future__ import annotations

import io
import json
import re
import time
from unittest.mock import MagicMock, Mock, call, patch

import httpx
import pandas as pd
import pytest

from louieai import _upload
from louieai._client import LouieClient
from louieai._upload import UploadClient
from louieai.notebook.cursor import Cursor

_REAL_HTTPX_CLIENT = httpx.Client


def _display_context(factory):
    return _upload._use_upload_display_factory(factory)


class RecordingDisplay:
    def __init__(self):
        self.updates = []
        self.elements_by_id = {}
        self.finalize_count = 0
        self.finalized_elements = None
        self._render_disabled = False

    def update(self, message):
        self.updates.append(message)

    def finalize(self):
        self.finalize_count += 1
        self.finalized_elements = {
            key: dict(value) for key, value in self.elements_by_id.items()
        }


def _mock_transport(lines):
    stream_response = Mock()
    stream_response.iter_lines.return_value = iter(lines)
    stream_response.raise_for_status.return_value = None
    stream_cm = MagicMock()
    stream_cm.__enter__.return_value = stream_response
    stream_cm.__exit__.return_value = None
    client = MagicMock()
    client.__enter__.return_value = client
    client.__exit__.return_value = None
    client.stream.return_value = stream_cm
    return client


@pytest.mark.parametrize("upload_kind", ["dataframe", "image", "binary"])
def test_uploads_update_live_display_and_finalize_hydrated_response(upload_kind):
    parsed = {
        "dthread_id": "thread-1",
        "elements": [
            {"id": "answer", "type": "TextElement", "text": "final answer"},
            {"id": "table-1", "type": "DfElement", "metadata": {"shape": [1, 1]}},
        ],
        "stream_messages": [{"type": "done"}],
    }
    mock_client = Mock()
    mock_client._get_headers.return_value = {"Authorization": "Bearer test"}
    mock_client._timeout = 60
    mock_client._streaming_timeout = 30
    mock_client.server_url = "https://api.example.test"
    mock_client._parse_jsonl_response.return_value = parsed
    mock_client._fetch_dataframe_arrow.return_value = pd.DataFrame({"value": [1]})
    mock_client._effective_org.return_value = None
    mock_client.auth_manager.handle_auth_error.return_value = False
    upload_client = UploadClient(mock_client)
    messages = [
        {
            "type": "StreamingApiMessageRunUpdate",
            "run_node": {"id": "run-1", "node_type": "Run", "state": "Running"},
        },
        {
            "type": "StreamingApiMessageRunUpdate",
            "run_node": {
                "id": "method-1",
                "node_type": "MethodRun",
                "state": "Running",
                "action": {"expression": "filter rows"},
            },
        },
        {
            "type": "StreamingApiMessageTrace",
            "payload": {"message": "starting filter"},
        },
        {
            "type": "StreamingApiMessageOutputUpdate",
            "position": 0,
            "payload": {"id": "answer", "type": "TextElement", "text": "first"},
        },
        {
            "type": "StreamingApiMessageOutputUpdate",
            "position": 0,
            "payload": {
                "id": "answer",
                "type": "TextElement",
                "text": "final answer",
            },
        },
    ]
    update_lines = [
        json.dumps(messages[0]),
        json.dumps(messages[1]) + json.dumps(messages[2]),
        json.dumps(messages[3]),
        json.dumps(messages[4]),
    ]
    display = RecordingDisplay()

    with (
        _display_context(lambda: display),
        patch("httpx.Client", return_value=_mock_transport(update_lines)),
    ):
        if upload_kind == "dataframe":
            response = upload_client.upload_dataframe(
                "analyze", pd.DataFrame({"value": [1]}), format="csv"
            )
        elif upload_kind == "image":
            response = upload_client.upload_image("describe", b"\x89PNG\r\n\x1a\n")
        else:
            response = upload_client.upload_binary(
                "summarize", io.BytesIO(b"file"), filename="sample.txt"
            )

    assert display.updates == messages
    assert display.finalize_count == 1
    assert display.finalized_elements["table-1"]["table"].equals(
        pd.DataFrame({"value": [1]})
    )
    assert response.elements[0]["text"] == "final answer"
    mock_client._parse_jsonl_response.assert_called_once_with(
        "".join(f"{line}\n" for line in update_lines)
    )


@pytest.mark.parametrize(
    "retry_succeeds", [True, False], ids=["retry-succeeds", "retry-rejected-again"]
)
def test_auth_retry_uses_one_live_card_on_real_httpx_transport(retry_succeeds):
    mock_client = Mock()
    mock_client._get_headers.return_value = {"Authorization": "Bearer test"}
    mock_client._timeout = 60
    mock_client._streaming_timeout = 30
    mock_client.server_url = "https://api.example.test"
    mock_client._parse_jsonl_response.return_value = {
        "dthread_id": "thread-1",
        "elements": [{"id": "answer", "type": "TextElement", "text": "ok"}],
    }
    mock_client._effective_org.return_value = None
    mock_client.auth_manager.handle_auth_error.return_value = True
    upload_client = UploadClient(mock_client)
    displays = []
    lines = [
        '{"type":"StreamingApiMessageOutputUpdate","position":0,'
        '"payload":{"id":"answer","type":"TextElement","text":"ok"}}'
    ]

    def handler(request):
        if len(requests) == 0 or (not retry_succeeds and len(requests) == 1):
            requests.append(request)
            return httpx.Response(401, json={"detail": "JWT expired"}, request=request)
        requests.append(request)
        return httpx.Response(200, text="\n".join(lines), request=request)

    requests = []
    transport = httpx.MockTransport(handler)

    with (
        _display_context(lambda: displays.append(RecordingDisplay()) or displays[-1]),
        patch(
            "httpx.Client",
            side_effect=lambda **kwargs: _REAL_HTTPX_CLIENT(
                transport=transport, **kwargs
            ),
        ),
    ):
        if retry_succeeds:
            response = upload_client.upload_binary(
                "summarize", io.BytesIO(b"file"), filename="sample.txt"
            )
            assert response.thread_id == "thread-1"
        else:
            with pytest.raises(httpx.HTTPStatusError):
                upload_client.upload_binary(
                    "summarize", io.BytesIO(b"file"), filename="sample.txt"
                )

    assert len(requests) == 2
    assert len(displays) == 1
    assert displays[0].finalize_count == 1
    if retry_succeeds:
        assert displays[0].finalized_elements["answer"]["text"] == "ok"
        assert "error" not in displays[0].finalized_elements
    else:
        assert displays[0].finalized_elements["error"]["type"] == "ExceptionElement"
    assert mock_client.auth_manager.handle_auth_error.call_count == 1


@pytest.mark.parametrize("upload_kind", ["dataframe", "image", "binary"])
@pytest.mark.parametrize("retry", [False, True], ids=["no-retry", "one-retry"])
def test_cursor_upload_elapsed_time_includes_transfer_and_retry(upload_kind, retry):
    """Upload cards measure from cursor entry, including transfer and retries."""
    from louieai.notebook import streaming

    delay = 0.25
    request_times = []
    rendered = []
    displays = []
    line = '{"type":"StreamingApiMessageStart","dthread_id":"thread-time"}'

    def handler(request):
        request_times.append(time.time())
        request_number = len(request_times)
        time.sleep(delay)
        if retry and request_number == 1:
            return httpx.Response(
                401,
                json={"detail": "JWT token expired"},
                request=request,
            )
        return httpx.Response(200, text=line, request=request)

    transport = httpx.MockTransport(handler)
    client = LouieClient(
        server_url="https://api.example.test", token="test-token", timeout=10
    )
    client.auth_manager.handle_auth_error = Mock(return_value=True)
    cursor = Cursor(client=client)

    class CountingDisplay(streaming.StreamingDisplay):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            displays.append(self)

    def display_html(value):
        rendered.append(str(value))

    try:
        with (
            patch("louieai.notebook.cursor.Cursor._in_jupyter", return_value=True),
            patch("louieai.notebook.streaming.StreamingDisplay", CountingDisplay),
            patch("louieai.notebook.streaming.HAS_IPYTHON", True),
            patch("louieai.notebook.streaming.HTML", side_effect=lambda value: value),
            patch("louieai.notebook.streaming.display", side_effect=display_html),
            patch(
                "louieai.notebook.streaming.clear_output",
                side_effect=lambda **kwargs: rendered.clear(),
            ),
            patch(
                "httpx.Client",
                side_effect=lambda **kwargs: _REAL_HTTPX_CLIENT(
                    transport=transport, **kwargs
                ),
            ),
        ):
            before_call = time.time()
            if upload_kind == "dataframe":
                cursor("analyze", pd.DataFrame({"value": [1]}), format="csv")
            elif upload_kind == "image":
                cursor("describe", b"\x89PNG\r\n\x1a\n")
            else:
                upload_file = io.BytesIO(b"file")
                upload_file.name = "sample.txt"
                cursor("summarize", upload_file)
    finally:
        client._client.close()

    assert len(request_times) == (2 if retry else 1)
    assert len(displays) == 1
    assert before_call <= displays[0].start_time <= request_times[0]
    assert rendered
    elapsed_match = re.search(r"Time: ([0-9.]+)s", rendered[-1])
    assert elapsed_match is not None
    assert float(elapsed_match.group(1)) >= delay * (2 if retry else 1)


@pytest.mark.parametrize("upload_kind", ["dataframe", "image", "binary"])
def test_private_display_hook_does_not_change_upload_request(upload_kind):
    mock_client = Mock()
    mock_client._get_headers.return_value = {"Authorization": "Bearer test"}
    mock_client._timeout = 60
    mock_client._streaming_timeout = 30
    mock_client.server_url = "https://api.example.test"
    mock_client._parse_jsonl_response.return_value = {
        "dthread_id": "thread-1",
        "elements": [],
    }
    mock_client._effective_org.return_value = None
    mock_client.auth_manager.handle_auth_error.return_value = False
    upload_client = UploadClient(mock_client)
    parser_line = '{"type":"StreamingApiMessageStart","dthread_id":"thread-1"}'
    transports = [_mock_transport([parser_line]), _mock_transport([parser_line])]
    request_clients = []
    constructor_calls = []
    hook_display = RecordingDisplay()

    def transport_factory(*args, **kwargs):
        constructor_calls.append((args, kwargs.copy()))
        request_client = transports.pop(0)
        request_clients.append(request_client)
        return request_client

    def send():
        if upload_kind == "dataframe":
            return upload_client.upload_dataframe(
                "analyze",
                pd.DataFrame({"value": [1]}),
                format="csv",
            )
        if upload_kind == "image":
            return upload_client.upload_image("describe", b"\x89PNG\r\n\x1a\n")
        return upload_client.upload_binary(
            "summarize",
            io.BytesIO(b"file"),
            filename="sample.txt",
        )

    with (
        patch("httpx.Client", side_effect=transport_factory),
        patch("louieai.notebook.streaming.StreamingDisplay") as display_constructor,
    ):
        send()
        display_constructor.assert_not_called()
        with _display_context(lambda: hook_display):
            send()

    stream_calls = [
        request_client.stream.call_args for request_client in request_clients
    ]
    requests = [stream_call.kwargs for stream_call in stream_calls]
    assert len(requests) == 2
    assert stream_calls[0] == stream_calls[1]
    assert stream_calls[0].args == (
        "POST",
        "https://api.example.test/api/chat_upload/",
    )
    assert constructor_calls[0] == constructor_calls[1]
    assert hook_display.finalize_count == 1
    expected_common = {
        "agent": "UploadPassthroughAgent",
        "ignore_traces": "true",
        "include_reasoning": "false",
        "share_mode": "Private",
    }
    if upload_kind == "dataframe":
        expected_data = {
            "query": "analyze",
            **expected_common,
            "parsing_options": (
                '[{"type": "CSVParsingOptions", "header": "infer", "sep": ","}]'
            ),
        }
        expected_file = (
            "data.csv",
            b"value\n1\n",
            "text/csv",
        )
    elif upload_kind == "image":
        expected_data = {"query": "describe", **expected_common}
        expected_file = ("image.png", b"\x89PNG\r\n\x1a\n", "image/png")
    else:
        expected_data = {"query": "summarize", **expected_common}
        expected_file = ("sample.txt", b"file", "text/plain")
    for request in requests:
        assert request["data"] == expected_data
        assert request["files"] == [("files", expected_file)]
        assert request["headers"] == {"Authorization": "Bearer test"}
    mock_client._parse_jsonl_response.assert_has_calls(
        [call(f"{parser_line}\n"), call(f"{parser_line}\n")]
    )


def test_stream_error_is_displayed_and_propagated():
    mock_client = Mock()
    mock_client._get_headers.return_value = {}
    mock_client._timeout = 60
    mock_client._streaming_timeout = 30
    mock_client.server_url = "https://api.example.test"
    mock_client.auth_manager.handle_auth_error.return_value = False
    upload_client = UploadClient(mock_client)
    display = RecordingDisplay()

    def broken_lines():
        yield '{"type":"StreamingApiMessageStart"}'
        raise RuntimeError("upload stream failed")

    transport = _mock_transport([])
    transport.stream.return_value.__enter__.return_value.iter_lines.return_value = (
        broken_lines()
    )
    with (
        _display_context(lambda: display),
        patch("httpx.Client", return_value=transport),
        pytest.raises(RuntimeError, match="upload stream failed"),
    ):
        upload_client.upload_binary(
            "summarize",
            io.BytesIO(b"file"),
            filename="sample.txt",
        )

    assert display.finalize_count == 1
    assert display.elements_by_id["error"]["message"] == "upload stream failed"


def test_failed_auth_refresh_displays_error_and_propagates():
    mock_client = Mock()
    mock_client._get_headers.return_value = {}
    mock_client._timeout = 60
    mock_client._streaming_timeout = 30
    mock_client.server_url = "https://api.example.test"
    mock_client.auth_manager.handle_auth_error.return_value = False
    upload_client = UploadClient(mock_client)
    display = RecordingDisplay()
    response = Mock(status_code=401)
    response.json.return_value = {"detail": "JWT expired"}
    auth_error = httpx.HTTPStatusError("401", request=Mock(), response=response)

    with (
        _display_context(lambda: display),
        patch("httpx.Client", return_value=_mock_transport([])),
        patch("louieai._upload.raise_for_status", side_effect=auth_error),
        pytest.raises(httpx.HTTPStatusError),
    ):
        upload_client.upload_binary("summarize", io.BytesIO(b"file"))

    assert display.finalize_count == 1
    assert display.elements_by_id["error"]["type"] == "ExceptionElement"


def test_http_upload_error_is_displayed_and_propagated():
    mock_client = Mock()
    mock_client._get_headers.return_value = {}
    mock_client._timeout = 60
    mock_client._streaming_timeout = 30
    mock_client.server_url = "https://api.example.test"
    mock_client.auth_manager.handle_auth_error.return_value = False
    upload_client = UploadClient(mock_client)
    display = RecordingDisplay()
    response = Mock(status_code=400)
    response.json.return_value = {"detail": "invalid upload"}
    error = httpx.HTTPStatusError(
        "400\nServer detail: invalid upload", request=Mock(), response=response
    )

    with (
        _display_context(lambda: display),
        patch("httpx.Client", return_value=_mock_transport([])),
        patch("louieai._upload.raise_for_status", side_effect=error),
        pytest.raises(httpx.HTTPStatusError),
    ):
        upload_client.upload_binary("summarize", io.BytesIO(b"file"))

    assert display.finalize_count == 1
    assert "invalid upload" in display.elements_by_id["error"]["message"]


def test_upload_timeout_is_displayed_and_propagated():
    mock_client = Mock()
    mock_client._get_headers.return_value = {}
    mock_client._timeout = 60
    mock_client._streaming_timeout = 30
    mock_client.server_url = "https://api.example.test"
    mock_client.auth_manager.handle_auth_error.return_value = False
    upload_client = UploadClient(mock_client)
    display = RecordingDisplay()
    transport = _mock_transport([])
    transport.stream.return_value.__enter__.return_value.iter_lines.side_effect = (
        httpx.ReadTimeout("upload timed out")
    )

    with (
        _display_context(lambda: display),
        patch("httpx.Client", return_value=transport),
        pytest.raises(httpx.ReadTimeout, match="upload timed out"),
    ):
        upload_client.upload_binary("summarize", io.BytesIO(b"file"))

    assert display.finalize_count == 1
    assert display.elements_by_id["error"]["message"] == "upload timed out"


@pytest.mark.parametrize("upload_kind", ["dataframe", "image", "binary"])
@pytest.mark.parametrize(
    "error_type",
    [
        httpx.ConnectError,
        httpx.ConnectTimeout,
        httpx.WriteTimeout,
        httpx.PoolTimeout,
        httpx.ReadTimeout,
    ],
)
def test_preheader_transport_errors_are_displayed_once_and_propagated(
    upload_kind, error_type
):
    mock_client = Mock()
    mock_client._get_headers.return_value = {}
    mock_client._timeout = 60
    mock_client._streaming_timeout = 30
    mock_client.server_url = "https://api.example.test"
    mock_client.auth_manager.handle_auth_error.return_value = False
    mock_client._effective_org.return_value = None
    upload_client = UploadClient(mock_client)
    transport_error = error_type("connection failed")
    transport = _mock_transport([])
    transport.stream.side_effect = transport_error
    display = RecordingDisplay()

    def upload():
        if upload_kind == "dataframe":
            return upload_client.upload_dataframe(
                "analyze", pd.DataFrame({"value": [1]})
            )
        if upload_kind == "image":
            return upload_client.upload_image("describe", b"\x89PNG\r\n\x1a\n")
        return upload_client.upload_binary(
            "summarize", io.BytesIO(b"file"), filename="sample.txt"
        )

    with (
        _display_context(lambda: display),
        patch("httpx.Client", return_value=transport),
        pytest.raises(error_type, match="connection failed"),
    ):
        upload()

    assert display.finalize_count == 1
    assert display.finalized_elements["error"]["message"] == "connection failed"


def test_terminal_failure_reason_is_escaped_in_live_upload_card():
    from louieai.notebook.streaming import StreamingDisplay

    mock_client = Mock()
    mock_client._get_headers.return_value = {}
    mock_client._timeout = 60
    mock_client._streaming_timeout = 30
    mock_client.server_url = "https://api.example.test"
    mock_client._parse_jsonl_response.return_value = {
        "dthread_id": "thread-1",
        "elements": [],
        "stream_messages": [
            {
                "type": "StreamingApiMessageTerminal",
                "success": False,
                "error": "<script>alert(1)</script>",
            }
        ],
    }
    mock_client._effective_org.return_value = None
    upload_client = UploadClient(mock_client)
    transport = _mock_transport(
        [
            '{"type":"StreamingApiMessageTerminal","success":false,'
            '"error":"<script>alert(1)</script>"}'
        ]
    )
    rendered = []
    display = StreamingDisplay(client=mock_client)
    with (
        _display_context(lambda: display),
        patch("httpx.Client", return_value=transport),
        patch("louieai.notebook.streaming.HAS_IPYTHON", True),
        patch("louieai.notebook.streaming.HTML", side_effect=lambda value: value),
        patch("louieai.notebook.streaming.display", side_effect=rendered.append),
        patch("louieai.notebook.streaming.clear_output"),
    ):
        upload_client.upload_binary("summarize", io.BytesIO(b"file"))

    assert len(rendered) == 2  # one live update and one finalization of the same card
    assert "<b>Status:</b> failed" in rendered[-1]
    assert "<b>Error:</b> &lt;script&gt;alert(1)&lt;/script&gt;" in rendered[-1]
    assert "<script>" not in rendered[-1]


def test_render_failures_do_not_fail_successful_upload_or_break_formatters():
    from louieai.notebook.streaming import StreamingDisplay

    mock_client = Mock()
    mock_client._get_headers.return_value = {}
    mock_client._timeout = 60
    mock_client._streaming_timeout = 30
    mock_client.server_url = "https://api.example.test"
    mock_client._parse_jsonl_response.return_value = {
        "dthread_id": "thread-1",
        "elements": [
            {"id": "table", "type": "DfElement", "metadata": None},
            {"id": "file", "type": "BinaryElement", "url": "/file", "size": None},
        ],
        "stream_messages": [],
    }
    mock_client._effective_org.return_value = None
    upload_client = UploadClient(mock_client)
    transport = _mock_transport([])
    mock_client.upload_binary.side_effect = lambda **kwargs: (
        upload_client.upload_binary(**kwargs)
    )
    cursor = Cursor(client=mock_client)
    binary_file = io.BytesIO(b"file")
    binary_file.name = "report.pdf"
    with (
        patch("httpx.Client", return_value=transport),
        patch.object(StreamingDisplay, "finalize", side_effect=RuntimeError("render")),
        patch("louieai.notebook.cursor.Cursor._in_jupyter", return_value=True),
    ):
        cursor("summarize", binary_file)

    response = cursor._history[-1]
    assert response.thread_id == "thread-1"
    assert len(cursor._history) == 1
    assert response.elements[0]["metadata"] is None
    assert "DataFrame" in StreamingDisplay(client=mock_client)._format_element(
        response.elements[0]
    )
    assert "download" in StreamingDisplay(client=mock_client)._format_element(
        response.elements[1]
    )


def test_error_card_render_failure_preserves_original_exception():
    mock_client = Mock()
    mock_client._get_headers.return_value = {}
    mock_client._timeout = 60
    mock_client._streaming_timeout = 30
    mock_client.server_url = "https://api.example.test"
    mock_client._effective_org.return_value = None
    upload_client = UploadClient(mock_client)
    transport = _mock_transport([])
    original_error = httpx.ConnectError("original connection error")
    transport.stream.side_effect = original_error
    display = RecordingDisplay()
    display.finalize = Mock(side_effect=ValueError("render failure"))

    with (
        _display_context(lambda: display),
        patch("httpx.Client", return_value=transport),
        pytest.raises(httpx.ConnectError, match="original connection error") as raised,
    ):
        upload_client.upload_binary("summarize", io.BytesIO(b"file"))

    assert raised.value is original_error


def _cursor_with_real_upload_client(mock_client, upload_kind="binary"):
    upload_client = UploadClient(mock_client)
    if upload_kind == "dataframe":
        mock_client.upload_dataframe.side_effect = lambda **kwargs: (
            upload_client.upload_dataframe(**kwargs)
        )
        upload_input = pd.DataFrame({"value": [1]})
    elif upload_kind == "image":
        mock_client.upload_image.side_effect = lambda **kwargs: (
            upload_client.upload_image(**kwargs)
        )
        upload_input = b"\x89PNG\r\n\x1a\n"
    else:
        mock_client.upload_binary.side_effect = lambda **kwargs: (
            upload_client.upload_binary(**kwargs)
        )
        upload_input = io.BytesIO(b"file")
        upload_input.name = "sample.txt"
    cursor = Cursor(client=mock_client)
    return cursor, upload_input


@pytest.mark.parametrize("upload_kind", ["dataframe", "image", "binary"])
def test_cursor_upload_leaves_one_final_live_card(upload_kind):
    """A successful cursor upload leaves its hydrated live card as cell output."""
    from louieai.notebook import streaming

    mock_client = Mock()
    mock_client._get_headers.return_value = {}
    mock_client._timeout = 60
    mock_client._streaming_timeout = 30
    mock_client.server_url = "https://api.example.test"
    mock_client._effective_org.return_value = None
    mock_client._parse_jsonl_response.side_effect = lambda text: (
        LouieClient._parse_stream_objects(LouieClient._decode_json_objects(text))
    )
    mock_client._fetch_dataframe_arrow.return_value = pd.DataFrame(
        {"hydrated_column": [42]}
    )
    cursor, upload_input = _cursor_with_real_upload_client(mock_client, upload_kind)
    lines = [
        '{"type":"StreamingApiMessageStart","dthread_id":"thread-final"}',
        '{"type":"StreamingApiMessageOutputUpdate","position":0,'
        '"payload":{"id":"answer","type":"TextElement",'
        '"text":"first answer"}}',
        '{"type":"StreamingApiMessageOutputUpdate","position":0,'
        '"payload":{"id":"answer","type":"TextElement",'
        '"text":"final answer"}}',
        '{"type":"StreamingApiMessageOutputUpdate","position":1,'
        '"payload":{"id":"table-1","type":"DfElement",'
        '"metadata":{"shape":[1,1]}}}',
        '{"type":"StreamingApiMessageOutputUpdate","position":2,'
        '"payload":{"type":"TextElement",'
        '"text":"position fallback"}}',
        '{"type":"StreamingApiMessageOutputUpdate","position":3,'
        '"payload":{"type":"TextElement",'
        '"text":"second position fallback"}}',
        '{"type":"StreamingApiMessageOutputUpdate","position":4,'
        '"payload":{"id":null,"type":"TextElement",'
        '"text":"null id fallback"}}',
    ]
    transport = _mock_transport(lines)
    visible = []
    displays = []

    class CountingDisplay(streaming.StreamingDisplay):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.finalize_count = 0
            displays.append(self)

        def finalize(self):
            self.finalize_count += 1
            super().finalize()

    def clear_visible(**kwargs):
        visible.clear()

    with (
        patch("httpx.Client", return_value=transport),
        patch("louieai.notebook.cursor.Cursor._in_jupyter", return_value=True),
        patch("louieai.notebook.streaming.StreamingDisplay", CountingDisplay),
        patch("louieai.notebook.streaming.HAS_IPYTHON", True),
        patch("louieai.notebook.streaming.HTML", side_effect=lambda value: value),
        patch("louieai.notebook.streaming.display", side_effect=visible.append),
        patch("louieai.notebook.streaming.clear_output", side_effect=clear_visible),
        patch.object(cursor, "_display", wraps=cursor._display) as fallback_display,
    ):
        if upload_kind == "dataframe":
            cursor("analyze", upload_input, format="csv")
        else:
            cursor("analyze", upload_input)

    assert len(cursor._history) == 1
    response = cursor._history[0]
    assert response.thread_id == "thread-final"
    assert response.elements[0]["text"] == "final answer"
    assert response.elements[1]["table"]["hydrated_column"].tolist() == [42]
    assert len(displays) == 1
    assert displays[0].finalize_count == 1
    fallback_display.assert_not_called()
    assert len(visible) == 1
    assert "thread-final" in visible[0]
    assert "final answer" in visible[0]
    assert "hydrated_column" in visible[0]
    assert "position fallback" in visible[0]
    assert "second position fallback" in visible[0]
    assert "null id fallback" in visible[0]
    assert {"position:2", "position:3", "position:4"} <= displays[
        0
    ].elements_by_id.keys()


def test_cursor_binary_upload_renders_inline_file_summary():
    """Inline server files render as a neutral summary in the final upload card."""
    mock_client = Mock()
    mock_client._get_headers.return_value = {}
    mock_client._timeout = 60
    mock_client._streaming_timeout = 30
    mock_client.server_url = "https://api.example.test"
    mock_client._effective_org.return_value = None
    mock_client._parse_jsonl_response.side_effect = lambda text: (
        LouieClient._parse_stream_objects(LouieClient._decode_json_objects(text))
    )
    cursor, upload_input = _cursor_with_real_upload_client(mock_client, "binary")
    transport = _mock_transport(
        [
            '{"type":"StreamingApiMessageStart","dthread_id":"thread-inline"}',
            '{"type":"StreamingApiMessageOutputUpdate","position":0,'
            '"payload":{"id":"file-1","type":"BinaryElement",'
            '"url":null,"data":"aW5saW5lIGZpbGU=",'
            '"content_type":"application/pdf","filename":"document.pdf",'
            '"size":193}}',
        ]
    )
    visible = []

    def clear_visible(**kwargs):
        visible.clear()

    with (
        patch("httpx.Client", return_value=transport),
        patch("louieai.notebook.cursor.Cursor._in_jupyter", return_value=True),
        patch("louieai.notebook.streaming.HAS_IPYTHON", True),
        patch("louieai.notebook.streaming.HTML", side_effect=lambda value: value),
        patch("louieai.notebook.streaming.display", side_effect=visible.append),
        patch("louieai.notebook.streaming.clear_output", side_effect=clear_visible),
    ):
        cursor("summarize", upload_input)

    assert len(cursor._history) == 1
    assert cursor._history[0].thread_id == "thread-inline"
    assert len(visible) == 1
    assert "📎 document.pdf" in visible[0]
    assert "application/pdf, 193 B" in visible[0]
    assert "File unavailable" not in visible[0]
    assert "data:" not in visible[0]


@pytest.mark.parametrize("upload_kind", ["dataframe", "image", "binary"])
@pytest.mark.parametrize("failure_point", ["update-render", "finalize-render"])
def test_live_render_failure_returns_response_and_uses_cursor_fallback(
    upload_kind, failure_point
):
    """Disabled live cards fall back for every upload kind and render phase."""
    from louieai.notebook.streaming import StreamingDisplay

    mock_client = Mock()
    mock_client._get_headers.return_value = {}
    mock_client._timeout = 60
    mock_client._streaming_timeout = 30
    mock_client.server_url = "https://api.example.test"
    mock_client._effective_org.return_value = None
    mock_client._parse_jsonl_response.side_effect = lambda text: (
        LouieClient._parse_stream_objects(LouieClient._decode_json_objects(text))
    )
    cursor, upload_input = _cursor_with_real_upload_client(mock_client, upload_kind)
    line = (
        '{"type":"StreamingApiMessageOutputUpdate","dthread_id":"thread-1",'
        '"position":0,"payload":{"id":"answer","type":"TextElement",'
        '"text":"final answer"}}'
    )
    second_line = (
        '{"type":"StreamingApiMessageOutputUpdate","dthread_id":"thread-1",'
        '"position":1,"payload":{"id":"answer-2","type":"TextElement",'
        '"text":"second answer"}}'
    )
    response_lines = [line]
    if failure_point == "update-render":
        response_lines.append(second_line)
    transport = _mock_transport(response_lines)
    rendered = ["prior output"]
    render_count = 0

    def render_html():
        nonlocal render_count
        render_count += 1
        if failure_point == "update-render" or render_count == 2:
            raise RuntimeError("render")
        return "<div>stale live card</div>"

    def clear_visible(**kwargs):
        rendered.clear()

    display = Mock(side_effect=lambda value, **kwargs: rendered.append(str(value)))

    with (
        patch("httpx.Client", return_value=transport),
        patch("louieai.notebook.cursor.Cursor._in_jupyter", return_value=True),
        patch("louieai.notebook.streaming.HAS_IPYTHON", True),
        patch("louieai.notebook.streaming.HTML", side_effect=lambda value: value),
        patch("IPython.display.HTML", side_effect=lambda value: value),
        patch("louieai.notebook.streaming.display", side_effect=display),
        patch("louieai.notebook.streaming.clear_output", side_effect=clear_visible),
        patch("IPython.display.display", side_effect=display),
        patch("IPython.display.clear_output", side_effect=clear_visible),
        patch.object(StreamingDisplay, "_render_html", side_effect=render_html),
        patch.object(cursor, "_display", wraps=cursor._display) as fallback_display,
    ):
        cursor("summarize", upload_input)

    response = cursor._history[-1]
    assert len(cursor._history) == 1
    assert response.thread_id == "thread-1"
    expected_elements = [
        {"id": "answer", "type": "TextElement", "text": "final answer"}
    ]
    if failure_point == "update-render":
        expected_elements.append(
            {"id": "answer-2", "type": "TextElement", "text": "second answer"}
        )
    assert response.elements == expected_elements
    mock_client._parse_jsonl_response.assert_called_once_with(
        "".join(f"{response_line}\n" for response_line in response_lines)
    )
    fallback_display.assert_called_once_with(response)
    assert display.call_count == (1 if failure_point == "update-render" else 2)
    assert "final answer" in rendered[-1]
    if failure_point == "update-render":
        assert "second answer" in rendered[-1]
    assert "stale live card" not in rendered[-1]
    if failure_point == "update-render":
        assert rendered == ["prior output", rendered[-1]]
    else:
        assert len(rendered) == 1
        assert "prior output" not in rendered[0]


def test_midstream_error_keeps_partial_text_and_thread_in_one_live_card():
    """A transport error is added to the already visible partial response card."""
    from louieai.notebook import streaming

    mock_client = Mock()
    mock_client._get_headers.return_value = {}
    mock_client._timeout = 60
    mock_client._streaming_timeout = 30
    mock_client.server_url = "https://api.example.test"
    mock_client._effective_org.return_value = None
    cursor, upload_input = _cursor_with_real_upload_client(mock_client)
    transport_error = httpx.RemoteProtocolError("stream interrupted")

    def stream_lines():
        yield '{"type":"StreamingApiMessageStart","dthread_id":"thread-mid"}'
        yield (
            '{"type":"StreamingApiMessageOutputUpdate","position":0,'
            '"payload":{"id":"partial","type":"TextElement",'
            '"text":"partial answer"}}'
        )
        raise transport_error

    transport = _mock_transport(stream_lines())
    visible = []
    constructed = []
    real_display = streaming.StreamingDisplay

    class CountingDisplay(real_display):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            constructed.append(self)

        def finalize(self):
            self.finalize_count = getattr(self, "finalize_count", 0) + 1
            super().finalize()

    def clear_visible(**kwargs):
        visible.clear()

    with (
        patch("httpx.Client", return_value=transport),
        patch("louieai.notebook.cursor.Cursor._in_jupyter", return_value=True),
        patch("louieai.notebook.streaming.StreamingDisplay", CountingDisplay),
        patch("louieai.notebook.streaming.HAS_IPYTHON", True),
        patch("louieai.notebook.streaming.HTML", side_effect=lambda value: value),
        patch("louieai.notebook.streaming.display", side_effect=visible.append),
        patch("louieai.notebook.streaming.clear_output", side_effect=clear_visible),
        pytest.raises(httpx.RemoteProtocolError, match="stream interrupted") as raised,
    ):
        cursor("summarize", upload_input)

    assert len(constructed) == 1
    assert constructed[0].thread_id == "thread-mid"
    assert constructed[0].finalize_count == 1
    assert raised.value is transport_error
    assert not cursor._history
    assert visible
    assert "thread-mid" in visible[-1]
    assert "partial answer" in visible[-1]
    assert "stream interrupted" in visible[-1]


def test_cursor_upload_transport_error_renders_one_card():
    mock_client = Mock()
    mock_client._get_headers.return_value = {}
    mock_client._timeout = 60
    mock_client._streaming_timeout = 30
    mock_client.server_url = "https://api.example.test"
    mock_client._effective_org.return_value = None
    cursor, binary_file = _cursor_with_real_upload_client(mock_client)
    transport = _mock_transport([])
    transport.stream.side_effect = httpx.ConnectError("connection failed")
    rendered = []

    with (
        patch("httpx.Client", return_value=transport),
        patch("louieai.notebook.cursor.Cursor._in_jupyter", return_value=True),
        patch("louieai.notebook.streaming.HAS_IPYTHON", True),
        patch("louieai.notebook.streaming.HTML", side_effect=lambda value: value),
        patch("louieai.notebook.streaming.display", side_effect=rendered.append),
        patch("louieai.notebook.streaming.clear_output"),
        pytest.raises(httpx.ConnectError, match="connection failed"),
    ):
        cursor("summarize", binary_file)

    assert not cursor._history
    assert len(rendered) == 1
    assert "connection failed" in rendered[0]
    assert "ExceptionElement" not in rendered[0]
