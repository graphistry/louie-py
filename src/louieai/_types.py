"""Shared type aliases matching the Louie server models."""

from collections.abc import Sequence
from typing import Literal, TypedDict

ShareMode = Literal["Public", "Private", "Organization"]
UserAgent = Literal["API", "Louie"]


ReasoningEffort = Literal["none", "minimal", "low", "medium", "high", "xhigh"]
AnthropicEffort = Literal["low", "medium", "high", "max", "xhigh"]
ServiceTier = Literal["standard", "priority"]


class ChatOptions(TypedDict, total=False):
    """Per-request chat options accepted by ``POST /api/chat/``."""

    model: str
    reasoning_effort: ReasoningEffort
    anthropic_effort: AnthropicEffort
    extended_thinking_budget: int
    service_tier: ServiceTier
    temperature: float
    max_tokens: int
    max_cot_turns: int
    tools: Sequence[str]
    tools_exclude: Sequence[str]
