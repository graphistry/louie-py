"""REST client for incident timelines."""

from __future__ import annotations

import builtins
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, cast
from urllib.parse import quote

import httpx

from ._http import raise_for_status
from ._org import uses_request_org
from ._timeline_types import (
    Timeline,
    TimelineCreateRequest,
    TimelineEffort,
    TimelineGenerateRequest,
    TimelineGoldShape,
    TimelineManifest,
    TimelineSearchHit,
    TimelineShareMode,
)
from .auth import AuthManager, auto_retry_auth

if TYPE_CHECKING:
    from ._client import LouieClient


class TimelinesClient:
    """List, search, create, generate, and delete incident timelines."""

    def __init__(self, client: LouieClient) -> None:
        self._client = client

    @property
    def auth_manager(self) -> AuthManager:
        """Parent client's auth manager, used by automatic auth retry."""
        return self._client.auth_manager

    def _url(self, path: str) -> str:
        return f"{self._client.server_url}/api/{path.lstrip('/')}"

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, str] | None = None,
        json_body: Any = None,
    ) -> httpx.Response:
        response = self._client._client.request(
            method,
            self._url(path),
            headers=self._client._get_headers(),
            params=params,
            json=json_body,
            timeout=self._client._timeout,
        )
        raise_for_status(response)
        return response

    @staticmethod
    def _json_object(response: httpx.Response) -> dict[str, Any]:
        return cast(dict[str, Any], response.json())

    @auto_retry_auth
    @uses_request_org
    def list(self, *, org: str | None = None) -> builtins.list[TimelineManifest]:
        """List timeline summaries in the selected organization."""
        return cast(
            builtins.list[TimelineManifest],
            self._request("GET", "timeline").json(),
        )

    @auto_retry_auth
    @uses_request_org
    def search(
        self, q: str, *, org: str | None = None
    ) -> builtins.list[TimelineSearchHit]:
        """Search ready timelines by host, indicator, or text."""
        return cast(
            builtins.list[TimelineSearchHit],
            self._request("GET", "timeline/search", params={"q": q}).json(),
        )

    @auto_retry_auth
    @uses_request_org
    def related(
        self, timeline_id: str, *, org: str | None = None
    ) -> builtins.list[TimelineSearchHit]:
        """Find timelines that share entities with the supplied timeline."""
        encoded_id = quote(timeline_id, safe="")
        return cast(
            builtins.list[TimelineSearchHit],
            self._request("GET", f"timeline/{encoded_id}/related").json(),
        )

    @auto_retry_auth
    @uses_request_org
    def get(self, timeline_id: str, *, org: str | None = None) -> Timeline:
        """Fetch one timeline and its full gold-shape body."""
        encoded_id = quote(timeline_id, safe="")
        return cast(
            Timeline,
            self._json_object(self._request("GET", f"timeline/{encoded_id}")),
        )

    @auto_retry_auth
    @uses_request_org
    def create(
        self,
        gold_shape: TimelineGoldShape,
        *,
        name: str | None = None,
        source_notebook_id: str | None = None,
        share_mode: TimelineShareMode = "Private",
        folder: str = "Timelines",
        org: str | None = None,
    ) -> Timeline:
        """Persist a timeline from a gold-shape document."""
        body = cast(
            TimelineCreateRequest,
            {
                "gold_shape": gold_shape,
                "name": name,
                "source_dthread_id": source_notebook_id,
                "share_mode": share_mode,
                "folder": folder,
            },
        )
        return cast(
            Timeline,
            self._json_object(self._request("POST", "timeline", json_body=body)),
        )

    @auto_retry_auth
    @uses_request_org
    def generate(
        self,
        prompt: str,
        *,
        source_notebook_id: str | None = None,
        share_mode: TimelineShareMode = "Private",
        effort: TimelineEffort | None = None,
        org: str | None = None,
    ) -> TimelineManifest:
        """Start background timeline generation and return its pending summary."""
        body = cast(
            TimelineGenerateRequest,
            {
                "prompt": prompt,
                "source_dthread_id": source_notebook_id,
                "share_mode": share_mode,
                "effort": effort,
            },
        )
        return cast(
            TimelineManifest,
            self._json_object(
                self._request("POST", "timeline/generate", json_body=body)
            ),
        )

    @auto_retry_auth
    @uses_request_org
    def delete(self, timeline_id: str, *, org: str | None = None) -> None:
        """Delete a timeline owned in the selected organization."""
        encoded_id = quote(timeline_id, safe="")
        self._request("DELETE", f"timeline/{encoded_id}")
