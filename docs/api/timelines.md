# Timelines API

Incident timeline REST methods are available from `client.timelines`. The client
is created lazily and uses the parent client's authentication, timeout, and
organization settings. Every method accepts an optional keyword-only `org`;
it overrides `default_org` for that request.

In notebooks, get the client with `client = louie()._client`; see the
[Timelines guide](../guides/timelines.md) for a complete example.

## Methods

| Method | Request | Result |
| --- | --- | --- |
| `list()` | `GET /api/timeline` | `list[TimelineManifest]` |
| `search(q)` | `GET /api/timeline/search?q=...` | `list[TimelineSearchHit]` |
| `related(timeline_id)` | `GET /api/timeline/{timeline_id}/related` | `list[TimelineSearchHit]` |
| `get(timeline_id)` | `GET /api/timeline/{timeline_id}` | `Timeline` |
| `create(gold_shape, *, name=None, source_notebook_id=None, share_mode="Private", folder="Timelines")` | `POST /api/timeline` | `Timeline` (201) |
| `generate(prompt, *, source_notebook_id=None, share_mode="Private", effort=None)` | `POST /api/timeline/generate` | `TimelineManifest` (202) |
| `delete(timeline_id)` | `DELETE /api/timeline/{timeline_id}` | `None` (204) |

`search` matches host, indicator, and text in ready timelines. `related`
returns up to 12 ready timelines ranked by shared entities and returns up to 8
shared values per result. Both return a score in the range produced by the
server; clients should treat it as a ranking value, not a probability.

## Wire types

All types below are exported from `louieai`. `TimelineManifest` is the summary
shape returned by `list`, `generate`, and nested search hits. Dates are ISO
8601 strings; nullable fields are present as `None` when no value is set.

| Field | Type | Meaning |
| --- | --- | --- |
| `id`, `name`, `entrypoint`, `author_name`, `org_name`, `folder` | `str` | Identity and display metadata |
| `author`, `org` | `int` | User and organization identifiers |
| `share_mode` | `TimelineShareMode` | `"Private"`, `"Organization"`, or `"Public"` |
| `status` | `TimelineStatus` | `"generating"`, `"ready"`, `"failed"`, or `"cancelled"` |
| `error`, `progress`, `source_dthread_id`, `source_run_id`, `crown_jewel` | `str \| None` | Optional failure, progress, provenance, and summary values |
| `generation`, `state_version` | `int` | Generation count and concurrency version |
| `severity` | `TimelineSeverity \| None` | `"critical"`, `"high"`, `"medium"`, `"low"`, or `"informational"` |
| `n_beats`, `n_iocs`, `n_hosts`, `blast_radius` | `int` | Summary counts |
| `window_start`, `window_end`, `created_at`, `updated_at` | `str` | ISO 8601 timestamps; window bounds can be `None` |

`Timeline` extends `TimelineManifest` with `gold_shape: TimelineGoldShape`.
The gold shape has optional top-level `title`, `entrypoint`, `spine`, `leaves`,
`negative_space`, and `environment` keys. `TimelineGoldBeat`,
`TimelineGoldLeaf`, `TimelineNegativeFinding`, `TimelineGoldEntity`, and
`TimelineEvidence` describe its nested records. These optional TypedDict fields
allow partial gold-shape documents, and the API passes the supplied document
through without rewriting it in the client.

`TimelineSearchHit` has `timeline: TimelineManifest`, `shared: list[str]`, and
`score: float`. Create and generate bodies use `TimelineCreateRequest` and
`TimelineGenerateRequest`; method parameters expose the notebook-friendly
`source_notebook_id` name while the REST body uses the `source_dthread_id` wire
key.

`TimelineShareMode` accepts `"Private"`, `"Organization"`, or `"Public"`.
`TimelineEffort` accepts `"none"`, `"low"`, `"medium"`, or `"high"`; `None`
leaves generation effort at the server default. Gold-shape event outcomes use
`TimelineOutcome` (`succeeded`, `failed`, `denied`, `attempted`, `unknown`) and
confidence uses `TimelineConfidence` (`low`, `medium`, `high`).

All methods raise `httpx.HTTPStatusError` for unsuccessful responses. Timeline
IDs are URL-encoded as path segments.

See the [Timelines guide](../guides/timelines.md) for workflows and examples.
