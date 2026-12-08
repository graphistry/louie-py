# Query Patterns

This guide covers common query patterns for effective use of Louie.ai.

## Basic Query Structure

Louie accepts natural language queries that can include:
- Direct questions about your data
- Analysis requests
- Visualization instructions
- Multi-step investigation workflows

## Query Types

### Data Exploration
- "Show me the schema of the users table"
- "What data sources are available?"
- "Summarize the customer_transactions dataset"

### Analysis Queries
- "Find anomalies in the transaction data from last week"
- "Calculate the conversion rate by marketing channel"
- "Identify the top 10 customers by revenue"

### Visualization Requests
- "Create a graph showing user connections"
- "Plot sales trends over the last 6 months"
- "Show me a heatmap of activity by hour and day of week"

### Investigation Workflows
- "Investigate suspicious login patterns for user X"
- "Trace the flow of funds from account A to account B"
- "Find all related entities connected to IP address Y"

## Best Practices

1. **Be Specific**: Include relevant details like time ranges, entity names, or specific metrics
2. **Provide Context**: Mention the goal of your analysis to get more targeted results
3. **Iterate**: Start with broad queries and refine based on initial results
4. **Use Domain Language**: Use terminology specific to your data and business domain

## Advanced Patterns

### Combining Multiple Operations
```python
lui("Find high-value transactions from last month, then visualize the network of entities involved, and identify any suspicious patterns")
```

### Conditional Analysis
```python
lui("If there are more than 100 failed login attempts today, show me the geographic distribution and identify potential attack patterns")
```

### Comparative Analysis
```python
lui("Compare this week's sales performance to the same week last year, highlighting significant changes")
```

### Per-Request Chat Options

Pass `options=` to `lui(...)` or `client.add_cell(...)` to steer tools, reasoning depth,
or sampling parameters for a single text query without changing server defaults:

```python
# Deterministic, bounded run using only the graph visualization tool
lui(
    "Plot the top 50 edges by weight",
    options={
        "tools": ["GraphAgent"],
        "temperature": 0.0,
        "max_cot_turns": 3,
    },
)

# Disable all tools for a fast pure-LLM summary on the priority tier
lui(
    "Summarize the findings above in 3 bullets",
    options={
        "tools": [],
        "reasoning_effort": "low",
        "service_tier": "priority",
        "max_tokens": 512,
    },
)
```

- Import `ChatOptions` (`from louieai import ChatOptions`) if you want static type
  checking and IDE autocomplete for option keys and literals.
- Tool and agent names must match those enabled in your organization (see
  [Agents Reference](../reference/agents.md)).
- `options=` applies to text chat only (not file uploads).
- See the [Chat Request Options API reference](../api/client.md#chat-request-options)
  for all keys and exact value ranges.

## Working with Results

Access previous results using the cursor history:
```python
# Get dataframe from previous query
df = lui[-1].df

# Access multiple past results
for response in lui.history[-5:]:
    print(response.text)
```

### Downloading Binary Outputs

When a notebook cell produces a non-tabular file — such as a generated PNG chart,
exported PDF report, or ZIP archive — it appears in `lui.binary_elements`. You can
inspect its filename/content type and save the raw bytes to disk:

```python
from pathlib import Path

lui("Export the chart as PNG")

for elem in lui.binary_elements:
    element_id = elem.get("id")
    if not element_id:
        continue
    info = lui.get_binary_info(element_id)
    raw_bytes = lui.download_binary(element_id)
    out_name = info.get("filename") or f"{element_id}.bin"
    Path(out_name).write_bytes(raw_bytes)
```

Or save a single known element directly as `.png`:

```python
from pathlib import Path

lui("Generate a summary chart")
raw_png = lui.download_binary("chart-element-id")
Path("chart.png").write_bytes(raw_png)
```

See the [Binary Artifacts API reference](../api/client.md#binary-artifacts) for
`BinaryInfo` fields and `LouieClient` / `Response` signatures.

## DataFrame Analysis Patterns

### Uploading Your Data

Analyze your own pandas DataFrames using natural language:

```python
import pandas as pd

# Load your data
df = pd.read_csv("data.csv")

# Basic analysis
lui("What insights can you find?", df)

# Specific questions
lui("Which columns have missing values?", df)
lui("Show correlation between features", df)
lui("Identify outliers in the sales column", df)
```

### Common DataFrame Operations

```python
# Statistical analysis
lui("Calculate descriptive statistics", df)
lui("Show distribution of values by category", df)

# Data quality checks
lui("Check for data quality issues", df)
lui("Find duplicate rows", df)

# Transformations
lui("Normalize the numeric columns", df)
lui("Create pivot table by region and product", df)

# Time series analysis (if datetime column exists)
lui("Analyze trends over time", df)
lui("Detect seasonality patterns", df)
lui("Forecast next 30 days", df)
```

### Combining Multiple DataFrames

```python
# Analyze first dataset
lui("Profile this customer data", customers_df)

# Add related data for deeper analysis
lui("Now analyze purchase patterns", purchases_df)

# Ask questions across both datasets
lui("Which customer segments have highest lifetime value?")
```

## See Also
- [Agent Selection](agent-selection.md) - Choose the right agents for your queries
- [Examples](examples.md) - More detailed examples
- [API Reference](../api/notebook.md) - Technical details