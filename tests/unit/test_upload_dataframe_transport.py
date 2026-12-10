"""Tests for DataFrame uploads through the shared upload transport.

Refactor guards pass before and after the change; the retry case covers the
serialization change.
"""

from __future__ import annotations

import json
from email import policy
from email.parser import BytesParser
from enum import Enum, auto
from unittest.mock import Mock, call, patch

import httpx
import pandas as pd
import pytest

from louieai._client import LouieClient
from louieai._table_ai import TableAIOverrides
from louieai._upload import UploadClient

_RealClient = httpx.Client
_URL = "https://louie.example.com"
_DF = pd.DataFrame({"value": [1, 2]})


class _ThreadIdState(Enum):
    MISSING = auto()
    NULL = auto()


def _mock_httpx_client(transport: httpx.MockTransport):
    def factory(*args, **kwargs):
        kwargs.pop("transport", None)
        return _RealClient(*args, transport=transport, **kwargs)

    return factory


def _multipart(request: httpx.Request) -> tuple[dict[str, str], tuple[str, str, bytes]]:
    message = BytesParser(policy=policy.default).parsebytes(
        b"Content-Type: "
        + request.headers["content-type"].encode("ascii")
        + b"\r\nMIME-Version: 1.0\r\n\r\n"
        + request.content
    )
    fields: dict[str, str] = {}
    file_part: tuple[str, str, bytes] | None = None
    for part in message.iter_parts():
        field_name = part.get_param("name", header="content-disposition")
        payload = part.get_payload(decode=True) or b""
        filename = part.get_filename()
        if filename is not None:
            file_part = (filename, part.get_content_type(), payload)
        elif field_name is not None:
            fields[field_name] = payload.decode()
    assert file_part is not None
    return fields, file_part


def _stream_response(thread_id: str | _ThreadIdState, elements: list[dict]) -> str:
    messages = []
    if thread_id is _ThreadIdState.NULL:
        messages.append({"type": "StreamingApiMessageStart", "dthread_id": None})
    elif isinstance(thread_id, str):
        messages.append({"type": "StreamingApiMessageStart", "dthread_id": thread_id})
    messages.extend(
        {"type": "StreamingApiMessageOutputUpdate", "payload": element}
        for element in elements
    )
    return "\n".join(json.dumps(message) for message in messages) + "\n"


def _run_upload(upload_client: UploadClient, handler, **kwargs):
    transport = httpx.MockTransport(handler)
    with patch("louieai._upload.httpx.Client", _mock_httpx_client(transport)):
        return upload_client.upload_dataframe("Summarize this", _DF, **kwargs)


def test_dataframe_wire_fields_and_thread_options() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text='{"dthread_id":"thread-1"}\n')

    client = LouieClient(server_url=_URL, token="test-token")
    upload_client = UploadClient(client)
    session_trace_id = "0123456789abcdef0123456789abcdef"
    explicit_options = {"delimiter": ";", "header": False}
    overrides = TableAIOverrides(semantic_mode="map", options={"max_rows": 7})

    _run_upload(
        upload_client,
        handler,
        format="csv",
        thread_id="existing-thread",
        agent="TableAIAgent",
        name="ignored name",
        folder="ignored folder",
        traces=False,
        include_reasoning=True,
        share_mode="Organization",
        parsing_options=explicit_options,
        table_ai_overrides=overrides,
        table_ai_ask_model="legacy-model",
        skills=["skill-a", "skill-b"],
        session_trace_id=session_trace_id,
    )
    _run_upload(
        upload_client,
        handler,
        format="csv",
        name="New thread",
        folder="reports",
        traces=True,
        include_reasoning=False,
        parsing_options={},
    )

    existing_fields, existing_file = _multipart(requests[0])
    assert existing_fields == {
        "query": "Summarize this",
        "agent": "TableAIAgent",
        "ignore_traces": "true",
        "include_reasoning": "true",
        "share_mode": "Organization",
        "dthread_id": "existing-thread",
        "parsing_options": json.dumps([explicit_options]),
        "table_ai_semantic_mode": "map",
        "table_ai_options": json.dumps({"max_rows": 7}),
        "table_ai_ask_model": "legacy-model",
        "skills": json.dumps(["skill-a", "skill-b"]),
    }
    csv_bytes, csv_name, csv_type = upload_client._serialize_dataframe(_DF, "csv")
    assert existing_file == (csv_name, csv_type, csv_bytes)
    assert requests[0].headers["traceparent"].startswith(f"00-{session_trace_id}-")

    new_fields, new_file = _multipart(requests[1])
    assert new_fields == {
        "query": "Summarize this",
        "agent": "UploadPassthroughAgent",
        "ignore_traces": "false",
        "include_reasoning": "false",
        "share_mode": "Private",
        "name": "New thread",
        "folder": "reports",
        "parsing_options": json.dumps(
            [{"type": "CSVParsingOptions", "header": "infer", "sep": ","}]
        ),
    }
    assert new_file == (csv_name, csv_type, csv_bytes)
    client._client.close()


