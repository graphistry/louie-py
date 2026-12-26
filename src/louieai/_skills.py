"""REST client for managing skills and their thread activations."""

from __future__ import annotations

import builtins
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO, Literal, cast
from urllib.parse import quote

import httpx

from ._http import raise_for_status
from ._org import uses_request_org
from ._skill_types import (
    Skill,
    SkillActivation,
    SkillActivationResult,
    SkillCreate,
    SkillFile,
    SkillFileRename,
    SkillImportManifestEntry,
    SkillImportPlan,
    SkillImportResultBody,
    SkillUpdate,
)
from .auth import auto_retry_auth

if TYPE_CHECKING:
    from ._client import LouieClient


class SkillsClient:
    """Manage skills, skill files, imports, and per-thread activation."""

    def __init__(self, client: LouieClient):
        self._client = client

    @property
    def auth_manager(self):
        """Parent client's auth manager, used by automatic auth retry."""
        return self._client.auth_manager

    def _url(self, path: str) -> str:
        return f"{self._client.server_url}/api/{path.lstrip('/')}"

    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: Any = None,
        content: bytes | None = None,
        files: Any = None,
        data: Mapping[str, str] | None = None,
        dthread_id: str | None = None,
    ) -> httpx.Response:
        response = self._client._client.request(
            method,
            self._url(path),
            headers=self._client._get_headers(dthread_id=dthread_id),
            json=json_body,
            content=content,
            files=files,
            data=data,
            timeout=self._client._timeout,
        )
        raise_for_status(response)
        return response

    @staticmethod
    def _json_object(response: httpx.Response) -> dict[str, Any]:
        return cast(dict[str, Any], response.json())

    @auto_retry_auth
    @uses_request_org
    def list(self, *, org: str | None = None) -> builtins.list[Skill]:
        """List skills in the selected organization."""
        return cast(builtins.list[Skill], self._request("GET", "skills").json())

    @auto_retry_auth
    @uses_request_org
    def create(
        self,
        name: str,
        *,
        description: str = "",
        folder: str = "",
        org: str | None = None,
    ) -> Skill:
        """Create a skill."""
        return cast(
            Skill,
            self._json_object(
                self._request(
                    "POST",
                    "skills",
                    json_body=cast(
                        SkillCreate,
                        {"name": name, "description": description, "folder": folder},
                    ),
                )
            ),
        )

    @auto_retry_auth
    @uses_request_org
    def get(self, skill_id: str, *, org: str | None = None) -> Skill:
        """Fetch one skill by ID."""
        return cast(
            Skill,
            self._json_object(
                self._request("GET", f"skills/{quote(skill_id, safe='')}")
            ),
        )

    @auto_retry_auth
    @uses_request_org
    def update(
        self,
        skill_id: str,
        *,
        name: str | None = None,
        description: str | None = None,
        folder: str | None = None,
        org: str | None = None,
    ) -> Skill:
        """Update the supplied skill metadata fields."""
        body = cast(
            SkillUpdate,
            {
                k: v
                for k, v in {
                    "name": name,
                    "description": description,
                    "folder": folder,
                }.items()
                if v is not None
            },
        )
        return cast(
            Skill,
            self._json_object(
                self._request(
                    "PUT", f"skills/{quote(skill_id, safe='')}", json_body=body
                )
            ),
        )

    @auto_retry_auth
    @uses_request_org
    def delete(self, skill_id: str, *, org: str | None = None) -> None:
        """Delete a skill and its files."""
        self._request("DELETE", f"skills/{quote(skill_id, safe='')}")

    @auto_retry_auth
    @uses_request_org
    def list_files(
        self, skill_id: str, *, org: str | None = None
    ) -> builtins.list[SkillFile]:
        """List files belonging to a skill."""
        return cast(
            builtins.list[SkillFile],
            self._request("GET", f"skills/{quote(skill_id, safe='')}/files").json(),
        )

    @auto_retry_auth
    @uses_request_org
    def get_file(self, skill_id: str, path: str, *, org: str | None = None) -> bytes:
        """Download a skill file as bytes."""
        encoded = quote(path.strip("/"), safe="/")
        return self._request(
            "GET", f"skills/{quote(skill_id, safe='')}/files/{encoded}"
        ).content

    @auto_retry_auth
    @uses_request_org
    def put_file(
        self,
        skill_id: str,
        path: str,
        content: bytes,
        *,
        org: str | None = None,
    ) -> SkillFile:
        """Create or replace a skill file with raw bytes."""
        encoded = quote(path.strip("/"), safe="/")
        return cast(
            SkillFile,
            self._json_object(
                self._request(
                    "PUT",
                    f"skills/{quote(skill_id, safe='')}/files/{encoded}",
                    content=content,
                )
            ),
        )

    @auto_retry_auth
    @uses_request_org
    def delete_file(self, skill_id: str, path: str, *, org: str | None = None) -> None:
        """Delete a skill file."""
        encoded = quote(path.strip("/"), safe="/")
        self._request("DELETE", f"skills/{quote(skill_id, safe='')}/files/{encoded}")

    @auto_retry_auth
    @uses_request_org
    def rename_file(
        self,
        skill_id: str,
        path: str,
        new_path: str,
        *,
        org: str | None = None,
    ) -> SkillFile:
        """Rename a file inside a skill."""
        encoded = quote(path.strip("/"), safe="/")
        return cast(
            SkillFile,
            self._json_object(
                self._request(
                    "POST",
                    f"skills/{quote(skill_id, safe='')}/files/{encoded}/rename",
                    json_body=cast(SkillFileRename, {"new_path": new_path}),
                )
            ),
        )

    @auto_retry_auth
    @uses_request_org
    def activate(
        self,
        thread_id: str,
        skill_ref: str,
        *,
        state: Literal["active", "excluded"] = "active",
        org: str | None = None,
    ) -> SkillActivationResult:
        """Set a thread skill to ``active`` or ``excluded``."""
        return cast(
            SkillActivationResult,
            self._json_object(
                self._request(
                    "POST",
                    f"dthreads/{quote(thread_id, safe='')}/active-skills",
                    json_body=cast(
                        SkillActivation, {"skill_ref": skill_ref, "state": state}
                    ),
                    dthread_id=thread_id,
                )
            ),
        )

    @auto_retry_auth
    @uses_request_org
    def deactivate(
        self, thread_id: str, skill_ref: str, *, org: str | None = None
    ) -> SkillActivationResult:
        """Remove a skill activation from a thread."""
        ref = quote(skill_ref, safe="")
        return cast(
            SkillActivationResult,
            self._json_object(
                self._request(
                    "DELETE",
                    f"dthreads/{quote(thread_id, safe='')}/active-skills/{ref}",
                    dthread_id=thread_id,
                )
            ),
        )

    @auto_retry_auth
    @uses_request_org
    def plan_import(
        self,
        manifest: Sequence[SkillImportManifestEntry],
        *,
        name: str | None = None,
        declared_entry_count: int | None = None,
        org: str | None = None,
    ) -> SkillImportPlan:
        """Preview a folder import from relative paths and byte sizes."""
        body: dict[str, Any] = {"manifest": list(manifest)}
        if name is not None:
            body["name"] = name
        if declared_entry_count is not None:
            body["declared_entry_count"] = declared_entry_count
        return cast(
            SkillImportPlan,
            self._json_object(
                self._request("POST", "skills/import/plan", json_body=body)
            ),
        )

    @auto_retry_auth
    @uses_request_org
    def import_files(
        self,
        files: Sequence[tuple[str, bytes | BinaryIO | Path]],
        *,
        name: str | None = None,
        paths: Sequence[str] | None = None,
        dry_run: bool = False,
        declared_entries: int | None = None,
        plan_digest: str | None = None,
        names: Mapping[str, str] | None = None,
        selected_roots: Sequence[str] | None = None,
        org: str | None = None,
    ) -> SkillImportResultBody:
        """Import files or an archive; optionally preview or commit a plan.

        Each file is ``(filename, bytes_or_file)``. When ``paths`` is supplied,
        it must have one relative skill path for each uploaded file.
        """
        if paths is not None and len(paths) != len(files):
            raise ValueError("paths must contain one entry for each uploaded file")
        multipart = []
        for index, (filename, value) in enumerate(files):
            if isinstance(value, Path):
                payload = value.read_bytes()
            elif isinstance(value, bytes):
                payload = value
            else:
                try:
                    position = value.tell()
                    payload = value.read()
                    value.seek(position)
                except (AttributeError, OSError) as exc:
                    raise ValueError(
                        "Skill import file objects must support tell() and seek()."
                    ) from exc
            upload_name = paths[index] if paths is not None else filename
            multipart.append(
                ("file", (upload_name, payload, "application/octet-stream"))
            )
        data: dict[str, str] = {"dry_run": str(dry_run).lower()}
        if name is not None:
            data["name"] = name
        if paths is not None:
            data["paths"] = json.dumps(list(paths))
        if declared_entries is not None:
            data["declared_entries"] = str(declared_entries)
        if plan_digest is not None:
            data["plan_digest"] = plan_digest
        if names is not None:
            data["names"] = json.dumps(dict(names))
        if selected_roots is not None:
            data["selected_roots"] = json.dumps(list(selected_roots))
        return cast(
            SkillImportResultBody,
            self._json_object(
                self._request("POST", "skills/import", files=multipart, data=data)
            ),
        )
