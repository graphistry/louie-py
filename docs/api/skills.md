# Skills API

The skills client is available as `LouieClient.skills`. Every method accepts an
optional keyword-only `org`; it overrides the client's `default_org` for that
request. Without either value, the request uses the server's active organization.

## Methods

| Method | Request | Result |
| --- | --- | --- |
| `list()` | `GET /api/skills` | List of skill objects |
| `create(name, *, description="", folder="")` | `POST /api/skills` | Created skill object |
| `get(skill_id)` | `GET /api/skills/{skill_id}` | Skill object |
| `update(skill_id, *, name=None, description=None, folder=None)` | `PUT /api/skills/{skill_id}` | Updated skill object |
| `delete(skill_id)` | `DELETE /api/skills/{skill_id}` | `None` (204) |
| `list_files(skill_id)` | `GET /api/skills/{skill_id}/files` | File metadata list |
| `get_file(skill_id, path)` | `GET /api/skills/{skill_id}/files/{path}` | File bytes |
| `put_file(skill_id, path, content)` | `PUT /api/skills/{skill_id}/files/{path}` | File metadata |
| `delete_file(skill_id, path)` | `DELETE /api/skills/{skill_id}/files/{path}` | `None` (204) |
| `rename_file(skill_id, path, new_path)` | `POST /api/skills/{skill_id}/files/{path}/rename` | File metadata |
| `activate(thread_id, skill_ref, *, state="active")` | `POST /api/dthreads/{thread_id}/active-skills` | Result object |
| `deactivate(thread_id, skill_ref)` | `DELETE /api/dthreads/{thread_id}/active-skills/{skill_ref}` | Result object |
| `plan_import(manifest, *, name=None, declared_entry_count=None)` | `POST /api/skills/import/plan` | Import plan object |
| `import_files(files, *, ...)` | `POST /api/skills/import` | Import result object |

`files` is a sequence of `(filename, bytes_or_file)` pairs. Optional `paths`
provides one relative path per file. `dry_run=True` previews an import; provide
`plan_digest` to commit a reviewed plan, with optional `names` and
`selected_roots`. For folder previews, `manifest` contains dictionaries with
`path` and `size` fields.

All methods raise `httpx.HTTPStatusError` for unsuccessful responses.

See the [Skills guide](../guides/skills.md) for common workflows and per-call
skill selection.