def test_dataframe_extra_fields_follow_common_fields_without_collisions() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text='{"dthread_id":"thread-1"}\n')

    client = LouieClient(server_url=_URL, token="test-token")
    upload_client = UploadClient(client)
    overrides = TableAIOverrides(semantic_mode="map", options={"max_rows": 7})
    _run_upload(
        upload_client,
        handler,
        format="csv",
        traces=True,
        include_reasoning=True,
        parsing_options={"delimiter": ";"},
        table_ai_overrides=overrides,
    )

    fields, _ = _multipart(requests[0])
    assert fields == {
        "query": "Summarize this",
        "agent": "UploadPassthroughAgent",
        "ignore_traces": "false",
        "include_reasoning": "true",
        "share_mode": "Private",
        "parsing_options": json.dumps([{"delimiter": ";"}]),
        "table_ai_semantic_mode": "map",
        "table_ai_options": json.dumps({"max_rows": 7}),
    }
    assert list(fields) == [
        "query",
        "agent",
        "ignore_traces",
        "include_reasoning",
        "share_mode",
        "parsing_options",
        "table_ai_semantic_mode",
        "table_ai_options",
    ]
    assert fields["ignore_traces"] == "false"
    assert fields["include_reasoning"] == "true"
    assert fields["parsing_options"] == json.dumps([{"delimiter": ";"}])
    assert fields["table_ai_semantic_mode"] == "map"
    assert fields["table_ai_options"] == json.dumps({"max_rows": 7})
    client._client.close()


@pytest.mark.parametrize(
    ("format", "expected"),
    [
        ("csv", {"type": "CSVParsingOptions", "header": "infer", "sep": ","}),
        ("json", {"type": "JSONParsingOptions", "lines": True, "orient": "records"}),
        ("jsonl", {"type": "JSONParsingOptions", "lines": True, "orient": "records"}),
        ("parquet", {"type": "ParquetParsingOptions", "use_pandas_metadata": True}),
        ("arrow", {"type": "ArrowParsingOptions", "use_threads": True}),
    ],
)
def test_default_parsing_options_reach_wire(format: str, expected: dict) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text='{"dthread_id":"thread-1"}\n')

    client = LouieClient(server_url=_URL, token="test-token")
    upload_client = UploadClient(client)
    _run_upload(upload_client, handler, format=format)
    fields, file_part = _multipart(requests[0])
    assert json.loads(fields["parsing_options"]) == [expected]
    file_bytes, filename, content_type = upload_client._serialize_dataframe(_DF, format)
    assert file_part == (filename, content_type, file_bytes)
    client._client.close()


def test_real_client_dataframe_attach_hydrates_and_handles_empty_shape(
    monkeypatch,
) -> None:
    elements = [
        {"type": "DataFrame", "df_id": "df-1"},
        {
            "type": "DataFrame",
            "df_id": "df-empty",
            "metadata": {"shape": [0, 2]},
        },
    ]
    client = LouieClient(server_url=_URL, token="test-token")
    fetched = pd.DataFrame({"loaded": [1]})
    fetch = Mock(return_value=fetched)
    monkeypatch.setattr(client, "_fetch_dataframe_arrow", fetch)
    upload_client = UploadClient(client)
    response = _run_upload(
        upload_client,
        lambda request: httpx.Response(
            200, text=_stream_response("thread-1", elements)
        ),
    )
    assert response.elements[0]["table"] is fetched
    assert isinstance(response.elements[1]["table"], pd.DataFrame)
    assert response.elements[1]["table"].empty
    fetch.assert_called_once_with("thread-1", "df-1")
    client._client.close()


