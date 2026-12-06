# Timelines API

Incident timeline REST methods are available from `client.timelines`. The client
is created lazily and uses the parent client's authentication, timeout, and
organization settings. Every method accepts an optional keyword-only `org`;
it overrides `default_org` for that request.

See the [Timelines guide](../guides/timelines.md) for task-oriented workflows
(LLM generation vs symbolic creation, search/related, and deletion).

## Endpoint Summary

| Method | Request | Result |
| --- | --- | --- |
| `list()` | `GET /api/timeline` | `list[TimelineManifest]` |
| `search(q)` | `GET /api/timeline/search?q=...` | `list[TimelineSearchHit]` |
| `related(timeline_id)` | `GET /api/timeline/{timeline_id}/related` | `list[TimelineSearchHit]` |
| `get(timeline_id)` | `GET /api/timeline/{timeline_id}` | `Timeline` |
| `create(gold_shape, *, name=None, source_notebook_id=None, share_mode="Private", folder="Timelines")` | `POST /api/timeline` | `Timeline` (201, symbolic/non-LLM) |
| `generate(prompt, *, source_notebook_id=None, share_mode="Private", effort=None)` | `POST /api/timeline/generate` | `TimelineManifest` (202, async LLM) |
| `delete(timeline_id)` | `DELETE /api/timeline/{timeline_id}` | `None` (204, permanent hard delete) |

- All methods raise `httpx.HTTPStatusError` for unsuccessful responses and URL-encode
  timeline IDs as path segments.
- `create()` persists a structured `TimelineGoldShape` directly without invoking an LLM;
  in-place `PATCH` updates and soft-delete/restore are not yet exposed by the server API.

## Client Reference

::: louieai._timelines.TimelinesClient
    options:
      members:
        - list
        - search
        - related
        - get
        - create
        - generate
        - delete
      show_root_heading: true
      show_source: false

## Entity & Wire Types

All types below are exported from `louieai`.

::: louieai._timeline_types
    options:
      show_root_heading: false
      show_if_no_docstring: true
      inherited_members: true
      show_bases: false
      show_source: false
