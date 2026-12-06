"""Shared type aliases matching the Louie server models."""

from typing import Literal, TypedDict

ShareMode = Literal["Public", "Private", "Organization"]
UserAgent = Literal["API", "Louie"]


class ServerVersion(TypedDict):
    """Build stamp returned by ``GET /api/version``."""

    version: str
    revision: str
    built: str
    desktop: bool


class CapabilitiesResponse(TypedDict, total=False):
    """Server capabilities returned by ``GET /api/capabilities``."""

    site: dict[str, object]
    org: dict[str, object]


class AccountOrg(TypedDict, total=False):
    """Organization entry inside an account payload."""

    id: str
    slug: str
    name: str


class AccountDetails(TypedDict, total=False):
    """Caller account record returned inside ``GET /api/account``."""

    id: str
    username: str
    email: str | None
    orgs: list[AccountOrg]


class AccountResponse(TypedDict, total=False):
    """Account and organization permissions returned by ``GET /api/account``."""

    account: AccountDetails
    active_org: str | None
    active_org_user_permissions: list[str]
    orgs_permissions: dict[str, list[str]]
    entitlements: dict[str, object]
    flags: dict[str, object]
    profile_pic: str | None