def test_real_client_dataframe_hydrates_legacy_element_once(monkeypatch) -> None:
    client = LouieClient(server_url=_URL, token="test-token")
    fetched = pd.DataFrame({"loaded": [3]})
    fetch = Mock(return_value=fetched)
    monkeypatch.setattr(client, "_fetch_dataframe_arrow", fetch)
    upload_client = UploadClient(client)
    response = _run_upload(
        upload_client,
        lambda request: httpx.Response(
            200,
            text=_stream_response("thread-1", [{"type": "DfElement", "id": "block-1"}]),
        ),
    )
    assert response.elements[0]["table"] is fetched
    assert fetch.call_args_list == [call("thread-1", "block-1")]
    client._client.close()


def test_mock_client_dataframe_fallback_hydrates_df_element() -> None:
    payload = {
        "dthread_id": "thread-1",
        "elements": [{"type": "DfElement", "id": "block-1"}],
    }
    client = Mock(spec=LouieClient)
    client.server_url = _URL
    client._timeout = 10
    client._streaming_timeout = 10
    client._get_headers.return_value = {"Authorization": "Bearer test-token"}
    client._parse_jsonl_response.return_value = payload
    client._effective_org.return_value = None
    attach = Mock()
    fetch = Mock(return_value=pd.DataFrame({"loaded": [2]}))
    client._attach_dataframes = attach
    client._fetch_dataframe_arrow = fetch
    upload_client = UploadClient(client)
    response = _run_upload(upload_client, lambda request: httpx.Response(200))
    attach.assert_called_once_with("thread-1", response.elements)
    fetch.assert_called_once_with("thread-1", "block-1")
    assert response.elements[0]["table"].iloc[0, 0] == 2


def test_mock_client_dataframe_without_thread_skips_hydration() -> None:
    client = Mock(spec=LouieClient)
    client.server_url = _URL
    client._timeout = 10
    client._streaming_timeout = 10
    client._get_headers.return_value = {"Authorization": "Bearer test-token"}
    client._parse_jsonl_response.return_value = {
        "elements": [{"type": "DfElement", "id": "block-1"}]
    }
    client._effective_org.return_value = None
    attach = Mock()
    fetch = Mock()
    client._attach_dataframes = attach
    client._fetch_dataframe_arrow = fetch
    upload_client = UploadClient(client)
    response = _run_upload(upload_client, lambda request: httpx.Response(200))

    assert response.thread_id == ""
    attach.assert_not_called()
    fetch.assert_not_called()


@pytest.mark.parametrize("method", ["upload_image", "upload_binary"])
def test_image_and_binary_keep_inline_hydration_and_null_thread_id(
    monkeypatch, method
) -> None:
    client = LouieClient(server_url=_URL, token="test-token")
    upload_client = UploadClient(client)
    upload = getattr(upload_client, method)

    def run(thread_id: str | _ThreadIdState, element: dict):
        fetch = Mock(return_value=pd.DataFrame({"loaded": [1]}))
        monkeypatch.setattr(client, "_fetch_dataframe_arrow", fetch)
        transport = httpx.MockTransport(
            lambda request: httpx.Response(
                200, text=_stream_response(thread_id, [element])
            )
        )
        with patch("louieai._upload.httpx.Client", _mock_httpx_client(transport)):
            source = b"\x89PNG\r\n\x1a\n" if method == "upload_image" else b"%PDF-1.7\n"
            response = upload("Describe this", source)
        return response, fetch

    dataframe, fetch = run("thread-1", {"type": "DataFrame", "df_id": "df-1"})
    assert dataframe.thread_id == "thread-1"
    assert "table" not in dataframe.elements[0]
    fetch.assert_not_called()

    inline, fetch = run("thread-1", {"type": "DfElement", "id": "block-1"})
    assert inline.thread_id == "thread-1"
    assert inline.elements[0]["table"].iloc[0, 0] == 1
    assert fetch.call_args_list == [call("thread-1", "block-1")]

    null_thread, fetch = run(
        _ThreadIdState.NULL, {"type": "DfElement", "id": "block-1"}
    )
    assert null_thread.thread_id is None
    fetch.assert_not_called()
    assert "table" not in null_thread.elements[0]
    client._client.close()


