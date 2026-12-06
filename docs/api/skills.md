# Skills API

The skills client is available as `LouieClient.skills`. Every method accepts an
optional keyword-only `org`; it overrides the client's `default_org` for that
request. Without either value, the request uses the server's active organization.

## Methods

| Method | Request | Result |
| --- | --- | --- |
| `list()` | `GET /api/skills` | `list[Skill]` |
| `create(name, *, description="", folder="")` | `POST /api/skills` | `Skill` (`SkillCreate` request body) |
| `get(skill_id)` | `GET /api/skills/{skill_id}` | `Skill` |
| `update(skill_id, *, name=None, description=None, folder=None)` | `PUT /api/skills/{skill_id}` | `Skill` (`SkillUpdate` fields) |
| `delete(skill_id)` | `DELETE /api/skills/{skill_id}` | `None` (204) |
| `list_files(skill_id)` | `GET /api/skills/{skill_id}/files` | `list[SkillFile]` |
| `get_file(skill_id, path)` | `GET /api/skills/{skill_id}/files/{path}` | File bytes |
| `put_file(skill_id, path, content)` | `PUT /api/skills/{skill_id}/files/{path}` | `SkillFile` |
| `delete_file(skill_id, path)` | `DELETE /api/skills/{skill_id}/files/{path}` | `None` (204) |
| `rename_file(skill_id, path, new_path)` | `POST /api/skills/{skill_id}/files/{path}/rename` | `SkillFile` (`SkillFileRename` request body) |
| `activate(thread_id, skill_ref, *, state="active")` | `POST /api/dthreads/{thread_id}/active-skills` | `SkillActivationResult` (`SkillActivation` request body) |
| `deactivate(thread_id, skill_ref)` | `DELETE /api/dthreads/{thread_id}/active-skills/{skill_ref}` | `SkillActivationResult` |
| `plan_import(manifest, *, name=None, declared_entry_count=None)` | `POST /api/skills/import/plan` | `SkillImportPlan` |
| `import_files(files, *, ...)` | `POST /api/skills/import` | `SkillImportResultBody` |

`files` is a sequence of `(filename, bytes_or_file)` pairs. Optional `paths`
provides one relative path per file. `dry_run=True` previews an import; provide
`plan_digest` to commit a reviewed plan, with optional `names` and
`selected_roots`. For folder previews, `manifest` is a sequence of
`SkillImportManifestEntry` values with `path` and `size` fields. The
`SkillImportResultBody` union covers the legacy `SkillImportResponse`, preview
`SkillImportPlan`, and committed `SkillImportResult` response shapes. These
wire types, including nested import structures such as
`SkillImportPlannedSkill` and `SkillImportReconciliation`, are exported from
`louieai`.

All methods raise `httpx.HTTPStatusError` for unsuccessful responses.

See the [Skills guide](../guides/skills.md) for common workflows and per-call
skill selection.
