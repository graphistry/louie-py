"""Cursor binary routing follows the upload client's signature detector."""

from unittest.mock import Mock, patch

import pytest

from louieai._upload import UploadClient
from louieai.notebook.cursor import Cursor


@pytest.fixture
def cursor() -> Cursor:
    return Cursor(client=Mock())


@pytest.mark.parametrize(
    ("data", "signature"),
    [
        pytest.param(b"%PDF-1.7", ("document", "pdf", "application/pdf"), id="pdf"),
        pytest.param(
            b"PK\x03\x04payload", ("archive", "zip", "application/zip"), id="zip"
        ),
        pytest.param(
            b"PK\x03\x04word/document.xml",
            (
                "document",
                "docx",
                "application/vnd.openxmlformats-officedocument."
                "wordprocessingml.document",
            ),
            id="docx",
        ),
        pytest.param(
            b"PK\x03\x04xl/workbook.xml",
            (
                "spreadsheet",
                "xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ),
            id="xlsx",
        ),
        pytest.param(
            b"PK\x03\x04ppt/presentation.xml",
            (
                "presentation",
                "pptx",
                "application/vnd.openxmlformats-officedocument."
                "presentationml.presentation",
            ),
            id="pptx",
        ),
        pytest.param(
            b'{"data": 1}', ("data", "json", "application/json"), id="json-object"
        ),
        pytest.param(b"[1, 2]", ("data", "json", "application/json"), id="json-array"),
    ],
)
def test_supported_binary_signatures_are_routed(
    cursor: Cursor,
    data: bytes,
    signature: tuple[str, str, str],
) -> None:
    assert UploadClient._sniff_binary(data) == signature
    assert cursor._is_binary_file_input(data) is True


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(b"", id="empty"),
        pytest.param(b"\x89PNG\r\n\x1a\n" + b"\x00" * 8, id="png"),
        pytest.param(b"%PD", id="short-pdf-prefix"),
        pytest.param(b"PK\x03", id="short-zip-prefix"),
        pytest.param(b"PK\x03\x05word/document.xml", id="near-miss-zip"),
        pytest.param(b"<json>{}", id="near-miss-json"),
    ],
)
def test_unrecognized_bytes_are_not_routed(cursor: Cursor, data: bytes) -> None:
    assert UploadClient._sniff_binary(data) is None
    assert cursor._is_binary_file_input(data) is False


def test_none_sniffer_rejects_known_binary_signature(cursor: Cursor) -> None:
    pdf_bytes = b"%PDF-1.7"
    with patch.object(UploadClient, "_sniff_binary", return_value=None) as sniff:
        assert cursor._is_binary_file_input(pdf_bytes) is False
    sniff.assert_called_once_with(pdf_bytes)


def test_tuple_sniffer_accepts_arbitrary_binary_bytes(cursor: Cursor) -> None:
    arbitrary_bytes = b"not a recognized local prefix"
    with patch.object(
        UploadClient,
        "_sniff_binary",
        return_value=("document", "pdf", "application/pdf"),
    ) as sniff:
        assert cursor._is_binary_file_input(arbitrary_bytes) is True
    sniff.assert_called_once_with(arbitrary_bytes)
