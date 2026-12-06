# Work with Skills

Use skills to add reusable instructions to a conversation or to manage files
that belong to a skill. For method signatures and endpoint behavior, see the
[Skills API reference](../api/skills.md).

## Select skills for a request

Pass skill references on each call. This works with text requests and uploads.

```python
from louieai import louie

lui = louie(default_org="my-org")
lui("Review the data using the selected guidance", skills=["research-guide"])
```

The same keyword is available on `LouieClient.add_cell`,
`upload_dataframe`, `upload_image`, and `upload_binary`.

## Create and edit a skill

```python
from louieai import louie

client = louie(default_org="my-org")._client
skill = client.skills.create("Research guide", description="Reusable review steps")
skill_id = skill.get("id")
client.skills.put_file(skill_id, "SKILL.md", b"# Research guide\n\nCheck the source data.")
```

Use `client.skills.list_files(skill_id)` to inspect the files, `get_file` to
read one, `rename_file` to move it, and `delete_file` to remove it. Deleting a
skill also deletes its files.

## Activate a skill on a thread

```python
client.skills.activate(thread_id, skill_id)
```

An activation persists for the thread. Pass `state="excluded"` to hide a skill
from the agent on that thread, or call `deactivate` to return it to its regular
state.

## Preview and import files

For files in memory, provide `(filename, bytes)` pairs:

```python
preview = client.skills.import_files(
    [("SKILL.md", b"# Research guide\n"), ("notes.md", b"Reference notes")],
    dry_run=True,
)
```

For a folder picker that can enumerate files before upload, call `plan_import`
with each relative path and its size. After reviewing the plan, submit the files
with its digest and selected roots. The
[API reference](../api/skills.md) documents the parameters.
