# Skills API

The skills client is available as `LouieClient.skills`. Every method accepts an
optional keyword-only `org`; it overrides the client's `default_org` for that
request. Without either value, the request uses the server's active organization.

See the [Skills guide](../guides/skills.md) for task-oriented workflows (listing
skills, functional per-call `skills=`, inspecting folder resources like `data.csv`,
and folder import previews).

## Endpoint Summary

| Method | Request | Result |
| --- | --- | --- |
| `list()` | `GET /api/skills` | `list[Skill]` |
| `create(name, *, description="", folder="")` | `POST /api/skills` | `Skill` |
| `get(skill_id)` | `GET /api/skills/{skill_id}` | `Skill` |
| `update(skill_id, *, name=None, description=None, folder=None)` | `PUT /api/skills/{skill_id}` | `Skill` |
| `delete(skill_id)` | `DELETE /api/skills/{skill_id}` | `None` (204) |
| `list_files(skill_id)` | `GET /api/skills/{skill_id}/files` | `list[SkillFile]` |
| `get_file(skill_id, path)` | `GET /api/skills/{skill_id}/files/{path}` | `bytes` |
| `put_file(skill_id, path, content)` | `PUT /api/skills/{skill_id}/files/{path}` | `SkillFile` |
| `delete_file(skill_id, path)` | `DELETE /api/skills/{skill_id}/files/{path}` | `None` (204) |
| `rename_file(skill_id, path, new_path)` | `POST /api/skills/{skill_id}/files/{path}/rename` | `SkillFile` |
| `activate(thread_id, skill_ref, *, state="active")` | `POST /api/dthreads/{thread_id}/active-skills` | `SkillActivationResult` |
| `deactivate(thread_id, skill_ref)` | `DELETE /api/dthreads/{thread_id}/active-skills/{skill_ref}` | `SkillActivationResult` |
| `plan_import(manifest, *, name=None, declared_entry_count=None)` | `POST /api/skills/import/plan` | `SkillImportPlan` |
| `import_files(files, *, ...)` | `POST /api/skills/import` | `SkillImportResultBody` |

All methods raise `httpx.HTTPStatusError` for unsuccessful responses.

## Client Reference

::: louieai._skills.SkillsClient
    options:
      members:
        - list
        - create
        - get
        - update
        - delete
        - list_files
        - get_file
        - put_file
        - delete_file
        - rename_file
        - activate
        - deactivate
        - plan_import
        - import_files
      show_root_heading: true
      show_source: false

## Entity & Wire Types

All types below are exported from `louieai`.

::: louieai._skill_types
    options:
      show_root_heading: false
      show_if_no_docstring: true
      inherited_members: true
      show_bases: false
      show_source: false
