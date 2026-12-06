"""Shared type aliases matching the Louie server models."""

from collections.abc import Sequence
from typing import Literal, TypedDict

ShareMode = Literal["Public", "Private", "Organization"]
UserAgent = Literal["API", "Louie"]


ReasoningEffort = Literal["none", "minimal", "low", "medium", "high", "xhigh"]
"""OpenAI / Fireworks reasoning effort level (supported levels depend on model)."""
AnthropicEffort = Literal["low", "medium", "high", "max", "xhigh"]
"""Claude 4.5+ output effort level (clamped to the model's supported maximum)."""
ServiceTier = Literal["standard", "priority"]
"""Provider service tier (``"standard"`` default, or ``"priority"`` for fast tier)."""


class ChatOptions(TypedDict, total=False):
    """Per-request chat options accepted by ``POST /api/chat/``."""

    model: str
    """Model ID configured on your Louie server to use for this request."""
    reasoning_effort: ReasoningEffort
    """OpenAI / Fireworks reasoning effort level."""
    anthropic_effort: AnthropicEffort
    """Claude 4.5+ output effort level."""
    extended_thinking_budget: int
    """Claude 4+ extended thinking token budget (``>= 1024``)."""
    service_tier: ServiceTier
    """Provider service tier (``"standard"`` or ``"priority"``)."""
    temperature: float
    """Sampling temperature (``0.0`` to ``2.0``)."""
    max_tokens: int
    """Maximum output tokens in LLM summaries (``>= 1``)."""
    max_cot_turns: int
    """Maximum chain-of-thought turns per run (``>= 1``)."""
    tools: Sequence[str]
    """Allowlist of tool/agent names (``[]`` disables all; omitted allows all)."""
    tools_exclude: Sequence[str]
    """Denylist of exact tool/agent names to exclude for this request."""
