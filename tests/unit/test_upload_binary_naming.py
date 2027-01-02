"""Unit tests for binary upload filename and content-type sniffing (#62)."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from unittest.mock import Mock

import pytest

from louieai._upload import UploadClient

PDF_BYTES = b"%PDF-1.4\n%%EOF\n"
ZIP_BYTES = b"PK\x03\x04" + b"\x00" * 20
DOCX_BYTES = b"PK\x03\x04" + b"\x00" * 20 + b"word/document.xml"
XLSX_BYTES = b"PK\x03\x04" + b"\x00" * 20 + b"xl/workbook.xml"
PPTX_BYTES = b"PK\x03\x04" + b"\x00" * 20 + b"ppt/presentation.xml"
JSON_OBJ_BYTES = b'{"hello": "world"}'
JSON_ARR_BYTES = b"[1, 2, 3]"
UNKNOWN_BYTES = b"opaque-binary-data"

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


def _upload_client() -> UploadClient:
    return UploadClient(Mock())


@pytest.mark.parametrize(
    ("payload", "expected_name", "expected_mime"),
    [
        (PDF_BYTES, "document.pdf", "application/pdf"),
        (ZIP_BYTES, "archive.zip", "application/zip"),
        (DOCX_BYTES, "document.docx", DOCX_MIME),
        (XLSX_BYTES, "spreadsheet.xlsx", XLSX_MIME),
        (PPTX_BYTES, "presentation.pptx", PPTX_MIME),
        (JSON_OBJ_BYTES, "data.json", "application/json"),
        (JSON_ARR_BYTES, "data.json", "application/json"),
        (UNKNOWN_BYTES, "file.bin", "application/octet-stream"),
    ],
)
def test_nameless_stream_matches_bytes_sniffing(
    payload: bytes, expected_name: str, expected_mime: str
) -> None:
    """Issue #62: nameless file-like streams must sniff the same as raw bytes."""
    uc = _upload_client()
    raw_data, raw_name, raw_mime = uc._serialize_binary(payload)
    buf_data, buf_name, buf_mime = uc._serialize_binary(io.BytesIO(payload))

    assert (raw_data, raw_name, raw_mime) == (payload, expected_name, expected_mime)
    assert (buf_data, buf_name, buf_mime) == (payload, expected_name, expected_mime)


def test_stream_with_bin_name_keeps_stem_on_sniff() -> None:
    uc = _upload_client()
    buf = io.BytesIO(PDF_BYTES)
    buf.name = "/tmp/quarterly-report.bin"  # type: ignore[attr-defined]
    data, name, mime = uc._serialize_binary(buf)
    assert data == PDF_BYTES
    assert name == "quarterly-report.pdf"
    assert mime == "application/pdf"


def test_stream_with_empty_name_falls_back_to_sniffed_default() -> None:
    uc = _upload_client()
    buf = io.BytesIO(PDF_BYTES)
    buf.name = ""  # type: ignore[attr-defined]
    _, name, mime = uc._serialize_binary(buf)
    assert name == "document.pdf"
    assert mime == "application/pdf"


def test_explicit_filename_is_sent_verbatim() -> None:
    uc = _upload_client()
    _, name, mime = uc._serialize_binary(io.BytesIO(PDF_BYTES), filename="custom.bin")
    assert name == "custom.bin"
    assert mime == "application/pdf"


def test_derived_concrete_extension_is_trusted_without_sniffing() -> None:
    uc = _upload_client()
    buf = io.BytesIO(JSON_OBJ_BYTES)
    buf.name = "notes.txt"  # type: ignore[attr-defined]
    _, name, mime = uc._serialize_binary(buf)
    assert name == "notes.txt"
    assert mime == "text/plain"


def test_path_with_bin_extension_sniffs_and_keeps_stem(tmp_path: Path) -> None:
    uc = _upload_client()
    p = tmp_path / "invoice.bin"
    p.write_bytes(PDF_BYTES)
    data, name, mime = uc._serialize_binary(str(p))
    assert data == PDF_BYTES
    assert name == "invoice.pdf"
    assert mime == "application/pdf"


def _zip_bytes(*names: str) -> bytes:
    """Build a real ZIP whose first entry is over 1000 bytes, as Office writes it."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for name in names:
            archive.writestr(name, b" " * 2000)
    return buf.getvalue()


OFFICE_FILES = [
    pytest.param("word/document.xml", "document.docx", DOCX_MIME, id="docx"),
    pytest.param("xl/workbook.xml", "spreadsheet.xlsx", XLSX_MIME, id="xlsx"),
    pytest.param("ppt/presentation.xml", "presentation.pptx", PPTX_MIME, id="pptx"),
]


@pytest.mark.parametrize(("part", "expected_name", "expected_mime"), OFFICE_FILES)
def test_office_bytes_are_named_from_the_zip_index(
    part: str, expected_name: str, expected_mime: str
) -> None:
    uc = _upload_client()
    payload = _zip_bytes("[Content_Types].xml", "_rels/.rels", part)
    expected = (payload, expected_name, expected_mime)

    assert uc._serialize_binary(payload) == expected
    assert uc._serialize_binary(io.BytesIO(payload)) == expected


@pytest.mark.parametrize(("part", "expected_name", "expected_mime"), OFFICE_FILES)
def test_office_path_keeps_its_name_without_a_system_mime_table(
    part: str,
    expected_name: str,
    expected_mime: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("louieai._upload.mimetypes.guess_type", lambda _: (None, None))
    path = tmp_path / expected_name
    path.write_bytes(_zip_bytes("[Content_Types].xml", "_rels/.rels", part))

    _, name, mime = _upload_client()._serialize_binary(str(path))

    assert (name, mime) == (expected_name, expected_mime)


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param(_zip_bytes("word/list.txt"), id="plain-zip-with-word-folder"),
        pytest.param(_zip_bytes("password/list.txt"), id="folder-ending-in-word"),
        pytest.param(
            _zip_bytes("[Content_Types].xml", "xl/workbook.bin"), id="xlsb-workbook"
        ),
        pytest.param(
            _zip_bytes("[Content_Types].xml", "word/document.xml")[:-30],
            id="truncated-docx",
        ),
    ],
)
def test_other_zip_bytes_stay_archives(payload: bytes) -> None:
    _, name, mime = _upload_client()._serialize_binary(payload)
    assert (name, mime) == ("archive.zip", "application/zip")
