"""Shared type aliases matching the Louie server models."""

from typing import Literal, TypedDict

ShareMode = Literal["Public", "Private", "Organization"]
UserAgent = Literal["API", "Louie"]


class BinaryInfo(TypedDict, total=False):
    """Metadata returned by ``GET /api/chat/{dthread_id}/binary/{element_id}/info``."""

    id: str
    type: str
    filename: str | None
    content_type: str | None
    size: int | None
    has_data: bool
    has_filepath: bool
