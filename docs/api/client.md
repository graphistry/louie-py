# Client API (Advanced)

> **Note**: For most users, we recommend using the [Notebook API](notebook.md) with the `lui` interface. This page documents the lower-level client API for advanced use cases.

## Overview

`LouieClient` is the core class that handles communication with the Louie.ai service. It can be imported from `louieai` or accessed through the `louie()` cursor.

For skill CRUD, file management, imports, and thread activation, see the
[Skills API reference](skills.md). Per-call `skills=` selection is also
available on `add_cell`, the `lui(...)` callable, and upload methods.

## Creating a Client

### Using the louie() Factory (Recommended)

```python
from louieai import louie
import graphistry

# First authenticate with Graphistry
graphistry.register(api=3, username="your_user", password="your_pass")

# Create a callable cursor
lui = louie()

# Use it like the notebook API
response = lui("Analyze the network patterns in my dataset")
print(lui.text)
```

### Direct Instantiation (Advanced)

For advanced use cases where you need direct access to the client:

```python
from louieai import louie
import graphistry

# Authenticate and get graphistry client
g = graphistry.register(api=3, username="your_user", password="your_pass")

# Create cursor with specific configuration
lui = louie(g)

# Access the underlying client if needed
client = lui._client  # Note: This is accessing internal API
```

## Thread Management

### Using the Cursor API

```python
from louieai import louie

# Create cursor
lui = louie()

# Threads are managed automatically
lui("Start analyzing the network data")
thread_id = lui._client._current_thread_id  # Access current thread

# Continue in same thread
lui("Focus on the largest connected component")

# Start a new thread
lui("", display=False)  # Empty query creates new thread
lui("New topic here")
```

### Low-Level Thread Operations

If you need direct thread control:

```python
from louieai import louie
lui = louie()

# Access the internal client
client = lui._client

# List threads (optionally filter by folder)
threads = client.list_threads(folder="Investigations/Q4")
for thread in threads:
    print(f"{thread.id}: {thread.name}")

# Get specific thread
thread = client.get_thread(thread_id)

# Get by name (server resolves name -> thread)
thread = client.get_thread_by_name("Sales Analysis")
```

### Organizations

`default_org` at login sets the organization every request acts in (the
`X-Graphistry-Org` header), and `org=` on a call overrides it for that call. Both take
the organization slug as given; a display name such as `"Acme Corp"` is converted to its
slug. `org=` is accepted by `lui(...)`, `client(...)`, `add_cell`, `create_thread`,
`list_threads`, `get_thread`, `get_thread_by_name`, `upload_dataframe`, `upload_image`
and `upload_binary`.

```python
from louieai import louie
lui = louie(default_org="my-org")

lui("Summarize today's alerts")                   # in my-org
lui("Summarize today's alerts", org="Acme_Corp")  # in Acme_Corp, in a new thread

client = lui._client
thread = client.get_thread_by_name("Alert triage", org="other-team")
print(thread.org)  # "other-team": the organization the thread belongs to
client.add_cell(thread.id, "Any new findings?", org=thread.org)
```

