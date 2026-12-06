"""Public wire types for the Skills REST API."""

from __future__ import annotations

from typing import Literal, TypedDict


class Skill(TypedDict):
    """A skill returned by CRUD or the legacy import endpoint."""

    id: str
    name: str
    description: str
    folder: str
    org_id: int
    created_at: str
    updated_at: str


SkillFileContentType = Literal["markdown", "text", "json", "yaml", "python", "xml"]


class SkillFile(TypedDict):
    """Metadata for one file stored in a skill."""

    path: str
    content_type: SkillFileContentType
    size_bytes: int
    updated_at: str


class SkillCreate(TypedDict):
    """JSON body sent when creating a skill."""

    name: str
    description: str
    folder: str


class SkillUpdate(TypedDict, total=False):
    """Optional metadata fields accepted when updating a skill."""

    name: str
    description: str
    folder: str | None


class SkillFileRename(TypedDict):
    """JSON body for renaming a skill file."""

    new_path: str


class SkillActivation(TypedDict):
    """JSON body for setting a skill's state on a thread."""

    skill_ref: str
    state: Literal["active", "excluded"]


class SkillActivationResult(TypedDict):
    """Successful thread activation response."""

    ok: bool


class SkillImportManifestEntry(TypedDict):
    """One file path and size sent to the import planner."""

    path: str
    size: int


SkillImportSkipReason = Literal[
    "path-traversal",
    "absolute-path",
    "invalid-filename",
    "reserved-device-name",
    "internal-file",
    "too-large",
    "directory-entry",
    "duplicate-target",
    "duplicate-source-path",
    "quota-file-count",
    "quota-total-size",
    "storage-error",
]
SkillImportBlocker = Literal[
    "name-invalid",
    "no-writable-files",
    "quota-file-count",
    "quota-total-size",
    "org-quota",
]
SkillImportErrorCode = Literal[
    "name-conflict",
    "name-invalid",
    "no-writable-files",
    "quota-file-count",
    "quota-total-size",
    "org-quota",
    "storage-error",
    "content-lost",
]


class SkillImportSource(TypedDict):
    """Source file-count and size summary in an import plan."""

    kind: Literal["archive", "files"]
    filename: str | None
    entry_count: int
    uncompressed_bytes: int
    input_count: int | None
    declared_entry_count: int | None


class SkillImportReconciliation(TypedDict):
    """Counts showing how each submitted import entry was accounted for."""

    type: Literal["ImportReconciliation"]
    declared: int | None
    inputs: int
    received: int
    written: int
    skipped: int
    unassigned: int
    duplicate: int
    not_selected: int
    failed: int
    unaccounted: int
    rows: int
    collapsed: int
    undelivered: int
    balanced: bool


class SkillImportPlannedFile(TypedDict):
    """One source entry and its planned action within a skill."""

    source_path: str
    target_path: str
    size_bytes: int
    action: Literal["write", "skip"]
    reason: SkillImportSkipReason | None
    nested_root: str | None


class SkillImportTotals(TypedDict):
    """Write and quota totals for a planned skill."""

    write_count: int
    skip_count: int
    write_bytes: int
    file_limit: int
    size_limit: int


class SkillImportPlannedSkill(TypedDict):
    """One skill row in an import preview."""

    index: int
    root: str
    parent_root: str | None
    depth: int
    contained_roots: list[str]
    name: str
    name_source: Literal["override", "root", "filename", "derived", "disambiguated"]
    name_status: Literal["available", "conflict", "invalid"]
    action: Literal["create", "overwrite"]
    conflict_skill_id: str | None
    files: list[SkillImportPlannedFile]
    totals: SkillImportTotals
    status: Literal["ok", "blocked"]
    blockers: list[SkillImportBlocker]
    rename_fixable: bool
    preselected: bool


class SkillImportUnassignedFile(TypedDict):
    """A source file that no planned skill will receive."""

    source_path: str
    size_bytes: int
    reason: Literal["no-skill-md-ancestor", "duplicate-source-path"]


class SkillImportOrgPlan(TypedDict):
    """Organization quota summary in an import plan."""

    skill_count: int
    skill_limit: int | None
    would_create: int
    status: Literal["ok", "blocked"]


class SkillImportPlan(TypedDict):
    """Plan returned by `plan_import` or an import preview."""

    type: Literal["SkillImportPlan"]
    plan_digest: str
    source: SkillImportSource
    skills: list[SkillImportPlannedSkill]
    unassigned: list[SkillImportUnassignedFile]
    org: SkillImportOrgPlan
    reconciliation: SkillImportReconciliation
    name_override_ignored: bool
    truncated: bool
    status: Literal["ok", "partial", "blocked"]


class SkillImportSkippedFile(TypedDict):
    """A file skipped during import and the reason."""

    source_path: str
    reason: SkillImportSkipReason
    message: str


class SkillImportResponse(Skill):
    """Skill returned by a legacy import, with skipped-file details."""

    skipped: list[SkillImportSkippedFile]


class SkillImportItemError(TypedDict):
    """Error reported for one item in a planned import commit."""

    code: SkillImportErrorCode
    message: str


class SkillImportItem(TypedDict):
    """Outcome for one skill selected in a planned import commit."""

    index: int
    root: str
    name: str
    status: Literal["created", "replaced", "failed", "skipped"]
    skill: Skill | None
    written: int | None
    skipped: list[SkillImportSkippedFile]
    error: SkillImportItemError | None


class SkillImportResult(TypedDict):
    """Results returned when committing a reviewed import plan."""

    type: Literal["SkillImportResult"]
    plan_digest: str
    results: list[SkillImportItem]
    created_count: int
    replaced_count: int
    failed_count: int
    skipped_count: int
    reconciliation: SkillImportReconciliation


SkillImportResultBody = SkillImportResponse | SkillImportPlan | SkillImportResult
