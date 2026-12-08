import sys
import types
from typing import Any

try:
    from ._version import __version__
except ImportError:
    # Fallback for development installs without setuptools_scm
    __version__ = "0.0.0+unknown"

from ._client import Response, Thread
from ._skill_types import (
    Skill,
    SkillActivation,
    SkillActivationResult,
    SkillCreate,
    SkillFile,
    SkillFileContentType,
    SkillFileRename,
    SkillImportBlocker,
    SkillImportErrorCode,
    SkillImportItem,
    SkillImportItemError,
    SkillImportManifestEntry,
    SkillImportOrgPlan,
    SkillImportPlan,
    SkillImportPlannedFile,
    SkillImportPlannedSkill,
    SkillImportReconciliation,
    SkillImportResponse,
    SkillImportResult,
    SkillImportResultBody,
    SkillImportSkippedFile,
    SkillImportSkipReason,
    SkillImportSource,
    SkillImportTotals,
    SkillImportUnassignedFile,
    SkillUpdate,
)
from ._table_ai import TableAIOverrides
from ._timeline_types import (
    Timeline,
    TimelineConfidence,
    TimelineCreateRequest,
    TimelineEffort,
    TimelineEnvironment,
    TimelineEvidence,
    TimelineGenerateRequest,
    TimelineGoldBeat,
    TimelineGoldEntity,
    TimelineGoldLeaf,
    TimelineGoldShape,
    TimelineManifest,
    TimelineNegativeFinding,
    TimelineNegativeType,
    TimelineOutcome,
    TimelineSearchHit,
    TimelineSeverity,
    TimelineShareMode,
    TimelineStatus,
)
from ._types import ShareMode, UserAgent
from .notebook import Cursor


def _extract_org_name_from_graphistry(graphistry_client) -> str | None:
    """Extract org_name from existing PyGraphistry client.

    PyGraphistry clients can store org_name in several ways depending on version
    and authentication method. This function tries to extract it using a cascade
    approach.

    Args:
        graphistry_client: PyGraphistry client instance

    Returns:
        org_name if found, None otherwise
    """
    if not graphistry_client:
        return None

    # Method 1: Check if client has _credentials dict with org_name (most common)
    if (
        hasattr(graphistry_client, "_credentials")
        and graphistry_client._credentials
        and isinstance(graphistry_client._credentials, dict)
    ):
        org_name = graphistry_client._credentials.get("org_name")
        if org_name and not str(org_name).startswith("<MagicMock"):
            return str(org_name)

    # Method 2: Check if client has auth_manager with credentials
    if hasattr(graphistry_client, "_auth_manager") and graphistry_client._auth_manager:
        auth_mgr = graphistry_client._auth_manager
        if (
            hasattr(auth_mgr, "_credentials")
            and auth_mgr._credentials
            and isinstance(auth_mgr._credentials, dict)
        ):
            org_name = auth_mgr._credentials.get("org_name")
            if org_name and not str(org_name).startswith("<MagicMock"):
                return str(org_name)

    # Method 3: Check if client has _org_name attribute (fallback)
    if hasattr(graphistry_client, "_org_name") and graphistry_client._org_name:
        org_name = graphistry_client._org_name
        if org_name and not str(org_name).startswith("<MagicMock"):
            return str(org_name)

    # Method 4: Check if client has get_auth_info() method (newer versions)
    if hasattr(graphistry_client, "get_auth_info"):
        try:
            auth_info = graphistry_client.get_auth_info()
            if isinstance(auth_info, dict) and "org_name" in auth_info:
                org_name = auth_info["org_name"]
                if org_name and not str(org_name).startswith("<MagicMock"):
                    return str(org_name)
        except Exception:
            pass  # Ignore errors from get_auth_info

    # Method 5: Check if client has org_name() method
    if hasattr(graphistry_client, "org_name") and callable(graphistry_client.org_name):
        try:
            org_name = graphistry_client.org_name()
            if org_name and not str(org_name).startswith("<MagicMock"):
                return str(org_name)
        except Exception:
            pass  # Ignore errors from org_name()

    return None


