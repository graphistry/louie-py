"""Shared type aliases matching the Louie server models."""

from typing import Literal, TypedDict

ShareMode = Literal["Public", "Private", "Organization"]
UserAgent = Literal["API", "Louie"]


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