@pytest.mark.parametrize(
    "thread_id",
    [_ThreadIdState.MISSING, _ThreadIdState.NULL],
    ids=["missing", "null"],
)
def test_missing_thread_id_is_empty_and_skips_fetch(monkeypatch, thread_id) -> None:
    client = LouieClient(server_url=_URL, token="test-token")
    fetch = Mock()
    monkeypatch.setattr(client, "_fetch_dataframe_arrow", fetch)
    upload_client = UploadClient(client)
    response = _run_upload(
        upload_client,
        lambda request: httpx.Response(
            200,
            text=_stream_response(thread_id, [{"type": "DataFrame", "df_id": "df-1"}]),
        ),
    )
    assert response.thread_id == ""
    fetch.assert_not_called()
    client._client.close()


@pytest.mark.parametrize(
    ("kwargs", "error_type", "message"),
    [
        (
            {"unexpected_option": True},
            TypeError,
            "upload_dataframe() got unexpected keyword argument(s): unexpected_option",
        ),
        (
            {"format": "invalid"},
            ValueError,
            "Unsupported format: invalid. Use 'parquet', 'csv', 'json', 'jsonl', "
            "or 'arrow'",
        ),
    ],
    ids=["unexpected-keyword", "unsupported-format"],
)
def test_dataframe_validation_errors_make_no_request(
    kwargs, error_type, message
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200)

    client = LouieClient(server_url=_URL, token="test-token")
    upload_client = UploadClient(client)
    with pytest.raises(error_type) as exc_info:
        _run_upload(upload_client, handler, **kwargs)
    assert str(exc_info.value) == message
    assert requests == []
    client._client.close()


def test_expired_auth_retry_serializes_dataframe_once(monkeypatch) -> None:
    """Before #61, an expired-token retry serialized the DataFrame again."""
    requests: list[httpx.Request] = []
    current_token = {"value": "old-token"}

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(401, json={"detail": "JWT token expired"})
        return httpx.Response(200, text='{"dthread_id":"thread-1"}\n')

    graphistry_client = Mock()
    graphistry_client.api_token = Mock(side_effect=lambda: current_token["value"])
    graphistry_client.refresh = Mock(
        side_effect=lambda: current_token.update(value="new-token")
    )
    client = LouieClient(server_url=_URL, graphistry_client=graphistry_client)
    upload_client = UploadClient(client)
    real_serialize = upload_client._serialize_dataframe
    serialization_count = 0

    def tagged_serialize(df, format):
        nonlocal serialization_count
        serialized = real_serialize(df, format)
        serialization_count += 1
        data, filename, content_type = serialized
        return (
            data + f"-serialization-{serialization_count}".encode(),
            filename,
            content_type,
        )

    serialize = Mock(side_effect=tagged_serialize)
    monkeypatch.setattr(upload_client, "_serialize_dataframe", serialize)
    session_trace_id = "0123456789abcdef0123456789abcdef"
    response = _run_upload(
        upload_client,
        handler,
        format="csv",
        session_trace_id=session_trace_id,
    )

    assert response.thread_id == "thread-1"
    assert len(requests) == 2
    parts = [_multipart(request)[1] for request in requests]
    assert parts[0] == parts[1]
    assert serialize.call_count == 1
    assert [request.headers["authorization"] for request in requests] == [
        "Bearer old-token",
        "Bearer new-token",
    ]
    traceparents = [request.headers["traceparent"] for request in requests]
    assert all(value.startswith(f"00-{session_trace_id}-") for value in traceparents)
    assert traceparents[0] != traceparents[1]
    graphistry_client.refresh.assert_called_once()
    client._client.close()