def louie(
    graphistry_client: Any | None = None,
    share_mode: ShareMode = "Private",
    name: str | None = None,
    folder: str | None = None,
    *,
    include_reasoning: bool = False,
    traces: bool = False,
    frontend_url: str | None = None,
    **kwargs: Any,
) -> Cursor:
    """Create a callable Louie interface.

    This factory function provides flexible ways to create a Louie client:

    1. Global client (uses environment variables):
       ```python
       lui = louie()
       lui("Hello, Louie!")
       ```

    2. From existing PyGraphistry client:
       ```python
       import graphistry
       gc = graphistry.client()
       gc.register(api=3, username="user", password="<password>")
       lui = louie(gc)
       lui("Analyze my data")
       ```

    3. With direct credentials:
       ```python
       lui = louie(username="user", password="<password>")
       lui = louie(personal_key_id="pk_123", personal_key_secret="sk_456")
       lui = louie(api_key="your_api_key")
       ```

    Args:
        graphistry_client: Optional PyGraphistry client or None for global
        share_mode: Default visibility mode - "Private", "Organization", or "Public"
        name: Optional thread name (auto-generated from first message if not provided)
        folder: Optional folder path for new threads (server support required)
        frontend_url: Base URL for ``lui.url`` thread links. Auto-detected if not
            set: a local server (Louie Desktop) yields ``louie://n/`` deep links,
            a web server yields ``server_url`` links.
        include_reasoning: Include provisional reasoning by default for this session.
        traces: Request server trace events by default for this session.
        **kwargs: Authentication parameters passed to LouieClient
            - username: PyGraphistry username
            - password: PyGraphistry password
            - api_key: API key (alternative to username/password)
            - personal_key_id: Personal key ID for service accounts
            - personal_key_secret: Personal key secret
            - org_name: Organization slug, as in Graphistry's ``/o/<slug>/``
              URLs (optional). With ``graphistry_client`` or no arguments,
              defaults to GRAPHISTRY_ORG_NAME, then the client's active org.
              See ``LouieClient`` for how display names and usernames are
              converted.
            - default_org: Louie organization slug every query acts in;
              ``lui(..., org="other-org")`` overrides it for one query.
              Optional for now; logging in without it (and without
              ``org_name``) is deprecated.
            - server_url: Louie server URL. Louie Web: "https://den.louie.ai"
              (default) or your enterprise URL. Louie Desktop:
              "http://127.0.0.1:10013"
            - graphistry_server: PyGraphistry server (default: "hub.graphistry.com")
            - anonymous: Use anonymous auth via /auth/anonymous (Louie Desktop only)
            - token: Optional pre-fetched bearer token (anonymous or Graphistry)
            - anonymous_timeout: Timeout for /auth/anonymous in seconds
            - timeout: Overall timeout in seconds (default: 300s/5min)
            - streaming_timeout: Timeout for streaming chunks (default: 120s/2min)

    Returns:
        Cursor: A callable interface for natural language queries

    Examples:
        >>> # Using environment variables
        >>> lui = louie()
        >>> response = lui("What insights can you find?")
        >>> print(lui.text)

        >>> # With PyGraphistry client
        >>> import graphistry
        >>> g = graphistry.client()
        >>> g.register(api=3, username="alice", password="<password>")
        >>> lui = louie(g)
        >>> lui("Show me the patterns")

        >>> # Direct authentication with default visibility
        >>> lui = louie(
        ...     personal_key_id="pk_123",
        ...     personal_key_secret="sk_456",
        ...     org_name="my-org",
        ...     share_mode="Organization"  # All queries default to org visibility
        ... )
        >>> lui("Analyze fraud patterns")  # Shared within organization
        >>> lui("Private analysis", share_mode="Private")  # Override for this query

        >>> # Act in one organization, and in another for one query. A thread
        >>> # belongs to one organization, so that query starts a new thread.
        >>> lui = louie(username="alice", password="<password>", default_org="my-org")
        >>> lui("Summarize today's alerts")
        >>> lui("Summarize today's alerts", org="other-org")  # new thread

        >>> # Custom timeouts for long-running agentic flows
        >>> lui = louie(
        ...     username="alice",
        ...     password="<password>",
        ...     timeout=600,  # 10 minutes for complex analysis
        ...     streaming_timeout=180  # 3 minutes per chunk
        ... )
        >>> lui("Run comprehensive data analysis with multiple steps")

        >>> # Louie Desktop — the app serves the API on port 10013
        >>> lui = louie(server_url="http://127.0.0.1:10013")

        >>> # Anonymous auth (Louie Desktop, if enabled)
        >>> lui = louie(
        ...     server_url="http://127.0.0.1:10013",
        ...     anonymous=True
        ... )
    """
    from ._client import LouieClient

    def make_cursor(client: LouieClient | None = None) -> Cursor:
        cursor = Cursor(
            client=client,
            share_mode=share_mode,
            name=name,
            folder=folder,
            frontend_url=frontend_url,
            include_reasoning=include_reasoning,
        )
        cursor.traces = traces
        return cursor

    # If graphistry_client provided, create LouieClient with it
    if graphistry_client is not None:
        # Implement org_name cascade: explicit > env > extracted > None
        if "org_name" not in kwargs:
            # Check environment variable first
            import os

            env_org = os.environ.get("GRAPHISTRY_ORG_NAME")
            if env_org:
                kwargs["org_name"] = env_org
            else:
                # Extract from graphistry client as fallback
                extracted_org = _extract_org_name_from_graphistry(graphistry_client)
                if extracted_org:
                    kwargs["org_name"] = extracted_org

        client = LouieClient(graphistry_client=graphistry_client, **kwargs)
        return make_cursor(client)

    # If kwargs provided, create LouieClient with them
    if kwargs:
        client = LouieClient(**kwargs)
        return make_cursor(client)

    # Otherwise, create a new cursor with environment variables
    return make_cursor()


