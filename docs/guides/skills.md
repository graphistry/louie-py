# Work with Skills

A **skill** is a reusable folder of instructions and supporting resources — typically a
`SKILL.md` guide alongside companion files such as lookup CSVs, JSON configs, or
scripts. For generated method signatures and entity schemas, see the
[Skills API reference](../api/skills.md).

## List available skills

```python
from louieai import louie

client = louie(default_org="my-org")._client
for skill in client.skills.list():
    print(skill.get("id"), skill.get("name"), skill.get("folder"))
```

## Select skills per call (functional, recommended)

Following the cursor's stateless style, pass `skills=[...]` on each call to apply
skills without mutating server-side notebook state:

```python
from louieai import louie

lui = louie(default_org="my-org")
lui("Review the alerts using the triage checklist", skills=["triage-guide"])
```

The same `skills=` keyword works on `LouieClient.add_cell`, `upload_dataframe`,
`upload_image`, and `upload_binary`.

### Persistent notebook activation (stateful)

If you want a skill pinned (or explicitly hidden with `state="excluded"`) for every
subsequent turn in a notebook without repeating `skills=`:

```python
thread_id = lui.thread_id
client.skills.activate(thread_id, skill_id)
# Later, return the skill to default behavior:
client.skills.deactivate(thread_id, skill_id)
```

## Inspect and edit skill folder resources

Because a skill is a folder of files (`SKILL.md` plus data or reference assets), you
can list its files, upload new resources, or download a resource (for example, a
bundled `data.csv`) directly into a pandas DataFrame:

```python
import io
import pandas as pd
from louieai import louie

client = louie(default_org="my-org")._client
skill = client.skills.create("Triage guide", description="Alert triage checklist")
skill_id = skill.get("id")

client.skills.put_file(skill_id, "SKILL.md", b"# Triage guide\n\nCheck thresholds in data.csv.")
client.skills.put_file(skill_id, "data.csv", b"service,threshold\nauth,0.95\nbilling,0.99\n")

# List all files in the skill folder
files = client.skills.list_files(skill_id)
print([f.get("path") for f in files])

# Download a CSV resource from the skill into a DataFrame
raw_csv = client.skills.get_file(skill_id, "data.csv")
df = pd.read_csv(io.BytesIO(raw_csv))
```

Use `rename_file` to move a resource inside the folder and `delete_file` to remove one.
Deleting a skill (`client.skills.delete(skill_id)`) removes the skill and all of its files.

## Preview and import skill folders

When importing a local folder of skills (each subfolder with its own `SKILL.md` and
resources), you can preview what the server will create or overwrite before committing:

```python
# 1. Dry-run preview from in-memory (filename, bytes) pairs
files_to_import = [
    ("triage-guide/SKILL.md", b"# Triage guide\n"),
    ("triage-guide/data.csv", b"service,threshold\nauth,0.95\n"),
]
preview = client.skills.import_files(files_to_import, dry_run=True)
print(preview.get("plan_digest"), preview.get("skills"))

# 2. Commit the reviewed import using the preview's plan_digest
result = client.skills.import_files(
    files_to_import,
    dry_run=False,
    plan_digest=preview.get("plan_digest"),
)

# Or plan first using only relative paths and byte sizes (no upload yet)
plan = client.skills.plan_import(
    [
        {"path": "triage-guide/SKILL.md", "size": 16},
        {"path": "triage-guide/data.csv", "size": 31},
    ]
)
```

See the [Skills API reference](../api/skills.md) for optional `selected_roots` / `names`
filtering and full schema types.