A thread belongs to one organization. `lui(...)` and `client(...)` start a new thread
when a query acts in a different organization than their current thread. See
[Choosing the Organization](../guides/authentication.md#choosing-the-organization).

## Server Introspection

| Method | Endpoint | Auth / Org | Returns |
|---|---|---|---|
| `version()` | `GET /api/version` | Public (no auth or org header; no warning) | `ServerVersion` (`version: str`, `revision: str`, `built: str`, `desktop: bool`) |
| `capabilities(*, org=None)` | `GET /api/capabilities` | Auth + `org=` override; retries expired JWT once | `CapabilitiesResponse` (`site`, `org`) |
| `account(*, org=None)` | `GET /api/account` | Auth + `org=` override; retries expired JWT once | `AccountResponse` (`account`, `active_org`, `orgs_permissions`; strips `jwt_token`) |

See [Discovering Your Organization Slugs and Server Build](../guides/authentication.md#discovering-your-organization-slugs-and-server-build)
for task-oriented examples.

::: louieai._client.LouieClient.version
    options:
      heading_level: 3
      show_root_heading: true
      show_source: false

::: louieai._client.LouieClient.capabilities
    options:
      heading_level: 3
      show_root_heading: true
      show_source: false

::: louieai._client.LouieClient.account
    options:
      heading_level: 3
      show_root_heading: true
      show_source: false

::: louieai._types
    options:
      heading_level: 3
      show_root_heading: false
      show_category_heading: false
      show_if_no_docstring: true
      show_bases: false
      members:
        - ServerVersion
        - CapabilitiesResponse
        - AccountOrg
        - AccountDetails
        - AccountResponse

## Chat Request Options

`LouieClient.add_cell(..., options=...)`, `LouieClient.__call__(..., options=...)`,
and `lui(..., options=...)` accept an optional `ChatOptions` typed dictionary to
override model, reasoning, or tool settings for a single text-chat request:

| Key | Type & Allowed Values | Purpose |
|---|---|---|
| `model` | `str` (model ID configured on your server) | Override the default model for this request |
| `reasoning_effort` | `"none" \| "minimal" \| "low" \| "medium" \| "high" \| "xhigh"` | OpenAI / Fireworks reasoning effort (supported levels depend on model) |
| `anthropic_effort` | `"low" \| "medium" \| "high" \| "max" \| "xhigh"` | Claude 4.5+ output effort (clamped to model maximum) |
| `extended_thinking_budget` | `int` (`>= 1024`) | Claude 4+ extended thinking token budget |
| `service_tier` | `"standard" \| "priority"` | Opt into fast/priority tier on supported providers (`"standard"` default) |
| `temperature` | `float` (`0.0` to `2.0`) | Sampling temperature |
| `max_tokens` | `int` (`>= 1`) | Maximum output tokens in LLM summaries |
| `max_cot_turns` | `int` (`>= 1`) | Maximum chain-of-thought turns per run |
| `tools` | `Sequence[str]` (`[]` disables all tools; omitted allows all) | Allowlist of exact tool/agent names enabled on your server |
| `tools_exclude` | `Sequence[str]` | Denylist of exact tool/agent names to exclude for this request |

- **Validation:** Unknown keys or out-of-range values are rejected by the server (`422`).
- **Transport:** `/api/chat/` sends request fields in a JSON POST body, so long prompts
  do not expand the request URL.
- **Scope:** Text chat only; passing `options=` with DataFrame, image, or binary upload
  inputs raises `ValueError`.

See [Per-Request Chat Options](../guides/query-patterns.md#per-request-chat-options) for
usage examples.

::: louieai._client.LouieClient.add_cell
    options:
      heading_level: 3
      show_root_heading: true
      show_source: false

::: louieai._types
    options:
      heading_level: 3
      show_root_heading: false
      show_category_heading: false
      show_if_no_docstring: true
      show_bases: false
      members:
        - ChatOptions
        - ReasoningEffort
        - AnthropicEffort
        - ServiceTier

## Binary Artifacts

Binary artifacts are non-tabular files stored in a notebook cell — such as generated
PNG charts, exported PDFs, ZIP archives, or uploaded binary files — returned as
`BinaryElement` entries in `response.binary_elements` / `lui.binary_elements`.

| Surface | Method / Property | Returns |
|---|---|---|
| `LouieClient` | `get_binary_info(thread_id, element_id, *, org=None)` | `BinaryInfo` (`id`, `type`, `filename`, `content_type`, `size`, `has_data`, `has_filepath`) |
| `LouieClient` | `download_binary(thread_id, element_id, *, org=None)` | Raw `bytes` from `GET /api/chat/{thread_id}/binary/{element_id}/download` |
| `Response` / `Cursor` | `binary_elements`, `get_binary_info(element_id, *, org=None)`, `download_binary(element_id, *, org=None)` | Helpers bound to the response's notebook and organization |

Both client methods send auth and org headers, refresh expired JWTs once, and accept a
keyword-only `org=` override. See
[Downloading Binary Outputs](../guides/query-patterns.md#downloading-binary-outputs) for
an example of saving artifacts to disk.

::: louieai._client.LouieClient.get_binary_info
    options:
      heading_level: 3
      show_root_heading: true
      show_source: false

::: louieai._client.LouieClient.download_binary
    options:
      heading_level: 3
      show_root_heading: true
      show_source: false

::: louieai._types
    options:
      heading_level: 3
      show_root_heading: false
      show_category_heading: false
      show_if_no_docstring: true
      show_bases: false
      members:
        - BinaryInfo

## Response Handling

Responses are automatically parsed and made available through the cursor interface:

```python
from louieai import louie
lui = louie()

# Make a query
lui("Generate a summary report of the data")

# Access different response types
if lui.text:
    print("Text response:", lui.text)

if lui.df is not None:
    print("DataFrame shape:", lui.df.shape)

# Access raw response elements
for element in lui.elements:
    print(f"Element type: {element['type']}")
```

### Final answers, reasoning, and execution progress

Reasoning is opt-in and remains separate from the final answer. The default is
final-only, so existing code keeps the same response shape.

```python
response = client.add_cell(
    "",
    "Investigate the anomaly and explain the evidence",
    include_reasoning=True,
    traces=True,
)

# Final-oriented compatibility surface
print(response.text)
print(response.final_text)

# Provisional reasoning is explicit and may contain multiple durable parts
print(response.reasoning_text)
for part in response.reasoning_elements:
    print(part["text"], part.get("complete"))

# Execution progress and observability
print(response.status)          # succeeded, failed, cancelled, interrupted, ...
print(response.phases)          # latest MethodRun snapshots
print(response.token_flow)      # optional token counters
print(response.trace_events)    # returned server trace payloads
print(response.terminal_error)  # final stream plumbing error, if any
```

The server does not put a `draft` flag on text elements. It identifies
the final answer through the root run's `final_answer` element ID; the client
uses that pointer to keep `.text` final-oriented. `complete` describes whether
an element is still streaming, not whether it is reasoning.

For protocol-level debugging, `response.stream_messages` preserves every typed
stream envelope in order, including unknown future message types. Uploads may
emit multiple terminal envelopes, so `response.terminal` is the last one and
`response.terminals` retains the full history.

## Error Handling

```python
from louieai import louie
# Example showing error handling (requires authentication)
# lui = louie()
# 
# try:
#     lui("Query the sales database")
# except RuntimeError as e:
#     if "No Graphistry API token" in str(e):
#         print("Please authenticate with graphistry.register() first")
#     elif "API returned error" in str(e):
#         print(f"Server error: {e}")
#     elif "Failed to connect" in str(e):
#         print(f"Network error: {e}")

# Working example with mock authentication
import os
os.environ['GRAPHISTRY_USERNAME'] = 'test'
os.environ['GRAPHISTRY_PASSWORD'] = 'test'
# In practice, use real credentials or graphistry.register()
```

## Configuration Options

### Custom Server URL

```python
from louieai import louie

# Use a custom Louie server
lui = louie(server_url="https://custom.louie.ai")

# Use a custom Graphistry auth server alongside Louie
lui = louie(
    server_url="https://louie.your-company.com",
    graphistry_server="your-company.graphistry.com",
)

# Louie Desktop runs locally on port 10013, not the web default
lui = louie(server_url="http://127.0.0.1:10013")
```

See [Connecting: Web vs Desktop](../getting-started/connecting.md) for the full list of
deployments and their URLs.

### Authentication Methods

```python
from louieai import louie

# Username/Password
lui = louie(username="user", password="pass")

# Personal Key (Service Account)
lui = louie(
    personal_key_id="pk_123",
    personal_key_secret="sk_456",
    org_name="my-org"
)

# API Key (Legacy)
lui = louie(api_key="your_api_key")

# Direct bearer token (Graphistry or anonymous)
lui = louie(token="<token>")

# Anonymous auth (Louie Desktop, if enabled)
# Desktop serves /auth/anonymous on its local port
lui = louie(server_url="http://127.0.0.1:10013", anonymous=True)
```

Anonymous auth is optional on the server and cannot be combined with Graphistry credentials.

### Reasoning and trace controls

```python
from louieai import louie
lui = louie()

# Provisional model reasoning is a separate, default-off stream
lui.include_reasoning = True
lui("Complex analysis query")
print(lui.reasoning_text)

# Server trace events are an independent debugging channel
lui.traces = True
lui("Another query")
print(lui.trace_events)
```

`include_reasoning` controls provisional text. `traces` requests server log
trace events, returned as `trace_events`. W3C `traceparent` propagation is a
third concern used to correlate the HTTP request with distributed telemetry.

### Timeout Configuration

Agentic flows can take significant time to complete. The client provides configurable timeouts:

```python
from louieai import louie

# Default timeouts (5 minutes total, 2 minutes per streaming chunk)
lui = louie()

# Custom timeouts for long-running analysis
lui = louie(
    timeout=600,  # 10 minutes total
    streaming_timeout=180  # 3 minutes per chunk
)

# Using environment variables
# export LOUIE_TIMEOUT=600
# export LOUIE_STREAMING_TIMEOUT=180
lui = louie()  # Will use env var settings
```

### Table AI Overrides

When you need to steer Table AI’s semantic map/reduce behaviour or pick specific models, pass a `TableAIOverrides` dataclass through the `louie()` cursor (it propagates to `LouieClient.add_cell()`):

```python
from louieai import louie, TableAIOverrides

lui = louie()
overrides = TableAIOverrides(
    semantic_mode="map",
    output_column="semantic_map",
    ask_model="gpt-4o-mini",
    evidence_model="gpt-4o",
    options={"max_rows": 5},
)

response = lui(
    "Summarize customer cohorts",
    table_ai_overrides=overrides,
)

for element in response.elements:
    print(element["type"], element.get("text"))
```

Uploads support the same overrides:

```python
df_response = lui._client.upload_dataframe(
    prompt="Cluster transactions by geography",
    df=df,
    table_ai_overrides=TableAIOverrides(
        semantic_mode="reduce",
        output_column="semantic_reduce",
        ask_options={"temperature": 0.2},
    ),
)
```

If you see timeout errors, the client will provide helpful guidance about increasing timeouts.

## Migration from Direct LouieClient

If you have code using the old `LouieClient` directly:

```python
# Old way (no longer public)
# from louieai import LouieClient
# client = LouieClient()
# response = client.add_cell("", "Query")

# New way
from louieai import louie
lui = louie()
lui("Query")
response = lui.response  # If you need the raw response
```

## See Also

- [Notebook API Reference](notebook.md) - Recommended high-level API
- [Response Types](response-types.md) - Understanding response formats
- [Authentication Guide](../guides/authentication.md) - Detailed auth setup