__all__ = [
    "Cursor",
    "Response",
    "ShareMode",
    "Skill",
    "SkillActivation",
    "SkillActivationResult",
    "SkillCreate",
    "SkillFile",
    "SkillFileContentType",
    "SkillFileRename",
    "SkillImportBlocker",
    "SkillImportErrorCode",
    "SkillImportItem",
    "SkillImportItemError",
    "SkillImportManifestEntry",
    "SkillImportOrgPlan",
    "SkillImportPlan",
    "SkillImportPlannedFile",
    "SkillImportPlannedSkill",
    "SkillImportReconciliation",
    "SkillImportResponse",
    "SkillImportResult",
    "SkillImportResultBody",
    "SkillImportSkipReason",
    "SkillImportSkippedFile",
    "SkillImportSource",
    "SkillImportTotals",
    "SkillImportUnassignedFile",
    "SkillUpdate",
    "TableAIOverrides",
    "Thread",
    "Timeline",
    "TimelineConfidence",
    "TimelineCreateRequest",
    "TimelineEffort",
    "TimelineEnvironment",
    "TimelineEvidence",
    "TimelineGenerateRequest",
    "TimelineGoldBeat",
    "TimelineGoldEntity",
    "TimelineGoldLeaf",
    "TimelineGoldShape",
    "TimelineManifest",
    "TimelineNegativeFinding",
    "TimelineNegativeType",
    "TimelineOutcome",
    "TimelineSearchHit",
    "TimelineSeverity",
    "TimelineShareMode",
    "TimelineStatus",
    "UserAgent",
    "__version__",
    "louie",
]


# Make the module itself callable
class CallableModule(types.ModuleType):
    """A module that can be called like a function."""

    def __init__(self, module):
        # Initialize the parent class first
        if module is not None and hasattr(module, "__name__"):
            super().__init__(module.__name__)
        else:
            super().__init__(__name__)

        # Then update the dictionary if possible
        if (
            module is not None
            and hasattr(module, "__dict__")
            and module.__dict__ is not None
        ):
            self.__dict__.update(module.__dict__)

    def __call__(self, *args, **kwargs):
        return louie(*args, **kwargs)


# Replace the module with a callable version
current_module = sys.modules.get(__name__)
if current_module is not None:
    sys.modules[__name__] = CallableModule(current_module)
