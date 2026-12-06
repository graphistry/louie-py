# Work with Incident Timelines

Use the timeline client to save an existing incident reconstruction, start a
background generation job, and browse or search saved timelines. It shares the
parent client's authentication and organization scope.

## Start generation and check its status

```python
from louieai import louie

client = louie(default_org="security-team")._client
pending = client.timelines.generate(
    "Investigate the suspicious login and lateral movement from this morning",
    source_notebook_id="notebook-123",
    effort="medium",
)
print(pending["id"], pending["status"])  # generating

# Generation runs in the background. Fetch the summary again to check progress.
current = client.timelines.get(pending["id"])
print(current["status"], current["progress"])
```

`generate()` returns a `TimelineManifest` immediately. Fetch with `get()` until
the status is `ready` or `failed`; the full `gold_shape` is included in the
`Timeline` response.

## List, search, and find related timelines

```python
for summary in client.timelines.list():
    print(summary["name"], summary["status"], summary["severity"])

for hit in client.timelines.search("host-17"):
    print(hit["timeline"]["name"], hit["shared"], hit["score"])

related = client.timelines.related(pending["id"])
```

Search and related results contain ready timelines only. `shared` describes
the matching entities or terms, and `score` ranks results.

## Create a timeline symbolically (no LLM)

If you already have structured events (for example, from a script or SIEM export),
use `create()` to persist a `TimelineGoldShape` directly without running an LLM:

```python
gold_shape = {
    "title": "Suspicious login",
    "entrypoint": "Review the suspicious login",
    "spine": [
        {
            "step": 1,
            "time": "2026-12-06T08:00:00Z",
            "host": "host-17",
            "event": "A new login was observed",
            "actor": "account-4",
            "outcome": "succeeded",
            "confidence": "high",
        }
    ],
    "leaves": [],
    "negative_space": [],
    "environment": {"entities": [], "high_value": [], "blast_radius": "host-17"},
}

saved = client.timelines.create(
    gold_shape,
    name="Morning login review",
    source_notebook_id="notebook-123",
    share_mode="Organization",
)
print(saved["id"], saved["name"])
```

`share_mode` can be `"Private"`, `"Organization"`, or `"Public"`. Pass
`org="another-team"` to any method to override the client's `default_org` for
that request.

> **Note:** `client.timelines.delete(saved["id"])` performs a permanent hard delete
> (`204 No Content`). In-place `PATCH` updates and soft-delete/restore are not yet
> available on the server API.

See the [Timelines API reference](../api/timelines.md) for generated method signatures
and clickable entity schemas.
