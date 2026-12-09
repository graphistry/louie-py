"""Regression tests for #63: Cursor image detection follows upload signatures."""

from unittest.mock import Mock, patch

import pytest

from louieai._client import LouieClient
from louieai._upload import UploadClient
from louieai.notebook.cursor import Cursor


@pytest.fixture
def cursor() -> Cursor:
    return Cursor(client=Mock())


@pytest.mark.parametrize(
    "image_bytes",
    [
        pytest.param(b"\x89PNG\r\n\x1a\n" + b"\x00" * 8, id="png"),
        pytest.param(b"\xff\xd8\xff\xe0" + b"\x00" * 8, id="jpeg"),
        pytest.param(b"GIF89a" + b"\x00" * 8, id="gif"),
        pytest.param(b"BM" + b"\x00" * 12, id="bmp"),
        pytest.param(b"RIFF\x00\x00\x00\x00WEBP" + b"\x00" * 8, id="webp"),
    ],
)
def test_supported_image_signatures_agree_with_upload_sniffer(
    cursor: Cursor, image_bytes: bytes
) -> None:
    """Regression guard: all supported image formats remain recognized."""
    assert UploadClient._sniff_image(image_bytes) is not None
    assert cursor._is_image_input(image_bytes) is True


ISSUE_MALFORMED_WEBP = b"RIFF\x00\x00\x00\x00xxxxWEBP" + b"\x00" * 8


@pytest.mark.parametrize(
    "candidate_bytes",
    [
        pytest.param(ISSUE_MALFORMED_WEBP, id="webp-marker-at-wrong-offset"),
        pytest.param(b"RIFF\x00\x00\x00\x00WAVE" + b"\x00" * 8, id="wave"),
        pytest.param(b"RIFF\x00\x00\x00\x00WEB", id="short-riff"),
        pytest.param(b"", id="empty"),
        pytest.param(b"%PDF-1.4\nsynthetic", id="pdf"),
    ],
)
def test_near_miss_bytes_are_not_images(cursor: Cursor, candidate_bytes: bytes) -> None:
    """Malformed WebP used to be detected as an image.

    WAVE, short RIFF, empty, and PDF are regression guards.
    """
    assert UploadClient._sniff_image(candidate_bytes) is None
    assert cursor._is_image_input(candidate_bytes) is False


def test_sniffer_none_overrides_valid_signature(cursor: Cursor) -> None:
    """A None result from the upload detector rejects otherwise valid PNG bytes."""
    png_bytes = b"\x89PNG\r\n\x1a\n"

    with patch.object(UploadClient, "_sniff_image", return_value=None) as sniff:
        assert cursor._is_image_input(png_bytes) is False
    sniff.assert_called_once_with(png_bytes)


def test_sniffer_tuple_accepts_arbitrary_bytes(cursor: Cursor) -> None:
    """Any non-None upload detector result identifies image bytes."""
    arbitrary_bytes = b"\x00synthetic arbitrary bytes"

    with patch.object(
        UploadClient, "_sniff_image", return_value=("png", "image/png")
    ) as sniff:
        assert cursor._is_image_input(arbitrary_bytes) is True
    sniff.assert_called_once_with(arbitrary_bytes)


def test_malformed_webp_first_argument_is_rejected_without_upload() -> None:
    client = Mock(spec=LouieClient)
    cursor = Cursor(client=client)

    with pytest.raises(ValueError, match="Unsupported first argument type"):
        cursor(ISSUE_MALFORMED_WEBP)

    assert client.mock_calls == []


def test_malformed_webp_second_argument_is_rejected_without_upload() -> None:
    client = Mock(spec=LouieClient)
    cursor = Cursor(client=client)

    with pytest.raises(ValueError, match="Unsupported second argument type"):
        cursor("analyze this", ISSUE_MALFORMED_WEBP)

    assert client.mock_calls == []


def test_pillow_image_and_invalid_type_detection(cursor: Cursor) -> None:
    """Regression guard: exercise Pillow detection and the invalid-type fallback."""
    Image = pytest.importorskip("PIL.Image")
    image = Image.new("RGB", (1, 1))

    assert cursor._is_image_input(image) is True
    assert cursor._is_image_input(123) is False
