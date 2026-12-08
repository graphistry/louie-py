"""Shared type aliases matching the Louie server models."""

from collections.abc import Sequence
from typing import Literal, TypedDict

ShareMode = Literal["Public", "Private", "Organization"]
UserAgent = Literal["API", "Louie"]


class BinaryInfo(TypedDict, total=False):
    """Metadata returned by ``GET /api/chat/{thread_id}/binary/{element_id}/info``."""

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


class ServerVersion(TypedDict):
    """Build stamp returned by ``GET /api/version``."""

    version: str
    """Semantic release version string (for example ``"1.42.0"``)."""
    revision: str
    """Git commit revision of the running server build."""
    built: str
    """ISO-8601 UTC build timestamp."""
    desktop: bool
    """``True`` when running against Louie Desktop; ``False`` for web/server."""


class CapabilitiesResponse(TypedDict, total=False):
    """Server capabilities returned by ``GET /api/capabilities``."""

    site: dict[str, object]
    """Site-wide capability flags and feature settings."""
    org: dict[str, object]
    """Capability flags and settings scoped to the active organization."""


class AccountOrg(TypedDict, total=False):
    """Organization entry inside an account payload."""

    id: str
    """Unique organization identifier."""
    slug: str
    """URL/header organization slug passed to ``org=`` or ``default_org=``."""
    name: str
    """Human-readable organization display name."""


class AccountDetails(TypedDict, total=False):
    """Caller account record returned inside ``GET /api/account``."""

    id: str
    """Unique user account identifier."""
    username: str
    """Caller username."""
    email: str | None
    """Account email address, if present."""
    orgs: list[AccountOrg]
    """Organizations accessible to this account."""


class AccountResponse(TypedDict, total=False):
    """Account and organization permissions returned by ``GET /api/account``."""

    account: AccountDetails
    """Caller account profile and accessible organizations."""
    active_org: str | None
    """Currently active organization slug, or ``None`` if unset."""
    active_org_user_permissions: list[str]
    """Permission names granted to the caller in ``active_org``."""
    orgs_permissions: dict[str, list[str]]
    """Mapping from organization slug to granted permission names."""
    entitlements: dict[str, object]
    """Account/organization feature entitlements."""
    flags: dict[str, object]
    """Feature flags enabled for this session."""
    profile_pic: str | None
    """URL or data URI for the user's profile picture, if configured."""
