"""Shared type aliases matching the Louie server models."""

from collections.abc import Sequence
from typing import Literal, TypedDict

ShareMode = Literal["Public", "Private", "Organization"]
UserAgent = Literal["API", "Louie"]


class ChatOptions(TypedDict, total=False):
    """Per-request chat options accepted by ``POST /api/chat/``."""

    model: str
    reasoning_effort: str
    temperature: float
    max_tokens: int
    tools: Sequence[str]
    tools_exclude: Sequence[str]
