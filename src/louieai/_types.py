"""Shared type aliases matching the Louie server models."""

from typing import Literal, TypedDict

ShareMode = Literal["Public", "Private", "Organization"]
UserAgent = Literal["API", "Louie"]


class BinaryInfo(TypedDict, total=False):
    """Metadata returned by ``GET /api/chat/{dthread_id}/binary/{element_id}/info``."""

    id: str
    """Element identifier of the binary artifact."""
    type: str
    """Element type (for example ``"BinaryElement"``)."""
    filename: str | None
    """Original or generated filename (for example ``"chart.png"``), if present."""
    content_type: str | None
    """MIME content type (for example ``"image/png"``), if present."""
    size: int | None
    """Size of the binary payload in bytes, if known."""
    has_data: bool
    """``True`` if raw bytes are stored inline on the element."""
    has_filepath: bool
    """``True`` if the artifact is backed by a server-side file path."""
